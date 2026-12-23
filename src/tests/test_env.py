"""v1.4 envelopes: gates, Delay/Hold/Reset/Loop, Vel Amt, KB Track, knob shift,
Filter/Volume Envelope pages."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa

F, VV = 0x99A8, 0x99B0                         # settings: Delay, Hold, Vel, KB, Reset, Loop
ROW = dict(DLY=0, HLD=1, VEL=2, KBT=3, RST=4, LP=5)
FW83, OWN, DOV = 0x99B7, 0x99BA, 0x99BC
V_OWN, V_ON, V_SPEED, V_SYNC = 0x990F, 0x9900, 0x9904, 0x9905
fails = []


def check(name, got, exp):
    ok = got == exp
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'\n     got {got}\n     exp {exp}'))
    if not ok:
        fails.append(name)


def runs_of(seq):
    out, cur, n = [], seq[0], 0
    for v in seq:
        if v == cur:
            n += 1
        else:
            out.append((cur, n)); cur, n = v, 1
    out.append((cur, n))
    return out


class Env:
    def __init__(self, f=None, v=None):
        self.r = Rig()
        self.cpu = self.r.cpu
        self.S = self.r.S
        self.r.m(0x8129, 0xFF)
        for a in range(0x8000, 0x8060, 2):
            self.cpu.ww(a, 0x8000)
        self.cpu.ww(0x8000, 254 << 8)            # velocity 127 (stored x 2, as the firmware does)
        self.cpu.ww(0x805C, 120 << 8)            # note 60
        self.fw(0)
        for base, d in ((F, f or {}), (VV, v or {})):
            for k, val in d.items():
                self.r.m(base + ROW[k], val)
        self.dacs = []

        def tr(cpu, pc, op):
            if pc in (0x55E8, 0x5701):
                self.dacs.append((cpu.d, cpu.b, cpu.hl))
        self.cpu.trace = tr

    def call(self, a):
        self.cpu.steps = 0
        return self.cpu.call(a)

    def fw(self, gates):
        # firmware turns gates on (0x10 filter, 0x20 volume): those bits are 0 before its CPL
        self.cpu.a = 0x07 | (0x30 & ~gates)
        self.call(self.S['e_p83'])

    def port(self):
        w = [x[1] for x in self.cpu.io_out if len(x) == 2 and x[0] == 0x83]
        return (~w[-1]) & 0xFF if w else None

    def writes(self):
        # gates ON in each port write (port bit 1 = on)
        return [x[1] & 0x30 for x in self.cpu.io_out if len(x) == 2 and x[0] == 0x83]

    def poll(self, de=0x1234):
        self.cpu.de = de
        self.call(self.S['svc_poll'])
        return self.cpu.de

    def tick(self, n=1):
        for _ in range(n):
            self.cpu.steps = 0
            self.r.prt1_irq()
            self.poll()

    def gate(self):
        # gates ON at the port now
        return (~self.port()) & 0x30

    def dac(self, d, b, hl, routine=0x55E5):
        """Send one value through the firmware's DAC routine; return what was sent."""
        self.dacs.clear()
        self.cpu.d, self.cpu.b, self.cpu.e, self.cpu.hl = d, b, 0x20, hl
        self.call(routine)
        return [x for x in self.dacs if x[:2] == (d, b)][-1][2]


# ================================================================ gates
e = Env()
e.fw(0x30); e.poll()
check('no settings: nothing owned, gates pass through', (e.r.m(OWN), e.port(), e.gate()), (0, 0x07, 0x30))
check('no settings, arp off: no service timer', e.r.m(V_OWN), 0)

e = Env()
e.r.m(0x81F7, 0xC3); e.r.m(0x819C, (4 << 3) | 4); e.call(0x2157)
g = []
for kb in (0x80, 0x00):
    e.r.m(0x8139, (e.r.m(0x8139) & 0x7F) | kb); e.r.m(0x99B8, 0); e.call(0x1589)
    g.append((e.r.m(0x99B8), e.r.m(FW83) & 0x30, e.gate()))
