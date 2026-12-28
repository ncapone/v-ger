#!/usr/bin/env python3
"""Build Voyager OS 4.0 from the stock OS 3.6 banks: assemble arp.asm, env.asm,
seq.asm and para.asm, check every patch site, patch banks A, C and D, fix the
boot-time checksums stored in bank A, and encode .syx files.

Usage: build.py <dir with original bank_A/B/C/D .syx> <output dir>
Writes bank_{A,C,D}_os40.syx / .bin and os40_symbols.txt. Bank B is never changed.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
from z80asm import assemble                  # noqa: E402
from verify_asm import check_listing         # noqa: E402
import voyager_syx as vs                     # noqa: E402

# Original bytes expected at each patch site (refuse to patch anything else)
EXPECT_A = {
    0x0138: 'cd5a52',
    0x0366: '18', 0x03DD: '17', 0x2D42: '18',
    0x2D3B: '192e', 0x2D4D: '012e', 0x2D6D: '492e', 0x2D80: '792e',
    0x2D89: 'a92e', 0x2DA0: 'd92e', 0x2DD9: 'd7f4',
    0x0507: 'ddcb024ec2e906',
    0x04BA: '3a8283',                   # keyboard note-on transmit: MIDI Enables check
    0x02D5: 'cdac2c', 0x02DE: 'cd5032', # EDIT / MASTER button calls
    0x7DEB: '332e36',                   # "3.6" in the main-screen version string
    0x537E: 'ed53dd88',
    0x588D: 'fef82034',
    0x6CC4: 'dd35572053',
    0x55E5: 'afd386',
    0x56FE: 'afd386',
    0x5520: 'afd386',                   # paraphonic: oscillator DAC writes
    0x538C: 'ed531b89', 0x549D: 'ed534b8d', 0x54AB: 'ed538a8d', 0x54BA: 'ed53c98d',
    0x54C8: 'ed53088e', 0x54D6: 'ed53478e', 0x54E4: 'ed53868e', 0x54F2: 'ed53c58e',
    0x5500: 'ed53048f',
    **{a: '2fd383' for a in (0x15A5, 0x1659, 0x166D, 0x169C, 0x16A8, 0x16D7, 0x16EC,
                            0x1712, 0x1730, 0x174D, 0x1775, 0x17A5, 0x17D5, 0x17DB)},
}
A_FREE = (0x7AA2, 0x7DC8)        # all 0xFF in the original
RAM_ORG, RAM_END, C_RAMCODE = 0x9A00, 0xA000, 0x2A00
SVC_RAM, SVC_RAM_END, C_SVC = 0x9600, 0x98E0, 0x3D00   # EDIT hold, LED flash, envelope hooks
D5_ORG, D5_END, D5_OFF = 0xF000, 0x10000, 0x5000        # envelope code: bank D page 5 (blank in Moog's image)
D6_OFF = 0x6000                                          # arp + sequencer pages, MIDI: bank D page 6 (PAGE D6)
D7_OFF = 0x7000                                          # recording, step Edit, arp patterns: bank D page 7 (PAGE D7)
PARA_RAM, PARA_RAM_END, C_PARA = 0x9200, 0x95C0, 0x1C40  # paraphonic block (copied at boot)
RAM2, RAM2_END, C_RAM2 = 0x8792, 0x9177, 0x2000          # firmware RAM code (copied at boot from C:2000)
# CC handler table entries we take over (RAM 9077 + 2*CC): original handler expected there
EXPECT_CC = {n: 0x1807 for n in range(89, 114)}  # ignored by the stock firmware
C_NAMES = 0x0864
OLD_NAMES = 0x04D7


def load(path):
    bank, image, stored, calc = vs.decode(open(path, 'rb').read())
    assert stored == calc, f'{path}: checksum mismatch'
    return bank, bytearray(image)


def main(src_dir, out_dir):
    banks = {}
    for f in sorted(os.listdir(src_dir)):
        if f.endswith('.syx'):
            b, img = load(os.path.join(src_dir, f))
            banks[b] = img
    A, C, D = banks['A'], banks['C'], banks['D']
    A0, C0, D0 = bytes(A), bytes(C), bytes(D)
    assert all(x == 0xFF for x in D0[0x5000:0x8000]), 'bank D pages 5-7 are not blank'

    # self-check of the stored boot checksums in the original A
    assert int.from_bytes(A0[0xD0:0xD3], 'big') == (sum(A0[:0xD0]) + sum(A0[0xE0:])) & 0xFFFFFF
    assert int.from_bytes(A0[0xD8:0xDB], 'big') == sum(C0) & 0xFFFFFF
    assert int.from_bytes(A0[0xDC:0xDF], 'big') == sum(banks['D']) & 0xFFFFFF

    src = '\n'.join(open(os.path.join(HERE, f)).read() for f in ('arp.asm', 'env.asm', 'seq.asm', 'd7.asm', 'para.asm'))
    asm, segs = assemble(src)
    errs = check_listing(asm)
    ncode = sum(1 for x in asm.listing if x[2] == 'code')
    print(f'assembler cross-check: {ncode} instructions, {errs} errors')
    assert errs == 0

    # no two segments may share an address in the same address space
    spans = sorted((t or '', o, o + len(d)) for (o, d), t in zip(segs, asm.tags) if d)
    for (t1, o1, e1), (t2, o2, e2) in zip(spans, spans[1:]):
        assert not (t1 == t2 and o2 < e1), f'segments overlap: {t1}:{o1:04X}-{e1:04X} and {t2}:{o2:04X}-{e2:04X}'
    for (org, data), tag in zip(segs, asm.tags):
        end = org + len(data)
        if tag in ('D6', 'D7'):
            assert D5_ORG <= org and end <= D5_END
            off = (D6_OFF if tag == 'D6' else D7_OFF) + org - 0xF000
            assert all(x == 0xFF for x in D0[off:off + len(data)]), f'bank D page {tag[1]} target not free'
            D[off:off + len(data)] = data
            continue
        assert tag is None, tag
        if org < 0x8000:
            if A_FREE[0] <= org < A_FREE[1]:
                assert end <= A_FREE[1], 'bank A free space overflow'
                assert all(x == 0xFF for x in A0[org:end]), 'bank A target not free'
            else:
                exp = bytes.fromhex(EXPECT_A[org])
                assert A0[org:org + len(exp)] == exp, f'unexpected original bytes at A:{org:04X}'
                assert len(data) <= len(exp) + 1, f'patch at A:{org:04X} too long'
                if len(data) > len(exp):   # the trailing NOP at 537E sits inside the old 4-byte insn
                    assert org == 0x537E
            A[org:end] = data
        elif RAM2 <= org < RAM2_END:
            assert len(data) == 2 and (org - 0x9077) % 2 == 0, f'RAM2 patch at {org:04X}: CC table entries only'
            n = (org - 0x9077) // 2
            off = C_RAM2 + (org - RAM2)
            assert n in EXPECT_CC and C0[off] | C0[off + 1] << 8 == EXPECT_CC[n], f'CC {n}: unexpected original handler'
            C[off:off + 2] = data
        elif PARA_RAM <= org < PARA_RAM_END:
            assert end <= PARA_RAM_END
            off = C_PARA + (org - PARA_RAM)
            assert all(x == 0xFF for x in C0[off:off + len(data)]), 'bank C paraphonic target not free'
            C[off:off + len(data)] = data
        elif D5_ORG <= org < D5_END:
            assert end <= D5_END
            off = D5_OFF + org - 0xF000
            assert all(x == 0xFF for x in D0[off:off + len(data)]), 'bank D page 5 target not free'
            D[off:off + len(data)] = data
        elif SVC_RAM <= org < SVC_RAM_END:
            assert end <= SVC_RAM_END
            off = C_SVC + (org - SVC_RAM)
            assert all(x == 0xFF for x in C0[off:off + len(data)]), 'bank C EDIT-hold target not free'
            C[off:off + len(data)] = data
        elif RAM_ORG <= org < RAM_END:
            assert end <= RAM_END
            off = C_RAMCODE + (org - RAM_ORG)
            assert all(x == 0xFF for x in C0[off:off + len(data)]), 'bank C target not free'
            C[off:off + len(data)] = data
        else:
            raise SystemExit(f'segment at {org:04X} has no home')
    syms = asm.syms
    print(f"bank A free space used: 7AB0-{syms['a_end'] - 1:04X} ({syms['a_end'] - 0x7AB0} bytes)")
    print(f"RAM engine: 9A00-{syms['ram_end'] - 1:04X} ({syms['ram_end'] - 0x9A00} of 1536 bytes)")
    print(f"paraphonic block: 9200-{syms['para_end'] - 1:04X} ({syms['para_end'] - 0x9200} of 960 bytes)")

    # the copied Edit handler tables must match the originals exactly
    for name, old in (('t_cbr', 0x2E01), ('t_enter', 0x2E19), ('t_exit', 0x2E49),
                      ('t_minus', 0x2E79), ('t_plus', 0x2EA9), ('t_cursor', 0x2ED9)):
        n = 24 if name == 't_cbr' else 48
        new = syms[name]
        for k in range(0, n, 1 if name == 't_cbr' else 2):
            if k == 20 and name in ('t_enter', 't_minus', 't_plus'):
                continue                # Keyboard Modes handlers replaced on purpose
            w = 1 if name == 't_cbr' else 2
            assert A[new + k:new + k + w] == A0[old + k:old + k + w], f'{name} entry {k} differs from original table'

    # Edit item names: 24 originals + ours, blank rows to the end of the last 4-item list page
    names = bytearray(C0[OLD_NAMES:OLD_NAMES + 24 * 18])
    ours = [' Arpeggiator', ' Step Sequencer', ' Filter Envelope', ' Volume Envelope', ' Oscillator Tune']
    ours += [''] * (-(24 + len(ours)) % 4)
    for t in ours:
        s = bytearray(t.ljust(18).encode())
        s[-1] |= 0x80
        names += s
    assert all(x == 0xFF for x in C0[C_NAMES:C_NAMES + len(names)])
    assert C_NAMES + len(names) <= 0x1000
    C[C_NAMES:C_NAMES + len(names)] = names

    print(f"EDIT-hold block: 9600-{syms['svc_end'] - 1:04X}; envelope RAM hooks 9798-{syms['e_ram_end'] - 1:04X}")
    print(f"envelope code (bank D page 5): F000-{syms['env_end'] - 1:04X} ({syms['env_end'] - 0xF000} of 4096 bytes)")
    print(f"arp + sequencer pages, MIDI (bank D page 6): F000-{syms['d6_end'] - 1:04X} ({syms['d6_end'] - 0xF000} of 4096 bytes)")
    print(f"recording, step Edit, arp patterns (bank D page 7): F000-{syms['d7_end'] - 1:04X} ({syms['d7_end'] - 0xF000} of 4096 bytes)")

    # boot-time checksums held in bank A (checked by the boot bank at power-on)
    A[0xD8:0xDB] = (sum(C) & 0xFFFFFF).to_bytes(3, 'big')
    A[0xDC:0xDF] = (sum(D) & 0xFFFFFF).to_bytes(3, 'big')
    A[0xD0:0xD3] = ((sum(A[:0xD0]) + sum(A[0xE0:])) & 0xFFFFFF).to_bytes(3, 'big')

    os.makedirs(out_dir, exist_ok=True)
    for b, img in (('A', A), ('C', C), ('D', D)):
        open(os.path.join(out_dir, f'bank_{b}_os40.bin'), 'wb').write(img)
        open(os.path.join(out_dir, f'bank_{b}_os40.syx'), 'wb').write(vs.encode(bytes(img), b))
    for b, img, img0 in (('A', A, A0), ('C', C, C0), ('D', D, D0)):
        print(f'bank {b}: {sum(1 for x, y in zip(img, img0) if x != y)} bytes changed')
    print('A header D0-DF:', A[0xD0:0xE0].hex(' '))
    with open(os.path.join(out_dir, 'os40_symbols.txt'), 'w') as f:
        for k, v in sorted(syms.items(), key=lambda kv: kv[1]):
            f.write(f'{v:04X} {k}\n')
    return A, C, asm


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
