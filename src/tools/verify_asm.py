"""Cross-check the assembler against the independent z80dis-based decoder.

For every code instruction in a listing: decode the emitted bytes with z180.decode
(z80dis + Z180 extensions), check the length matches, the mnemonic matches, and that
re-assembling the decoder's text at the same address gives identical bytes.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from z180 import decode
from z80asm import Assembler, split_ops


def check_listing(asm, label_syms=None):
    errors = 0
    for pc, b, kind, mn, ops, ln in asm.listing:
        if kind != 'code':
            continue
        ln_, txt, info = decode(b + b'\0\0\0', pc)
        if ln_ != len(b):
            print(f'LEN MISMATCH line {ln} {pc:04X} {mn} {ops} bytes={b.hex()} decoded={txt} len={ln_}')
            errors += 1
            continue
        dmn = txt.split()[0].upper()
        if dmn != mn:
            print(f'MNEMONIC MISMATCH line {ln} {pc:04X} {mn} {ops} -> {txt}')
            errors += 1
            continue
        parts = txt.split(None, 1)
        a2 = Assembler(); a2._defined = set()
        try:
            b2 = bytes(a2.enc(dmn, split_ops(parts[1]) if len(parts) > 1 else [], pc, True))
        except Exception as e:
            print(f'REASSEMBLE FAIL line {ln} {pc:04X} {txt}: {e}')
            errors += 1
            continue
        if b2 != b:
            print(f'BYTES MISMATCH line {ln} {pc:04X} {mn} {ops}: {b.hex()} vs reasm({txt})={b2.hex()}')
            errors += 1
    return errors


if __name__ == '__main__':
    from z80asm import assemble
    src = open(sys.argv[1]).read()
    a, segs = assemble(src)
    n = sum(1 for x in a.listing if x[2] == 'code')
    e = check_listing(a)
    print(f'{n} instructions checked, {e} errors')