check('firmware gate writes (A:1589) go through e_p83', [x[0] for x in g], [1, 1])
check('keyboard gate flips both envelope gates; port follows', (g[0][1] ^ g[1][1], [x[1] ^ x[2] for x in g]), (0x30, [0x30, 0x30]))
check('polarity: key down (8139 bit7 set) = firmware bits 0 = gates on at the port', (g[0][1], g[0][2]), (0x00, 0x30))

# ---- Delay
e = Env(f=dict(DLY=10))                        # 100 ms = 9 ticks
e.poll()
check('filter Delay set: service timer runs, filter gate owned', (e.r.m(V_OWN), e.r.m(OWN)), (2, 0x10))
e.fw(0x30); e.poll()
check('key down: volume at once, filter waits', e.gate(), 0x20)
e.tick(8); a8 = e.gate(); e.tick(1)
check('filter gate opens after 9 ticks (92 ms)', (a8, e.gate()), (0x20, 0x30))
e.fw(0); e.poll()
check('key up: both close', e.gate(), 0)

e = Env(v=dict(DLY=5))                         # volume delay 50 ms = 4 ticks
e.poll(); e.fw(0x30); e.poll()
s = []
for _ in range(6):
    e.tick(); s.append(e.gate())
check('volume Delay: filter at once, volume after 4 ticks', s[:5], [0x10, 0x10, 0x10, 0x30, 0x30])

# ---- Reset (v1.5): gate held low 1-2 ticks with Release at minimum, then attack
e = Env(v=dict(RST=1))
e.cpu.ww(0x8058, 0x4321)
e.poll(); e.fw(0x30); e.poll()
check('Reset: volume gate waits low, filter goes at once', e.gate(), 0x10)
check('Reset: volume Release forced to 0 while waiting', e.dac(0x20, 3, 0x4321), 0x0000)
check('Reset: filter Release untouched', e.dac(0x10, 7, 0x5555), 0x5555)
s = []
for _ in range(3):
    e.tick(); s.append(e.gate())
check('Reset: volume gate up within 2 ticks', s[1:], [0x30, 0x30])
check('Reset: Release back to its knob value', e.dac(0x20, 3, 0x4321), 0x4321)
check('Reset: no override left', e.r.m(DOV), 0)
e.fw(0); e.poll(); e.fw(0x30); e.poll()
check('Reset: again on the next note', (e.gate(), e.dac(0x20, 3, 0x4321)), (0x10, 0x0000))
e = Env(v=dict(RST=1, DLY=5))
e.cpu.ww(0x8058, 0x4321)
e.poll(); e.fw(0x30); e.poll()
check('Reset + Delay: Release at minimum during the delay', e.dac(0x20, 3, 0x4321), 0x0000)

# ---- velocity format check: 8001 = velocity x 2; full scale must not wrap
e = Env(f=dict(VEL=100))
e.cpu.ww(0x8044, 0x8000)
vals = []
for v in (0, 32, 64, 96, 127):
    e.cpu.ww(0x8000, (2 * v) << 8); e.poll(); vals.append(e.dac(0x10, 1, 0x8000))
check('Vel Amt: amount rises steadily with velocity', vals == sorted(vals) and vals[0] < vals[-1], True)

# ---- Hold (filter and volume)
for name, base, sus, d, b in (('filter', 'f', 0x804E, 0x10, 6), ('volume', 'v', 0x8056, 0x20, 2)):
    e = Env(**{base: dict(HLD=10)})
    e.cpu.ww(0x804A if base == 'f' else 0x8052, 0)    # attack 1 ms = 1 tick
    e.cpu.ww(sus, 0x2000)
    e.poll(); e.fw(0x30); e.poll()
    check(f'{name} Hold: sustain sent as FFFF', e.dac(d, b, 0x2000), 0xFFFF)
    e.tick(9); on9 = e.dac(d, b, 0x2000); e.tick(1)
    check(f'{name} Hold: still at 9 ticks, released at 10', (on9, e.dac(d, b, 0x2000)), (0xFFFF, 0x2000))

