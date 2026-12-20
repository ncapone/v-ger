"""Compact Z80 (+Z180 IN0/OUT0/MLT/TST/OTIM) interpreter for testing the Voyager patch.

Memory model (logical, as configured by the Voyager OS: CBAR=0xFB):
  0000-7FFF  bank A image (ROM, writes ignored)
  8000-EFFF  RAM
  F000-FFFF  4 KB window: physical F000 + CBR*0x1000 -> C pages (CBR 1..8) or D pages (CBR 9..16)
"""


class Halt(Exception):
    pass


def parity(v):
    v &= 0xFF
    v ^= v >> 4; v ^= v >> 2; v ^= v >> 1
    return (v & 1) == 0


SF, ZF, HF, PF, NF, CF = 0x80, 0x40, 0x10, 0x04, 0x02, 0x01


class CPU:
    def __init__(self, bankA, bankC, bankD=None):
        self.A_img = bytearray(bankA)
        self.C_img = bytearray(bankC)
        self.D_img = bytearray(bankD) if bankD else bytearray(b'\xff' * 0x8000)
        self.ram = bytearray(0x7000)  # 8000-EFFF
        self.cbr = 0
        self.ioregs = bytearray(256)
        self.io_out = []          # (port, value)
        self.in_hook = None       # fn(port)->value
        self.a = self.f = self.b = self.c = self.d = self.e = self.h = self.l = 0
        self.a_ = self.f_ = self.b_ = self.c_ = self.d_ = self.e_ = self.h_ = self.l_ = 0
        self.ix = self.iy = 0
        self.sp = 0xAFFD
        self.pc = 0
        self.i = 0
        self.iff = 0
        self.stops = {}           # addr -> name: stop when PC reaches it
        self.traps = {}           # addr -> fn(cpu): emulate a routine, then RET
        self.steps = 0
        self.trace = None
        self.hist = []

    # ---------------- memory
    def rd(self, a):
        a &= 0xFFFF
        if a < 0x8000:
            return self.A_img[a]
        if a < 0xF000:
            return self.ram[a - 0x8000]
        cbr = self.cbr
        if 1 <= cbr <= 8:
            return self.C_img[(cbr - 1) * 0x1000 + (a - 0xF000)]
        if 9 <= cbr <= 16:
            return self.D_img[(cbr - 9) * 0x1000 + (a - 0xF000)]
        return 0xFF

    def wr(self, a, v):
        a &= 0xFFFF
        if 0x8000 <= a < 0xF000:
            self.ram[a - 0x8000] = v & 0xFF

    def rw(self, a):
        return self.rd(a) | self.rd(a + 1) << 8

    def ww(self, a, v):
        self.wr(a, v & 0xFF); self.wr(a + 1, (v >> 8) & 0xFF)

    def fetch(self):
        v = self.rd(self.pc); self.pc = (self.pc + 1) & 0xFFFF
        return v

    def fetchw(self):
        lo = self.fetch(); return lo | self.fetch() << 8

    def push(self, v):
        self.sp = (self.sp - 2) & 0xFFFF; self.ww(self.sp, v)

    def pop(self):
        v = self.rw(self.sp); self.sp = (self.sp + 2) & 0xFFFF; return v

    # ---------------- io
    def port_in(self, p):
        if self.in_hook:
            v = self.in_hook(p)
            if v is not None:
                return v & 0xFF
        return 0xFF

    def port_out(self, p, v):
        self.io_out.append((p, v))

    def in0(self, p):
        if p == 0x38: return self.cbr
        if p == 0x10: return self.ioregs[0x10]
        return self.ioregs[p]

    def out0(self, p, v):
        if p == 0x38: self.cbr = v
        self.ioregs[p] = v
        self.io_out.append(('int', p, v))

    # ---------------- register helpers
    def get_r(self, i):
        return (self.b, self.c, self.d, self.e, self.h, self.l, None, self.a)[i] if i != 6 else self.rd(self.hl)

    def set_r(self, i, v):
        v &= 0xFF
        if i == 0: self.b = v
        elif i == 1: self.c = v
        elif i == 2: self.d = v
        elif i == 3: self.e = v
        elif i == 4: self.h = v
        elif i == 5: self.l = v
        elif i == 6: self.wr(self.hl, v)
        else: self.a = v

    @property
    def hl(self): return self.h << 8 | self.l
    @hl.setter
    def hl(self, v): self.h, self.l = (v >> 8) & 0xFF, v & 0xFF
    @property
    def bc(self): return self.b << 8 | self.c
    @bc.setter
    def bc(self, v): self.b, self.c = (v >> 8) & 0xFF, v & 0xFF
    @property
    def de(self): return self.d << 8 | self.e
    @de.setter
    def de(self, v): self.d, self.e = (v >> 8) & 0xFF, v & 0xFF
    @property
    def af(self): return self.a << 8 | self.f
    @af.setter
    def af(self, v): self.a, self.f = (v >> 8) & 0xFF, v & 0xFF

    def get_rp(self, i):
        return (self.bc, self.de, self.hl, self.sp)[i]

    def set_rp(self, i, v):
        v &= 0xFFFF
        if i == 0: self.bc = v
        elif i == 1: self.de = v
        elif i == 2: self.hl = v
        else: self.sp = v

    def cond(self, cc):
        f = self.f
        return [not f & ZF, bool(f & ZF), not f & CF, bool(f & CF),
                not f & PF, bool(f & PF), not f & SF, bool(f & SF)][cc]

    # ---------------- ALU
    def alu(self, op, v):
        a = self.a
        if op in (0, 1):  # ADD ADC
            c = 1 if (op == 1 and self.f & CF) else 0
            r = a + v + c
            f = (r & 0x80) | (ZF if (r & 0xFF) == 0 else 0)
            if (a & 0xF) + (v & 0xF) + c > 0xF: f |= HF
            if ((a ^ ~v) & (a ^ r)) & 0x80: f |= PF
            if r > 0xFF: f |= CF
            self.a = r & 0xFF; self.f = f
        elif op in (2, 3, 7):  # SUB SBC CP
            c = 1 if (op == 3 and self.f & CF) else 0
            r = a - v - c
            f = NF | (r & 0x80) | (ZF if (r & 0xFF) == 0 else 0)
            if (a & 0xF) - (v & 0xF) - c < 0: f |= HF
            if ((a ^ v) & (a ^ r)) & 0x80: f |= PF
            if r < 0: f |= CF
            self.f = f
            if op != 7: self.a = r & 0xFF
        else:
            if op == 4: r = a & v; h = HF
            elif op == 5: r = a ^ v; h = 0
            else: r = a | v; h = 0
            self.a = r & 0xFF
            self.f = (r & 0x80) | (ZF if r == 0 else 0) | h | (PF if parity(r) else 0)

    def inc8(self, v):
        r = (v + 1) & 0xFF
        self.f = (self.f & CF) | (r & 0x80) | (ZF if r == 0 else 0) | (HF if (v & 0xF) == 0xF else 0) | (PF if v == 0x7F else 0)
        return r

    def dec8(self, v):
        r = (v - 1) & 0xFF
        self.f = (self.f & CF) | NF | (r & 0x80) | (ZF if r == 0 else 0) | (HF if (v & 0xF) == 0 else 0) | (PF if v == 0x80 else 0)
        return r

    def rot(self, op, v):
        c = self.f & CF
        if op == 0: r = ((v << 1) | (v >> 7)) & 0xFF; co = v >> 7
        elif op == 1: r = ((v >> 1) | (v << 7)) & 0xFF; co = v & 1
        elif op == 2: r = ((v << 1) | c) & 0xFF; co = v >> 7
        elif op == 3: r = ((v >> 1) | (c << 7)) & 0xFF; co = v & 1
        elif op == 4: r = (v << 1) & 0xFF; co = v >> 7
        elif op == 5: r = ((v >> 1) | (v & 0x80)) & 0xFF; co = v & 1
        elif op == 6: r = ((v << 1) | 1) & 0xFF; co = v >> 7
        else: r = v >> 1; co = v & 1
        self.f = (r & 0x80) | (ZF if r == 0 else 0) | (PF if parity(r) else 0) | (CF if co else 0)
        return r

    def add16(self, a, b):
        r = a + b
        self.f = (self.f & (SF | ZF | PF)) | (CF if r > 0xFFFF else 0) | (HF if (a & 0xFFF) + (b & 0xFFF) > 0xFFF else 0)
        return r & 0xFFFF

    def adc16(self, a, b, sub):
        c = self.f & CF
        if sub:
            r = a - b - c
            f = NF | (CF if r < 0 else 0)
            if ((a ^ b) & (a ^ r)) & 0x8000: f |= PF
            if (a & 0xFFF) - (b & 0xFFF) - c < 0: f |= HF
        else:
            r = a + b + c
            f = CF if r > 0xFFFF else 0
            if ((a ^ ~b) & (a ^ r)) & 0x8000: f |= PF
            if (a & 0xFFF) + (b & 0xFFF) + c > 0xFFF: f |= HF
        r &= 0xFFFF
        f |= (SF if r & 0x8000 else 0) | (ZF if r == 0 else 0)
        self.f = f
        return r

    # ---------------- execution
    def run(self, max_steps=2_000_000):
        while True:
            if self.pc in self.stops:
                return self.stops[self.pc]
            if self.pc in self.traps:
                self.traps[self.pc](self)
                self.pc = self.pop()
                continue
            self.step()
            self.steps += 1
            if self.steps > max_steps:
                raise Halt(f'step limit at {self.pc:04X}')

    def call(self, addr, ret_marker=0xFFF0, max_steps=2_000_000):
        """Call a subroutine and run until it returns."""
        self.stops[ret_marker] = '__ret__'
        self.push(ret_marker)
        self.pc = addr
        r = self.run(max_steps)
        del self.stops[ret_marker]
        return r

    def idx_get(self, pre):
        return self.ix if pre == 0xDD else self.iy

    def idx_set(self, pre, v):
        if pre == 0xDD: self.ix = v & 0xFFFF
        else: self.iy = v & 0xFFFF

    def step(self):
        pc0 = self.pc
        self.hist.append(pc0)
        if len(self.hist) > 64: del self.hist[0]
        op = self.fetch()
        if self.trace: self.trace(self, pc0, op)
        if op in (0xDD, 0xFD):
            return self.exec_idx(op)
        if op == 0xCB:
            return self.exec_cb(None, 0)
        if op == 0xED:
            return self.exec_ed()
        x, y, z = op >> 6, (op >> 3) & 7, op & 7
        p, q = y >> 1, y & 1
        if x == 1:
            if op == 0x76: raise Halt(f'HALT at {pc0:04X}')
            self.set_r(y, self.get_r(z)); return
        if x == 2:
            self.alu(y, self.get_r(z)); return
        if x == 0:
            if z == 0:
                if y == 0: return
                if y == 1: self.af, self.a_, self.f_ = (self.a_ << 8 | self.f_), self.a, self.f; return
                d = self.fetch(); d = d - 256 if d > 127 else d
                if y == 2:
                    self.b = (self.b - 1) & 0xFF
                    if self.b: self.pc = (self.pc + d) & 0xFFFF
                    return
                if y == 3: self.pc = (self.pc + d) & 0xFFFF; return
                if self.cond(y - 4): self.pc = (self.pc + d) & 0xFFFF
                return
            if z == 1:
                if q == 0: self.set_rp(p, self.fetchw())
                else: self.hl = self.add16(self.hl, self.get_rp(p))
                return
            if z == 2:
                if q == 0:
                    if p == 0: self.wr(self.bc, self.a)
                    elif p == 1: self.wr(self.de, self.a)
                    elif p == 2: self.ww(self.fetchw(), self.hl)
                    else: self.wr(self.fetchw(), self.a)
                else:
                    if p == 0: self.a = self.rd(self.bc)
                    elif p == 1: self.a = self.rd(self.de)
                    elif p == 2: self.hl = self.rw(self.fetchw())
                    else: self.a = self.rd(self.fetchw())
                return
            if z == 3:
                v = self.get_rp(p); self.set_rp(p, v + (1 if q == 0 else -1)); return
            if z == 4: self.set_r(y, self.inc8(self.get_r(y))); return
            if z == 5: self.set_r(y, self.dec8(self.get_r(y))); return
            if z == 6: self.set_r(y, self.fetch()); return
            if z == 7:
                a = self.a
                if y == 0: c = a >> 7; self.a = ((a << 1) | c) & 0xFF
                elif y == 1: c = a & 1; self.a = (a >> 1) | (c << 7)
                elif y == 2: c = a >> 7; self.a = ((a << 1) | (self.f & CF)) & 0xFF
                elif y == 3: c = a & 1; self.a = (a >> 1) | ((self.f & CF) << 7)
                elif y == 4: raise Halt('DAA not implemented')
                elif y == 5: self.a = (~a) & 0xFF; self.f |= HF | NF; return
                elif y == 6: self.f = (self.f & (SF | ZF | PF)) | CF; return
                else:
                    c = self.f & CF
                    self.f = (self.f & (SF | ZF | PF)) | (0 if c else CF) | (HF if c else 0); return
                self.f = (self.f & (SF | ZF | PF)) | (CF if c else 0); return
        # x == 3
        if z == 0:
            if self.cond(y): self.pc = self.pop()
            return
        if z == 1:
            if q == 0:
                v = self.pop()
                if p == 3: self.af = v
                else: self.set_rp(p, v)
                return
            if p == 0: self.pc = self.pop(); return
            if p == 1:
                self.b, self.b_ = self.b_, self.b; self.c, self.c_ = self.c_, self.c
                self.d, self.d_ = self.d_, self.d; self.e, self.e_ = self.e_, self.e
                self.h, self.h_ = self.h_, self.h; self.l, self.l_ = self.l_, self.l; return
            if p == 2: self.pc = self.hl; return
            self.sp = self.hl; return
        if z == 2:
            t = self.fetchw()
            if self.cond(y): self.pc = t
            return
        if z == 3:
            if y == 0: self.pc = self.fetchw(); return
            if y == 2: self.port_out(self.fetch(), self.a); return
            if y == 3: self.a = self.port_in(self.fetch()); return
            if y == 4:
                v = self.rw(self.sp); self.ww(self.sp, self.hl); self.hl = v; return
            if y == 5: self.de, self.hl = self.hl, self.de; return
            if y == 6: self.iff = 0; return
            if y == 7: self.iff = 1; return
        if z == 4:
            t = self.fetchw()
            if self.cond(y): self.push(self.pc); self.pc = t
            return
        if z == 5:
            if q == 0:
                self.push(self.af if p == 3 else self.get_rp(p)); return
            if p == 0:
                t = self.fetchw(); self.push(self.pc); self.pc = t; return
        if z == 6:
            self.alu(y, self.fetch()); return
        if z == 7:
            self.push(self.pc); self.pc = y * 8; return
        raise Halt(f'unimplemented opcode {op:02X} at {pc0:04X}')

    def exec_cb(self, pre, d):
        if pre is None:
            op = self.fetch()
            addr = self.hl
        else:
            op = self.fetch()
            addr = (self.idx_get(pre) + d) & 0xFFFF
        x, y, z = op >> 6, (op >> 3) & 7, op & 7
        if pre is None and z != 6:
            v = self.get_r(z)
        else:
            v = self.rd(addr)
        if x == 0:
            r = self.rot(y, v)
        elif x == 1:
            b = v & (1 << y)
            self.f = (self.f & CF) | HF | (0 if b else ZF | PF) | (SF if (y == 7 and b) else 0)
            return
        elif x == 2:
            r = v & ~(1 << y) & 0xFF
        else:
            r = v | (1 << y)
        if pre is None and z != 6:
            self.set_r(z, r)
        else:
            self.wr(addr, r)

    def exec_ed(self):
        pc0 = self.pc - 1
        op = self.fetch()
        x, y, z = op >> 6, (op >> 3) & 7, op & 7
        p, q = y >> 1, y & 1
        if x == 0:
            if z == 0:      # IN0 r,(n)
                v = self.in0(self.fetch())
                if y != 6: self.set_r(y, v)
                self.f = (self.f & CF) | (v & 0x80) | (ZF if v == 0 else 0) | (PF if parity(v) else 0)
                return
            if z == 1:      # OUT0 (n),r
                self.out0(self.fetch(), self.get_r(y)); return
            if z == 4:      # TST r
                v = self.a & self.get_r(y)
                self.f = (v & 0x80) | (ZF if v == 0 else 0) | HF | (PF if parity(v) else 0); return
        if x == 1:
            if z == 2:
                self.hl = self.adc16(self.hl, self.get_rp(p), sub=(q == 0)); return
            if z == 3:
                t = self.fetchw()
                if q == 0: self.ww(t, self.get_rp(p))
                else: self.set_rp(p, self.rw(t))
                return
            if z == 4:
                if q == 1:  # MLT rr  (ED 4C/5C/6C/7C)
                    v = self.get_rp(p); self.set_rp(p, (v >> 8) * (v & 0xFF)); return
                if y == 0:  # NEG
                    a = self.a; self.a = 0; self.alu(2, a); return
                if op == 0x64:  # TST n
                    v = self.a & self.fetch()
                    self.f = (v & 0x80) | (ZF if v == 0 else 0) | HF | (PF if parity(v) else 0); return
            if z == 5:
                self.pc = self.pop(); return  # RETN / RETI
            if z == 7 and y == 0:
                self.i = self.a; return
            if z == 6:
                return  # IM 0/1/2
        if x == 2:
            if op in (0xA0, 0xB0, 0xA8, 0xB8):
                delta = 1 if op in (0xA0, 0xB0) else -1
                while True:
                    self.wr(self.de, self.rd(self.hl))
                    self.hl = (self.hl + delta) & 0xFFFF
                    self.de = (self.de + delta) & 0xFFFF
                    self.bc = (self.bc - 1) & 0xFFFF
                    if op in (0xA0, 0xA8) or self.bc == 0:
                        break
                self.f = (self.f & (SF | ZF | CF)) | (PF if self.bc else 0)
                return
            if op == 0x83:  # OTIM
                self.out0(self.c, self.rd(self.hl))
                self.hl = (self.hl + 1) & 0xFFFF
                self.c = (self.c + 1) & 0xFF
                self.b = (self.b - 1) & 0xFF
                self.f = NF | (ZF if self.b == 0 else 0)
                return
        raise Halt(f'unimplemented ED {op:02X} at {pc0:04X}')

    def exec_idx(self, pre):
        pc0 = self.pc - 1
        op = self.fetch()
        I = self.idx_get(pre)

        def disp():
            d = self.fetch(); return d - 256 if d > 127 else d
        if op == 0xCB:
            d = disp(); return self.exec_cb(pre, d)
        if op == 0x21: self.idx_set(pre, self.fetchw()); return
        if op == 0x22: self.ww(self.fetchw(), I); return
        if op == 0x2A: self.idx_set(pre, self.rw(self.fetchw())); return
        if op == 0x23: self.idx_set(pre, I + 1); return
        if op == 0x2B: self.idx_set(pre, I - 1); return
        if op in (0x09, 0x19, 0x29, 0x39):
            src = {0x09: self.bc, 0x19: self.de, 0x29: I, 0x39: self.sp}[op]
            self.idx_set(pre, self.add16(I, src)); return
        if op == 0x34:
            a = (I + disp()) & 0xFFFF; self.wr(a, self.inc8(self.rd(a))); return
        if op == 0x35:
            a = (I + disp()) & 0xFFFF; self.wr(a, self.dec8(self.rd(a))); return
        if op == 0x36:
            a = (I + disp()) & 0xFFFF; self.wr(a, self.fetch()); return
        if op == 0xE1: self.idx_set(pre, self.pop()); return
        if op == 0xE5: self.push(I); return
        if op == 0xE9: self.pc = I; return
        if op == 0xF9: self.sp = I; return
        if op == 0xE3:
            v = self.rw(self.sp); self.ww(self.sp, I); self.idx_set(pre, v); return
        x, y, z = op >> 6, (op >> 3) & 7, op & 7
        if x == 1 and (z == 6) != (y == 6) and op != 0x76:
            a = (I + disp()) & 0xFFFF
            if z == 6: self.set_r(y, self.rd(a))
            else: self.wr(a, self.get_r(z))
            return
        if x == 2 and z == 6:
            self.alu(y, self.rd((I + disp()) & 0xFFFF)); return
        raise Halt(f'unimplemented {pre:02X} {op:02X} at {pc0:04X}')
