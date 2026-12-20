"""Z180 decoding helpers on top of z80dis, plus a simple banked memory model."""
from z80dis import z80

R8 = ['B', 'C', 'D', 'E', 'H', 'L', '(HL)', 'A']


def decode(buf, addr):
    """Return (length, text, info) for the instruction at buf[0:]. info holds
    branch/target data: dict(kind=..., target=..., cond=bool)."""
    b = buf + b'\x00' * 4
    if b[0] == 0xED:
        o = b[1]
        if o < 0x40 and (o & 7) == 0:
            r = (o >> 3) & 7
            return 3, f'IN0 {R8[r] if r != 6 else "F"},(0x{b[2]:02X})', {}
        if o < 0x40 and (o & 7) == 1 and ((o >> 3) & 7) != 6:
            return 3, f'OUT0 (0x{b[2]:02X}),{R8[(o >> 3) & 7]}', {}
        if o < 0x40 and (o & 7) == 4:
            return 2, f'TST {R8[(o >> 3) & 7]}', {}
        if o in (0x4C, 0x5C, 0x6C, 0x7C):
            return 2, f'MLT {["BC","DE","HL","SP"][(o >> 4) - 4]}', {}
        if o == 0x64:
            return 3, f'TST 0x{b[2]:02X}', {}
        if o == 0x74:
            return 3, f'TSTIO 0x{b[2]:02X}', {}
        if o == 0x76:
            return 2, 'SLP', {}
        z = {0x83: 'OTIM', 0x8B: 'OTDM', 0x93: 'OTIMR', 0x9B: 'OTDMR'}
        if o in z:
            return 2, z[o], {}
    d = z80.decode(b[:4], addr)
    ln = d.len or 1
    txt = z80.disasm(b[:4], addr)
    info = {}
    op = b[0]
    imm16 = b[1] | b[2] << 8
    if op == 0xC3:
        info = dict(kind='jp', target=imm16, cond=False)
    elif op == 0xCD:
        info = dict(kind='call', target=imm16, cond=False)
    elif (op & 0xC7) == 0xC2:
        info = dict(kind='jp', target=imm16, cond=True)
    elif (op & 0xC7) == 0xC4:
        info = dict(kind='call', target=imm16, cond=True)
    elif op == 0x18:
        info = dict(kind='jp', target=(addr + 2 + (b[1] ^ 0x80) - 0x80) & 0xFFFF, cond=False)
    elif op in (0x20, 0x28, 0x30, 0x38, 0x10):
        info = dict(kind='jp', target=(addr + 2 + (b[1] ^ 0x80) - 0x80) & 0xFFFF, cond=True)
    elif op == 0xC9:
        info = dict(kind='ret', cond=False)
    elif (op & 0xC7) == 0xC0:
        info = dict(kind='ret', cond=True)
    elif op in (0xE9,):
        info = dict(kind='jpind', cond=False)
    elif op == 0xED and b[1] in (0x4D, 0x45):
        info = dict(kind='ret', cond=False)
    elif (op & 0xC7) == 0xC7:
        info = dict(kind='rst', target=op & 0x38, cond=False)
    elif op in (0xDD, 0xFD) and b[1] == 0xE9:
        info = dict(kind='jpind', cond=False)
    if not txt:
        txt = 'db ' + ' '.join(f'{x:02X}' for x in b[:ln])
    return ln, txt, info


class Bank:
    """A view of one 32 KB image at a logical base address."""
    def __init__(self, data, base, name):
        self.data, self.base, self.name = data, base, name

    def has(self, a):
        return self.base <= a < self.base + len(self.data)

    def get(self, a, n=4):
        o = a - self.base
        return self.data[o:o + n]


def disasm(view, start, count=40, show=True):
    a = start
    out = []
    for _ in range(count):
        buf = view.get(a, 4)
        if len(buf) == 0:
            break
        ln, txt, info = decode(buf, a)
        line = f'{a:04X}  {view.get(a, ln).hex():10s} {txt}'
        out.append(line)
        a += ln
    if show:
        print('\n'.join(out))
    return out