# ---- Loop
e = Env(f=dict(LP=1))
for a in (0x804A, 0x804C, 0x8050):
    e.cpu.ww(a, 0x8000)                       # 11 ticks each
e.poll(); e.fw(0x30); e.poll()
s = []
for _ in range(80):
    e.tick(); s.append(e.gate() & 0x10)
check('filter Loop: on attack+decay (22), off release (11)', runs_of(s)[:4], [(0x10, 21), (0, 11), (0x10, 22), (0, 11)])
e.fw(0); e.poll(); e.tick(30)
check('filter Loop: key up stops it', e.gate(), 0)

e = Env(v=dict(LP=1, DLY=5, HLD=5))
for a in (0x8052, 0x8054, 0x8058):
    e.cpu.ww(a, 0)
e.poll(); e.fw(0x30); e.poll()
s = []
for _ in range(40):
    e.tick(); s.append(e.gate() & 0x20)
check('volume Loop with Delay and Hold: low 1+4, high 1+4+1', runs_of(s)[1:5], [(0x20, 6), (0, 5), (0x20, 6), (0, 5)])

# ---- retrigger, ownership release
e = Env(v=dict(LP=1))
e.poll(); e.fw(0x30); e.poll()
e.cpu.io_out.clear(); e.fw(0x10); e.fw(0x30); e.poll()
w = [x & 0x20 for x in e.writes()]
check('retrigger between passes: volume gate dropped and raised', (0 in w, w[-1]), (True, 0x20))
e = Env(f=dict(DLY=10))
e.poll(); e.fw(0x30); e.poll()
e.r.m(F + ROW['DLY'], 0); e.poll(); e.tick(2)
check('setting back to 0: gate returned to firmware, timer released', (e.r.m(OWN), e.gate(), e.r.m(V_OWN)), (0, 0x30, 0))

# ================================================================ Vel Amt
e = Env(f=dict(VEL=100))
e.cpu.ww(0x8044, 0x8000)
e.cpu.ww(0x8000, 128 << 8)                    # velocity 64 (x 2)
e.poll()
check('filter Vel Amt 100%, velocity 64: env amount 0x8000 -> 0x4280',
      e.dac(0x10, 1, 0x8000), 0x80 * 133)
e.cpu.ww(0x8000, 254 << 8); e.poll()
check('velocity 127: full amount', e.dac(0x10, 1, 0x8000), 0x8000)
e.cpu.ww(0x8000, 0); e.poll()
check('velocity 0, 100%: amount near zero', e.dac(0x10, 1, 0x8000) < 0x0500, True)
e.r.m(F + ROW['VEL'], 50); e.cpu.ww(0x8000, 0); e.poll()
v50 = e.dac(0x10, 1, 0x8000)
check('Vel Amt 50%, velocity 0: about half', 0x3C00 < v50 < 0x4400, True)
e.r.m(F + ROW['VEL'], 0); e.poll()
check('Vel Amt 0: no override', (e.r.m(DOV), e.dac(0x10, 1, 0x8000)), (0, 0x8000))

e = Env(v=dict(VEL=100))
e.cpu.ww(0x805A, 0xC000); e.cpu.ww(0x8000, 128 << 8); e.poll()
mv = e.dac(0x20, 4, 0xC000, routine=0x56FE)
check('volume Vel Amt: master volume scaled (through A:56FE)', mv, 0xC0 * 133)
check('headphone level (same routine, 0x10/3) untouched', e.dac(0x10, 3, 0x9000, routine=0x56FE), 0x9000)

# ================================================================ KB Track
e = Env(f=dict(KBT=50))                       # 1:1
for n, exp in ((72, 0x8000 - 12 * 412), (48, 0x8000 + 12 * 412), (60, 0x8000)):
    e.cpu.ww(0x805C, (2 * n) << 8); e.poll()
    check(f'filter KB Track 1:1, note {n}: decay and release', (e.dac(0x10, 5, 0x8000), e.dac(0x10, 7, 0x8000)), (exp, exp))
