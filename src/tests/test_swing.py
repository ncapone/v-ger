"""Swing (0-100 %) for the arpeggiator and the step sequencer, on the real firmware in emulation."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa

V_ON, V_MODE, V_RATE, V_SYNC, V_LATCH, V_RUN, V_STEP = 0x9900, 0x9901, 0x9903, 0x9905, 0x9907, 0x9908, 0x9909
V_FLAGS, V_OWN, V_FINE, V_SW, V_CLKRUN = 0x990C, 0x990F, 0x9911, 0x9913, 0x9912
S_MODE, S_RATE, S_SYNC, S_SW = 0x99F9, 0x91C0, 0x91C2, 0x91FF
fails = []


def check(name, got, exp):
    ok = got == exp
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'\n     got {got}\n     exp {exp}'))
    if not ok:
        fails.append(name)


def main_loop(r):
    n = 0
    while r.note_routine() and n < 4:
        n += 1


def page(r, item):
    r.m(0x8139, r.m(0x8139) & ~0x02)
    r.m(0x8127, r.m(0x8127) | 0x02)
    r.m(0x8121, item)
    r.lcd.clear(); r.printlog.clear()
    r.edit('t_enter')


def to_field(r, f):
    r.m(0x81C4, f)
    r.lcd.clear(); r.printlog.clear()
    r.edit('t_minus'); r.edit('t_plus')     # redraw with the cursor there (value unchanged if not at a limit)


def rows(r):
    return [line[2:-1] for line in r.screen()]


def record(r, n_irq, f8_every=None):
    """Run n_irq PRT1 interrupts (one at a time), the note routine whenever a flag is up.
    With f8_every, also send an F8 every f8_every interrupts. Returns [(time, 'on', pitch) / (time, 'off')]."""
    ev = []
    g0 = r.gate()
    for t in range(n_irq):
        if f8_every and t % f8_every == 0:
            r.midi_rt(0xF8)
        r.prt1_raw()
        if r.m(V_FLAGS):
            main_loop(r)
        g1 = r.gate()
        if g1 is True and g0 is not True:
            ev.append((t, 'on', r.pitch()))
        elif g0 is True and g1 is not True:
            ev.append((t, 'off'))
        g0 = g1
    return ev


def ons(ev):
    return [(t, p) for t, k, *p in ev if k == 'on']


def alternates(d, a, b, tol, n=6):
    """d alternates a, b (either phase) within tol, for n gaps."""
    if len(d) < n:
        return False
    for x, y in ((a, b), (b, a)):
        if all(abs(v - (x if i % 2 == 0 else y)) <= tol for i, v in enumerate(d[:n])):
            return True
    return False


# ===================================================================
# Arpeggiator page: Swing is field 6 (row 7); Gate (field 7) scrolls the page
# ===================================================================
r = Rig()
page(r, 24)
scr = rows(r)
check('page shows fields 0-6 at first', [scr[i][:12].strip() for i in range(1, 8)],
      ['Arpeggiator', 'Mode', 'Octave', 'Rate', 'Tempo Sync', 'Latch', 'Swing'])
to_field(r, 6)
scr = rows(r)
print('\n'.join(r.screen()))
check('cursor on Swing: no scroll needed', [scr[i][:12].strip() for i in range(1, 8)],
      ['Arpeggiator', 'Mode', 'Octave', 'Rate', 'Tempo Sync', 'Latch', 'Swing'])
check('Swing default 50%', scr[7][13:].strip(), '50%')
check('title stays', scr[0].strip(), 'EDIT Arpeggiator')
check('Swing highlighted', sorted({row for (row, x, t, inv) in r.printlog if inv and row > 0}), [7])
for _ in range(60):
    r.edit('t_plus')
check('Swing clamps at 100%', (r.m(V_SW), rows(r)[7][13:].strip()), (100, '100%'))
for _ in range(120):
    r.edit('t_minus')
check('Swing clamps at 0%', (r.m(V_SW), rows(r)[7][13:].strip()), (0, '0%'))
for _ in range(7):
    r.edit('t_plus')
check('Swing 7%', rows(r)[7][13:].strip(), '7%')
r.edit('t_cursor'); r.edit('t_cursor')
check('cursor past Gate wraps to the top, page scrolls back', (r.m(0x81C4), rows(r)[1][:12].strip()), (0, 'Arpeggiator'))
r.m(V_SW, 50)

# ===================================================================
# Free clock: own PRT1 at 32 subticks per 24 ppqn tick
# ===================================================================
def arp_free(sw, keys=(60, 64, 67), irq=384 * 4 + 10):
    r = Rig()
    r.m(V_MODE, 0); r.m(V_SW, sw); r.m(V_ON, 1)
    r.keys(list(keys)); main_loop(r)
    first = (0 - 1, 'on', r.pitch()) if r.gate() is True else None
    ev = record(r, irq)
    return r, ([first] if first else []) + ev


r, ev = arp_free(50)
check('Free clock: PRT1 owned in subtick mode', (r.m(V_OWN), r.m(V_FINE)), (1, 1))
t = [x[0] for x in ons(ev)]
check('Swing 50%: steps every 192 subticks (1/16 at 24 ppqn x 32)', [b - a for a, b in zip(t, t[1:])][:6], [192] * 6)
offs = [x[0] for x in ev if x[1] == 'off']
check('gate-off at half a step', [o - s for s, o in zip(t, offs)][:4], [96] * 4)

r, ev = arp_free(66)
t = [x[0] for x in ons(ev)]
lon = round(384 * 66 / 100)
check(f'Swing 66%: on-beat {lon}, off-beat {384 - lon} subticks',
      [b - a for a, b in zip(t, t[1:])][:6], [lon, 384 - lon] * 3)
check('Swing 66%: notes in order', [p[0] for _, p in ons(ev)][:6], [60, 64, 67, 60, 64, 67])
offs = [x[0] for x in ev if x[1] == 'off']
check('Swing 66%: gate-off at half of each swung step', [o - s for s, o in zip(t, offs)][:4],
      [lon // 2, (384 - lon) // 2] * 2)

r, ev = arp_free(33)
t = [x[0] for x in ons(ev)]
lon = round(384 * 33 / 100)
check(f'Swing 33%: off-beats early ({lon} / {384 - lon})', [b - a for a, b in zip(t, t[1:])][:4], [lon, 384 - lon] * 2)

r, ev = arp_free(0)
o = ons(ev)
check('Swing 0%: only off-beats, one per pair, pattern keeps moving',
      ([b[0] - a[0] for a, b in zip(o, o[1:])][:3], [p[0] for _, p in o][:4]), ([384] * 3, [64, 60, 67, 64]))

r, ev = arp_free(100)
o = ons(ev)
check('Swing 100%: only on-beats, pattern keeps moving',
      ([b[0] - a[0] for a, b in zip(o, o[1:])][:3], [p[0] for _, p in o][:4]), ([384] * 3, [60, 67, 64, 60]))
check('Swing 100%: no MIDI or sound for the skipped steps (gate pulses = on-beats)',
      len([x for x in ev if x[1] == 'off']) in (len(o), len(o) - 1), True)

r, ev = arp_free(1)
t = [x[0] for x in ons(ev)]
check('Swing 1%: on-beat 4 subticks, off-beat 380', [b - a for a, b in zip(t, t[1:])][:4], [4, 380, 4, 380])

# every Speed: the subtick reload is the firmware's own table / 32
r = Rig()
r.m(V_ON, 1); r.keys([60]); main_loop(r)
bad = []
for bpm in range(20, 241):
    r.m(0x9904, bpm)
    r.cpu.io_out.clear()
    r.cpu.steps = 0
    r.cpu.hl = r.S['prt1_program']
    r.cpu.call(r.S['call_d6'])                  # prt1_program lives in bank D page 6
    regs = {x[1]: x[2] for x in r.cpu.io_out if len(x) == 3 and x[0] == 'int'}
    got = regs.get(0x16) | regs.get(0x17) << 8
    r.cpu.cbr = 7
    i = bpm - 20
    tab = r.cpu.rd(0xFD00 + 2 * i) | r.cpu.rd(0xFD01 + 2 * i) << 8
    presc = 4 if i < 9 else (2 if i < 0x26 else 1)
    r.cpu.cbr = 0
    exp = (tab * presc + 16) // 32
    if got != exp or abs(1.5e6 / got - bpm * 24 * 32 / 60) > bpm * 24 * 32 / 60 * 0.002:
        bad.append((bpm, got, exp))
check('Speed 20-240: subtick reload within 0.2% of the exact tempo', bad, [])

# changing Swing while running re-times from the next step
r, ev = arp_free(50, irq=400)
r.m(V_SW, 75)
main_loop(r)
r.cpu.steps = 0; r.cpu.call(r.S['clock_config'])            # RAM stub -> bank D page 6
ev = record(r, 384 * 3)
t = [x[0] for x in ons(ev)]
d = [b - a for a, b in zip(t, t[1:])]
check('Swing changed while running: new lengths take over', d[1:5] in ([288, 96, 288, 96], [96, 288, 96, 288]), True)

# ===================================================================
# MIDI clock sync with swing: 3.9 kHz timer places off-beats between F8s
# ===================================================================
def arp_sync(sw, f8_every=40, rate=4, warm=6):
    r = Rig()
    r.m(V_MODE, 0); r.m(V_SYNC, 1); r.m(V_RATE, rate); r.m(V_SW, sw); r.m(V_ON, 1)
    r.midi_rt(0xFA)
    r.keys([60, 64, 67]); main_loop(r)
    record(r, f8_every * warm, f8_every)          # let it measure the tempo
    return r, record(r, f8_every * 12 * 4, f8_every)


r, ev = arp_sync(50)
check('sync, Swing 50%: no timer needed', r.m(V_OWN), 0)
r, ev = arp_sync(60)
check('sync, Swing 60%: PRT1 runs the 3.9 kHz timer', (r.m(V_OWN), r.m(V_FINE)), (1, 2))
regs = {x[1]: x[2] for x in r.cpu.io_out if len(x) == 3 and x[0] == 'int'}
check('... reload 384 (3906 Hz)', regs.get(0x16) | regs.get(0x17) << 8, 384)
t = [x[0] for x in ons(ev)]
d = [b - a for a, b in zip(t, t[1:])]
# 1/16 = 6 F8, pair = 12 F8 = 480 timer ticks; on-beat = 60 % = 288
print('sync swing 60 step times:', d[:8])
check('sync, Swing 60%: on-beat 288, off-beat 192 timer ticks (within 1 tick = 0.26 ms)',
      alternates(d, 288, 192, 1), True)
check('sync: on-beats stay on F8s (multiples of 40)', all((x - t[0]) % 480 in (0, 479, 1) for x in t[::2]), True)

r, ev = arp_sync(57, f8_every=40, rate=5)       # 1/32: pair = 6 F8 = 240 ticks, on-beat = 136.8
t = [x[0] for x in ons(ev)]
d = [b - a for a, b in zip(t, t[1:])]
print('sync 1/32 swing 57:', d[:8])
check('sync 1/32, Swing 57%: off-beat between F8s (137 / 103, within 2 ticks = 0.5 ms)',
      alternates(d, 137, 103, 2), True)

# tempo change: follows the new F8 spacing
r, ev = arp_sync(60, f8_every=40)
ev = record(r, 30 * 12 * 6, 30)
t = [x[0] for x in ons(ev)]
d = [b - a for a, b in zip(t, t[1:])]
print('after tempo change:', d[:10])
check('sync: faster clock, swing follows (216 / 144, within 1 tick)', alternates(d[4:], 216, 144, 1, 4), True)

# clock stop: nothing pending
r.midi_rt(0xFC)
check('MIDI Stop clears the pending in-between event', r.m(0x99A5), 0)

# ===================================================================
# Step sequencer page: Swing on row 6, its own value
# ===================================================================
r = Rig()
for i in range(16):
    r.m(0x80D0 + i, 0)
page(r, 25)
scr = rows(r)
print('\n'.join(r.screen()))
check('sequencer page: Swing on row 5, 50%', (scr[5][:12].strip(), scr[5][13:].strip()), ('Swing', '50%'))
r.m(0x81C4, 4); r.edit('t_plus'); r.edit('t_plus')
check('sequencer Swing 52%, arp Swing untouched', (r.m(S_SW), r.m(V_SW), rows(r)[5][13:].strip()), (52, 50, '52%'))
r.m(0x81C4, 3); r.edit('t_cursor')
check('cursor Latch -> Swing', r.m(0x81C4), 4)
r.edit('t_cursor')
check('cursor Swing -> Gate', r.m(0x81C4), 5)

# record 4 steps, play with swing 75 (Free)
r.m(0x81C4, 0); r.edit('t_plus')                # Rec
for n in (60, 62, 64, 65):
    r.keys([n]); main_loop(r); r.keys([]); main_loop(r)
r.m(S_SW, 75)
r.edit('t_plus')                                # Play
r.keys([60]); main_loop(r)
ev = record(r, 384 * 3)
t = [x[0] for x in ons(ev)]
check('sequencer Swing 75%: 288 / 96 subticks', alternates([b - a for a, b in zip(t, t[1:])], 288, 96, 0, 4), True)
r.keys([]); main_loop(r)
r.m(S_SW, 0)
r.keys([60]); main_loop(r)
first = [r.pitch()] if r.gate() is True else []
ev = record(r, 384 * 4)
check('sequencer Swing 0%: off-beat steps only (62, 65, 62 ...)', (first + [p[0] for _, p in ons(ev)])[:3], [62, 65, 62])
r.keys([]); main_loop(r)

print(f'\n{len(fails)} failures')
sys.exit(1 if fails else 0)
