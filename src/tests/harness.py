"""Emulator harness: patched bank A/C images + real firmware routines."""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
from z180emu import CPU, Halt  # noqa

BUILD = os.environ.get('OS40_BUILD', os.path.join(HERE, '..', 'build'))
OUT = os.path.join(HERE, '..', 'out')


def syms():
    d = {}
    for line in open(os.path.join(BUILD, 'os40_symbols.txt')):
        a, n = line.split()
        d[n] = int(a, 16)
    return d


S = None


class Rig:
    def __init__(self, patched=True):
        global S
        S = syms()
        self.S = S
        A = open(os.path.join(BUILD if patched else OUT, 'bank_A_os40.bin' if patched else 'bank_A.bin'), 'rb').read()
        C = open(os.path.join(BUILD if patched else OUT, 'bank_C_os40.bin' if patched else 'bank_C.bin'), 'rb').read()
        dp = os.path.join(BUILD, 'bank_D_os40.bin')
        D = open(dp if patched and os.path.exists(dp) else os.path.join(OUT, 'bank_D.bin'), 'rb').read()
        self.cpu = cpu = CPU(A, C, D)
        cpu.ix = 0x8190
        cpu.sp = 0xAFF0
        self.lcd = {}           # (row, x) -> (text, inverse)
        self.printlog = []
        cpu.in_hook = lambda p: 0xFF
        cpu.traps[0x24E5] = self._print
        cpu.traps[0x23AF] = self._printnum
        cpu.traps[0x2C12] = lambda c: None
        # boot: firmware RAM-code loader, then our init (stop at its tail call)
        cpu.call(0x6FE5)
        if patched:
            cpu.stops[0x525A] = 'init_done'
            cpu.push(0xFFF0)
            cpu.pc = S['a_init']
            r = cpu.run()
            assert r == 'init_done', r
            del cpu.stops[0x525A]
            cpu.pc = cpu.pop()
        cpu.iff = 1
        # state normally set during full boot
        self.m(0x81D6, self.m(0x81D6) | 1)             # local keyboard on
        cpu.wr(0x81DC, 0xC9)
        cpu.ww(0x81DD, cpu.rw(0x13CE))
        cpu.stops[0x0000] = 'RESET'

    # ---- display capture (replaces the LCD routines) ----
    def _print(self, cpu):
        hl = cpu.hl
        s = ''
        while True:
            ch = cpu.rd(hl); hl += 1
            s += chr(ch & 0x7F)
            if ch & 0x80:
                break
        cpu.hl = hl
        row, x = cpu.b & 7, cpu.c & 0x7F
        self.lcd[(row, x)] = (s, bool(cpu.c & 0x80))
        self.printlog.append((row, x, s, bool(cpu.c & 0x80)))
        # leave the registers as the firmware routine (24E5) does: B = 0 (DJNZ),
        # C past the text, D = 0 / FF (inverse mask), E = the CBR it restored, A clobbered
        inv = cpu.c & 0x80
        cpu.b = 0
        cpu.c = (cpu.c + 6 * len(s)) & 0xFF
        cpu.d = 0xFF if inv else 0
        cpu.e = cpu.cbr
        cpu.a = 0x5A

    def _printnum(self, cpu):
        self.lcd[(cpu.b & 7, cpu.c & 0x7F)] = (str(cpu.a).ljust(4), bool(cpu.c & 0x80))
        self.printlog.append((cpu.b & 7, cpu.c & 0x7F, str(cpu.a), bool(cpu.c & 0x80)))
        inv = cpu.c & 0x80                      # ends in 24E5: same register effects
        cpu.b, cpu.c = 0, (cpu.c + 24) & 0xFF
        cpu.d, cpu.e, cpu.a = (0xFF if inv else 0), cpu.cbr, 0x5A
        cpu.hl = 0x8153

    def screen(self):
        rows = {}
        for (r, x, s, inv) in self.printlog:
            line = rows.setdefault(r, [' '] * 22)
            col = x // 6
            for i, ch in enumerate(s):
                if col + i < 22:
                    line[col + i] = ch
        return ['%d|%s|' % (r, ''.join(rows.get(r, [' '] * 22))) for r in range(8)]

    # ---- helpers ----
    def m(self, a, v=None):
        if v is None:
            return self.cpu.rd(a)
        self.cpu.wr(a, v)

    def keys(self, notes, midi=()):
        for base in (0x80C0, 0x80E0):
            for i in range(16):
                self.m(base + i, 0)
        for n in notes:
            self.m(0x80C0 + n // 8, self.m(0x80C0 + n // 8) | (1 << (n % 8)))
        for n in midi:
            self.m(0x80E0 + n // 8, self.m(0x80E0 + n // 8) | (1 << (n % 8)))
        self.m(0x8128, self.m(0x8128) | 0x80)

    def note_routine(self):
        """What the main loop does when 8128 bit 7 is set: CALL 044E."""
        if self.m(0x8128) & 0x80:
            self.cpu.call(0x044E)
            return True
        return False

    def gate(self):
        op = self.cpu.rw(0x872F)
        return {0x80F6: True, 0x7FE6: False}.get(op, op)

    def pitch(self):
        ptr = self.cpu.rw(0x8742)
        return self.cpu.rd(ptr + 1) // 2

    def prt1_irq(self):
        """One 24 ppqn clock tick's worth of PRT1 interrupts: 32 while the engine runs
        its own Free clock (V_OWN = 1, V_FINE = 1: 32 subticks per tick), else one."""
        n = 32 if self.m(0x990F) == 1 and self.m(0x9911) == 1 else 1
        for _ in range(n):
            self.cpu.steps = 0
            self.cpu.call(0x6CBD)

    def prt1_raw(self):
        """Exactly one PRT1 interrupt."""
        self.cpu.steps = 0
        self.cpu.call(0x6CBD)

    def midi_rt(self, byte):
        self.cpu.a = byte
        self.cpu.call(0x588D)

    def edit(self, table):
        """Run one Edit-menu action through the firmware dispatcher."""
        cpu = self.cpu
        cpu.hl = self.S[table]
        cpu.call(0x2D3D)

    def enter_arp_page(self):
        self.m(0x8139, self.m(0x8139) & ~0x02)     # Edit LED on (bit = 0)
        self.m(0x8127, self.m(0x8127) | 0x02)      # inside an item
        self.m(0x8121, 24)
        self.lcd.clear(); self.printlog.clear()
        self.edit('t_enter')