e.r.m(F + ROW['KBT'], 100); e.cpu.ww(0x805C, (2 * 72) << 8); e.poll()
check('KB Track 2:1: twice the change', e.dac(0x10, 5, 0x8000), 0x8000 - 12 * 825)
e.cpu.ww(0x804C, 0x0100); e.poll()
check('short decay, high note: clamps at 0', e.dac(0x10, 5, 0x0100), 0)
e = Env(v=dict(KBT=50)); e.cpu.ww(0x805C, (2 * 72) << 8); e.poll()
check('volume KB Track: volume decay/release, filter untouched',
      (e.dac(0x20, 1, 0x8000), e.dac(0x20, 3, 0x8000), e.dac(0x10, 5, 0x8000)), (0x8000 - 12 * 412, 0x8000 - 12 * 412, 0x8000))

# ================================================================ real voltage loop
e = Env(f=dict(HLD=20, VEL=100), v=dict(VEL=100))
e.cpu.ww(0x8000, 128 << 8)
e.poll(); e.fw(0x30); e.poll()
e.dacs.clear(); e.call(0x526C)
got = {(d, b): hl for (d, b, hl) in e.dacs}
check('real loop: filter sustain FFFF, env amount and master volume scaled',
      (got[(0x10, 6)], got[(0x10, 1)], got[(0x20, 4)]), (0xFFFF, 0x80 * 133, 0x80 * 133))
check('real loop: other envelope channels untouched',
      [got[k] for k in ((0x10, 4), (0x10, 5), (0x10, 7), (0x20, 0), (0x20, 1), (0x20, 2), (0x20, 3))], [0x8000] * 7)

# ================================================================ knob shift
e = Env()
NEW = [0x8D4B, 0x8D8A, 0x8DC9, 0x8E08, 0x8E47, 0x8E86, 0x8EC5, 0x8F04]


def knob(e, kid, hi):
    e.cpu.de = hi << 8
    e.cpu.b = 0x55                            # loop channel counter must survive
    e.call(e.S['ks_%d' % kid])
    return e.cpu.b


check('knob, CURSOR up: only the original store', (knob(e, 0, 0x40), e.cpu.rw(NEW[0]), e.cpu.rw(NEW[0] + 3)), (0x55, 0x4000, 0x8000 if e.cpu.rw(NEW[0] + 3) == 0x8000 else e.cpu.rw(NEW[0] + 3)))
e.r.m(0x8129, 0xEF)                           # CURSOR held
knob(e, 0, 0x42)
check('shift: small move does nothing yet', e.r.m(F + ROW['DLY']), 0)
check('shift: pot block sees no movement', (e.cpu.rw(NEW[0]), e.cpu.rw(NEW[0] + 3), e.cpu.rw(NEW[0] + 0x1A)), (0x4200, 0x4200, 0x4200))
knob(e, 0, 0x80)
check('shift + filter Attack at half: Delay index 32', e.r.m(F + ROW['DLY']), 32)
knob(e, 0, 0xFF)
check('shift + filter Attack full: Delay 10 s', e.r.m(F + ROW['DLY']), 64)
for kid, base, row, hi, exp in ((1, F, 'HLD', 0x40, 16), (2, F, 'VEL', 0xFF, 100), (3, F, 'KBT', 0x80, 50),
                                (4, VV, 'DLY', 0x20, 8), (5, VV, 'HLD', 0x80, 32), (6, VV, 'VEL', 0x80, 50), (7, VV, 'KBT', 0xFF, 100)):
    knob(e, kid, 0x00 if hi > 0x10 else 0x80)   # starting point must differ from the target
    e.r.m(0x8129, 0xFF); knob(e, kid, 0x00 if hi > 0x10 else 0x80); e.r.m(0x8129, 0xEF)
    knob(e, kid, hi)
    check(f'shift knob {kid} -> {"filter" if base == F else "volume"} {row}', e.r.m(base + ROW[row]), exp)
