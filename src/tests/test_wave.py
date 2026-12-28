"""Wave lock (Oscillator Tune page: Osc 1-3 Wave = Knob / Saw / Square), on the real
firmware in emulation."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa

W_LOCK, W_LOCKN = 0x98FC, 0x98FB
SAW, SQR = 0x5880, 0xB280
fails = []


def check(name, got, exp):
    ok = got == exp
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'\n     got {got}\n     exp {exp}'))
    if not ok:
        fails.append(name)


def dac(r, param, value):
    """Send parameter `param` (8012..) through the firmware's voltage routine A:55E5
    with `value`; return what reaches the converter."""
    n = (param - 0x8012) // 2
    r.cpu.stops[0x55E8] = 'dac'
    r.cpu.b, r.cpu.hl = n & 7, value
    r.cpu.d, r.cpu.e = 2 << (n >> 3), 0x20 | (n & 7)
    r.cpu.push(0xFFF0); r.cpu.pc = 0x55E5
    res = r.cpu.run()
    del r.cpu.stops[0x55E8]; r.cpu.pop()
    return r.cpu.hl if res == 'dac' else None


def item(r, idx):
    r.m(0x8139, r.m(0x8139) & ~2); r.m(0x8127, r.m(0x8127) | 2); r.m(0x8121, idx)


def page(r):
    item(r, 28); r.lcd.clear(); r.printlog.clear(); r.edit('t_enter')


def rows(r):
    return [row[2:-1] for row in r.screen()]


WAVES = (0x802E, 0x8030, 0x8032)

# ---- the page
r = Rig()
page(r)
scr = rows(r); print('\n'.join(scr))
check('title', scr[0].strip(), 'EDIT Oscillator Tune')
check('rows 1-7: Oscillator .. Osc 2 Wave', [scr[i][:13].strip() for i in range(1, 8)],
      ['Oscillator', 'Point', 'Coarse', 'Fine', 'Beat Freq', 'Osc 1 Wave', 'Osc 2 Wave'])
check('tuning values unchanged', [scr[i][13:].strip() for i in range(1, 6)], ['Osc 2', 'Unison', '128', '0', '0.0Hz'])
check('waves default Knob', [scr[i][13:].strip() for i in (6, 7)], ['Knob', 'Knob'])
seen = []
for _ in range(7):
    r.edit('t_cursor'); seen.append(r.m(0x81C4))
check('cursor walks all 8 fields', seen, [1, 2, 3, 4, 5, 6, 7])
scr = rows(r)
check('cursor on Osc 3 Wave: page scrolled one row', [scr[i][:13].strip() for i in (1, 7)], ['Point', 'Osc 3 Wave'])
check('... rows cleared when scrolling (no leftovers)', scr[1][13:].strip(), 'Unison')
r.edit('t_cursor')
check('cursor wraps to Oscillator, page back at the top', (r.m(0x81C4), rows(r)[1][:13].strip()), (0, 'Oscillator'))

# set Osc 1 Wave: Saw, Square, clamps
r.m(0x81C4, 5)
r.edit('t_plus')
check('Osc 1 Wave + -> Saw', (r.m(W_LOCK), rows(r)[6][13:].strip()), (1, 'Saw'))
r.edit('t_plus')
check('Osc 1 Wave + -> Square', (r.m(W_LOCK), rows(r)[6][13:].strip()), (2, 'Square'))
r.edit('t_plus')
check('... stops at Square', r.m(W_LOCK), 2)
check('check byte kept', r.m(W_LOCKN), r.m(W_LOCK) ^ 0xFF)
inv = [(row, x, t) for (row, x, t, i) in r.printlog if i and row == 6]
check('the edited value is highlighted', inv[-1][1:], (0x50, 'Square '))
r.m(0x81C4, 6); r.edit('t_plus')
r.m(0x81C4, 7); r.edit('t_plus'); r.edit('t_plus')
check('Osc 2 Saw, Osc 3 Square: packed 2 bits each', r.m(W_LOCK), 0b100110)
r.m(0x81C4, 6); r.edit('t_minus'); r.edit('t_minus')
check('Osc 2 back to Knob (stops there)', r.m(W_LOCK), 0b100010)

# ---- the voltages
r.m(W_LOCK, 0b100110)                   # Osc 1 Square, Osc 2 Saw, Osc 3 Square
check('Osc 1 WAVE locked to Square (178)', dac(r, 0x802E, 0x1234), SQR)
check('Osc 2 WAVE locked to Saw (088)', dac(r, 0x8030, 0xFFFF), SAW)
check('Osc 3 WAVE locked to Square', dac(r, 0x8032, 0x0000), SQR)
item(r, 24)
check('locks apply off the page too', dac(r, 0x8030, 0x9999), SAW)
check('saw / square = display 088 / 178 (high byte)', (SAW >> 8, SQR >> 8), (88, 178))
r.m(W_LOCK, 0b000001)                   # Osc 1 Saw only
check('unlocked oscillators keep their knob', (dac(r, 0x8030, 0x4321), dac(r, 0x8032, 0x1357)), (0x4321, 0x1357))
others = {p: dac(r, p, 0x2468) for p in range(0x8012, 0x805A, 2) if p not in WAVES and p not in (0x802A, 0x802C)}
check('every other channel untouched', set(others.values()), {0x2468})
# a pot-mapped MOD1/MOD2 input rewrites the parameter word: the converter still gets Saw
for v in (0x0000, 0x3000, 0x9000, 0xFFFF):
    r.cpu.ww(0x802E, v)
check('modulated WAVE word (MOD1/MOD2 pot mapping) still goes out as Saw',
      [dac(r, 0x802E, r.cpu.rw(0x802E)) for _ in range(1)], [SAW])
r.m(W_LOCK, 0)
check('all Knob: values pass', dac(r, 0x802E, 0x7777), 0x7777)

# ---- the firmware's own voltage loop (526C): wave channels locked, the rest as before
r = Rig()
for a in range(0x8012, 0x8060, 2):
    r.cpu.ww(a, a)
r.m(W_LOCK, 0b011001)                   # Osc 1 Saw, Osc 2 Square, Osc 3 Saw
seen = {}


def tr(cpu, pc, op):
    if pc == 0x55E8:
        seen[(cpu.d, cpu.b)] = cpu.hl


r.cpu.trace = tr
r.cpu.call(0x526C, max_steps=300000)
r.cpu.trace = None
check('real loop: Osc 1 / 2 / 3 WAVE = Saw / Square / Saw',
      (seen.get((0x04, 6)), seen.get((0x04, 7)), seen.get((0x08, 0))), (SAW, SQR, SAW))
rest = {k: v for k, v in seen.items() if k not in ((0x04, 6), (0x04, 7), (0x08, 0), (0x20, 5))}
check('real loop: every other channel keeps its own value',
      all(v == 0x8012 + 2 * ((k[0].bit_length() - 2) * 8 + k[1]) for k, v in rest.items()), True)

# ---- kept across a restart (like the tuning); garbage reads as Knob
r = Rig()
r.m(W_LOCK, 0b10); r.m(W_LOCKN, 0b10 ^ 0xFF)
r.cpu.stops[0x525A] = 'init'; r.cpu.push(0xFFF0); r.cpu.pc = r.S['a_init']; r.cpu.run(); r.cpu.pop()
check('restart with a valid setting keeps it', r.m(W_LOCK), 0b10)
r.m(W_LOCK, 0x3F); r.m(W_LOCKN, 0x55)
r.cpu.push(0xFFF0); r.cpu.pc = r.S['a_init']; r.cpu.run(); r.cpu.pop()
check('restart with a bad check byte: all Knob', (r.m(W_LOCK), r.m(W_LOCKN)), (0, 0xFF))

print('\n%d failures' % len(fails))