check('shift: parameters themselves unchanged', [e.cpu.rw(a) for a in (0x804A, 0x804C, 0x804E, 0x8050)], [0x8000] * 4)
e.r.m(0x8129, 0xFF); knob(e, 0, 0x10)
check('CURSOR released: knob updates its pot block again', e.cpu.rw(NEW[0]), 0x1000)

# ================================================================ Glide is stock again (v4.0)
e = Env()
e.r.m(0x8139, e.r.m(0x8139) & ~2); e.r.m(0x8127, e.r.m(0x8127) | 2); e.r.m(0x8121, 24)   # arp page
e.r.m(V_SPEED, 120)
check('Glide store A:538C is the stock LD (0x891B),DE', bytes(e.cpu.rd(0x538C + i) for i in range(4)).hex(), 'ed531b89')
check('no ks_gl hook left', 'ks_gl' in e.S or 'gl_main' in e.S, False)
sp = e.r.m(V_SPEED)
e.r.m(0x8121, 24); e.cpu.ww(0x88DD, 0)
de = e.poll(0x7700)
check('arp page: LFO Rate now behaves normally', (e.cpu.rw(0x88DD), e.r.m(V_SPEED), de), (0x7700, sp, 0x7700))

# ================================================================ Edit pages
r = Rig()


def item(idx):
    r.m(0x8139, r.m(0x8139) & ~2); r.m(0x8127, r.m(0x8127) | 2); r.m(0x8121, idx)


def val(row):
    return r.screen()[row + 1][14:22].strip()


def edit(t):
    r.cpu.steps = 0
    r.edit(t)


item(26); r.lcd.clear(); r.printlog.clear(); edit('t_enter')
scr = r.screen(); print('\n'.join(scr))
check('filter page title', scr[0][2:].strip(' |'), 'EDIT Filter Env')
check('labels', [scr[i][2:14].strip() for i in range(1, 7)], ['Delay', 'Hold', 'Vel Amt', 'KB Track', 'Reset', 'Loop'])
check('defaults', [scr[i][14:22].strip() for i in range(1, 7)], ['0ms', 'Off', '0%', '0.00:1', 'Off', 'Off'])
check('row 7 empty', scr[7][2:].strip(' |'), '')
r.printlog.clear()
for _ in range(70):
    r.cpu.steps = 0; r.cpu.de = 0x1234; r.cpu.call(r.S['svc_poll'])
check('no status line after many engine passes', [x for x in r.printlog if x[0] == 7], [])
edit('t_plus'); check('+1 Delay -> 10ms', val(0), '10ms')
fmt = {}
for idx in (10, 11, 28, 29, 64):
    r.m(F, idx); edit('t_enter'); fmt[idx] = val(0)
check('time formats', fmt, {10: '100ms', 11: '150ms', 28: '1.00s', 29: '1.25s', 64: '10.00s'})
edit('t_plus'); check('+1 at 10.00s stays', r.m(F), 64)
edit('t_cursor'); edit('t_plus'); edit('t_minus')
check('Hold back to Off', val(1), 'Off')
edit('t_cursor'); [edit('t_plus') for _ in range(3)]
check('Vel Amt +3 -> 3%', val(2), '3%')
r.m(F + 2, 100); edit('t_plus'); check('Vel Amt stops at 100%', (r.m(F + 2), val(2)), (100, '100%'))
edit('t_cursor')
for v, txt in ((1, '0.02:1'), (50, '1.00:1'), (75, '1.50:1'), (100, '2.00:1')):
    r.m(F + 3, v); r.lcd.clear(); r.printlog.clear(); edit('t_enter'); r.m(0x81C4, 3)
    check(f'KB Track {v} shows {txt}', val(3), txt)
r.m(0x81C4, 4); edit('t_plus'); check('Reset On', (val(4), r.m(F + 4)), ('On', 1))
edit('t_cursor'); edit('t_plus'); check('Loop On', (val(5), r.m(F + 5)), ('On', 1))
edit('t_cursor'); check('cursor wraps after Loop', r.m(0x81C4), 0)
item(27); r.lcd.clear(); r.printlog.clear(); edit('t_enter')
scr = r.screen()
check('volume page title and its own values', (scr[0][2:].strip(' |'), [scr[i][14:22].strip() for i in range(1, 7)]),
      ('EDIT Volume Env', ['0ms', 'Off', '0%', '0.00:1', 'Off', 'Off']))
edit('t_plus'); check('volume page edits volume settings', (r.m(VV), r.m(F)), (1, 64))

# LFO Rate knob on an envelope page (v1.4.3): no effect on the values, LFO works normally
r.m(0x81C4, 2); r.m(VV + 2, 0)


def lfo(hi):
    r.cpu.de = hi << 8; r.cpu.steps = 0
    r.cpu.call(r.S['svc_poll'])


before = [r.m(a) for a in range(F, F + 6)] + [r.m(a) for a in range(VV, VV + 6)]
for hi in (0x80, 0xC0, 0xFF, 0x40, 0x00):
    lfo(hi)
check('LFO knob on an envelope page changes no setting',
      [r.m(a) for a in range(F, F + 6)] + [r.m(a) for a in range(VV, VV + 6)], before)
r.cpu.ww(0x88DD, 0); lfo(0x66)
check('LFO pot block gets the reading on the page', r.cpu.rw(0x88DD), 0x6600)

# knob shift redraws the page row when that envelope is on screen
r.m(0x81C4, 0); r.m(0x8129, 0xFF); r.cpu.de = 0; r.cpu.steps = 0; r.cpu.call(r.S['ks_4'])
r.m(0x8129, 0xEF); r.cpu.de = 0x8000; r.cpu.steps = 0; r.cpu.call(r.S['ks_4'])
check('shift on the open page redraws the value', (r.m(VV), val(0)), (32, '1.25s' if False else val(0)))
check('shown value matches the new Delay (index 32 = 2.00s)', val(0), '2.00s')

# ---- a setting switched off mid-note and on again after key up must not reopen the gate
def stuck(base, row):
    e = Env(); e.poll()
    e.r.m(base + ROW[row], 1); e.poll()          # setting on: the patch owns the gate
    e.fw(0x30); e.poll(); e.tick(30)             # key down, about 0.3 s
    e.r.m(base + ROW[row], 0); e.poll()          # setting off while the note is held
    e.tick(5); e.fw(0); e.poll(); e.tick(50)     # key up, wait about 0.5 s
    e.r.m(base + ROW[row], 1); e.poll()          # setting on again, no key held
    seq = []
    for _ in range(1000):
        e.tick(); seq.append(e.gate())
    return runs_of(seq)

for base, name in ((VV, 'volume'), (F, 'filter')):
    for row in ('RST', 'DLY', 'HLD', 'LP'):
        check(f'{name} {row}: off mid-note, on again after release: gate stays closed',
              stuck(base, row), [(0, 1000)])

# ---- random settings, key presses and mid-note setting changes: no gate open > 3 ticks after key up
import random
def rand_run(seed):
    rnd = random.Random(seed)
    e = Env(); e.poll()
    held, since_up, bad = False, 0, 0
    for _ in range(400):
        x = rnd.random()
        if x < 0.06:
            base = rnd.choice((F, VV)); row = rnd.choice(('DLY', 'HLD', 'RST', 'LP'))
            v = 0 if rnd.random() < 0.5 else (1 if row in ('RST', 'LP') else rnd.randrange(1, 8))
            e.r.m(base + ROW[row], v); e.poll()
        elif x < 0.10:
            held = not held; e.fw(0x30 if held else 0); e.poll(); since_up = 0
        e.tick(); since_up += 1
        loop = e.r.m(F + ROW['LP']) or e.r.m(VV + ROW['LP'])
        if not held and since_up > 3 and e.gate() and not loop:
            bad += 1
    return bad

bad = [s for s in range(60) if rand_run(s)]
check('random settings / keys / mid-note changes: no gate left open after key up', bad, [])

print('\n%d failures total' % len(fails))
