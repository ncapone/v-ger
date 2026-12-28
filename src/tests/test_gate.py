"""Gate length (Off, 1-100 %) for the arpeggiator and the step sequencer, on the real firmware in emulation."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_swing.py')).read()
exec(_src.split('# ===================================================================\n# Arpeggiator page')[0])  # shared helpers

V_GATE, S_GATE = 0x99CC, 0x99CD
print('\n==== gate tests ====')


def on_to_off(ev):
    """Time from each note-on to the gate-off that follows it."""
    out, start = [], None
    for x in ev:
        if x[1] == 'on':
            start = x[0]
        elif x[1] == 'off' and start is not None:
            out.append(x[0] - start)
            start = None
    return out


def midi_log(r):
    log = []
    r.cpu.traps[0x868E] = lambda c: log.append(['S', c.a])
    r.cpu.traps[0x86D8] = lambda c: log.append(['D', c.a])
    r.m(0x8382, 0xFF)
    r.m(0x8148, 0)
    for i in range(16):
        r.m(0x80D0 + i, 0)
    return log


def msgs(log):
    out, cur = [], None
    for k, v in log:
        if k == 'S':
            cur = [v]
            out.append(cur)
        elif cur is not None:
            cur.append(v)
    return [({0x90: 'on', 0x80: 'off'}.get(m[0] & 0xF0, hex(m[0])), m[1] if len(m) > 1 else None) for m in out]


# ===================================================================
# Arpeggiator page: Gate is field 7 (last; the page scrolls one row)
# ===================================================================
r = Rig()
page(r, 24)
r.m(0x81C4, 7); r.lcd.clear(); r.printlog.clear(); r.edit('t_minus'); r.edit('t_plus')
scr = rows(r)
print('\n'.join(r.screen()))
check('cursor on Gate: rows show fields 1-7', [scr[i][:12].strip() for i in range(1, 8)],
      ['Mode', 'Octave', 'Rate', 'Tempo Sync', 'Latch', 'Swing', 'Gate'])
check('Gate default 50%', scr[7][12:].strip(), '50%')
for _ in range(60):
    r.edit('t_minus')
check('Gate 0 shows Off', (r.m(V_GATE), rows(r)[7][12:].strip()), (0, 'Off'))
r.edit('t_plus')
check('Gate 1%', rows(r)[7][12:].strip(), '1%')
for _ in range(120):
    r.edit('t_plus')
check('Gate clamps at 100%', (r.m(V_GATE), rows(r)[7][12:].strip()), (100, '100%'))


# ===================================================================
# Free clock timing
# ===================================================================
def arp_free(gate, sw=50, irq=384 * 3 + 10, keys=(60, 64, 67)):
    r = Rig()
    log = midi_log(r)
    r.m(V_MODE, 0); r.m(V_SW, sw); r.m(V_GATE, gate); r.m(V_ON, 1)
    r.keys(list(keys)); main_loop(r)
    first = [(-1, 'on', r.pitch())] if r.gate() is True else []
    return r, log, first + record(r, irq)


for g in (25, 75, 99, 1):
    r, log, ev = arp_free(g)
    exp = max(1, 192 * g // 100)
    check(f'Gate {g}%: gate-off {exp} subticks into each 192-subtick step', on_to_off(ev)[:4], [exp] * 4)

r, log, ev = arp_free(30, sw=66)
lon = round(384 * 66 / 100)
check('Gate 30% with Swing 66%: 30% of each swung step',
      alternates(on_to_off(ev), lon * 30 // 100, (384 - lon) * 30 // 100, 0, 4), True)

# 100 %: legato -- the gate never drops, the pitch moves, MIDI overlaps
r, log, ev = arp_free(100)
check('Gate 100%: gate stays up (no gate-off)', [x for x in ev if x[1] == 'off'], [])
pitches = []
g = []
r2 = Rig(); midi_log(r2)
r2.m(V_MODE, 0); r2.m(V_GATE, 100); r2.m(V_ON, 1)
r2.keys([60, 64, 67]); main_loop(r2)
for _ in range(384 * 3):
    r2.prt1_raw()
    if r2.m(V_FLAGS):
        main_loop(r2)
    if not pitches or pitches[-1] != r2.pitch():
        pitches.append(r2.pitch())
    g.append(r2.gate())
check('Gate 100%: pitch still steps 60 64 67 60 ...', pitches[:5], [60, 64, 67, 60, 64])
check('Gate 100%: gate up the whole time', all(x is True for x in g), True)
m = msgs(log)
check('Gate 100%: MIDI legato (next note-on before the previous note-off)',
      m[:5], [('on', 60), ('on', 64), ('off', 60), ('on', 67), ('off', 64)])

# Off: no gate at all, pitch still follows, no MIDI notes
r = Rig()
log = midi_log(r)
r.m(V_MODE, 0); r.m(V_GATE, 0); r.m(V_ON, 1)
r.keys([60, 64, 67]); main_loop(r)
pitches, g = [r.pitch()], [r.gate()]
for _ in range(384 * 2):
    r.prt1_raw()
    if r.m(V_FLAGS):
        main_loop(r)
    if pitches[-1] != r.pitch():
        pitches.append(r.pitch())
    g.append(r.gate())
check('Gate Off: the gate never opens', any(x is True for x in g), False)
check('Gate Off: the pitch still steps', pitches[:4], [60, 64, 67, 60])
check('Gate Off: no MIDI note-ons', [x for x in msgs(log) if x[0] == 'on'], [])

# changing Gate while running
r, log, ev = arp_free(50, irq=200)
r.m(V_GATE, 20)
r.cpu.steps = 0; r.cpu.call(r.S['clock_config'])
ev = record(r, 384 * 2)
check('Gate changed while running: next steps use 20%', on_to_off(ev)[1:3], [38, 38])

# ===================================================================
# MIDI clock: a gate-off between F8s uses the measuring timer
# ===================================================================
def arp_sync(gate, sw=50, f8_every=40):
    r = Rig()
    midi_log(r)
    r.m(V_MODE, 0); r.m(V_SYNC, 1); r.m(V_RATE, 4); r.m(V_SW, sw); r.m(V_GATE, gate); r.m(V_ON, 1)
    r.midi_rt(0xFA)
    r.keys([60, 64, 67]); main_loop(r)
    record(r, f8_every * 6, f8_every)
    return r, record(r, f8_every * 12 * 3, f8_every)


r, ev = arp_sync(50)
check('sync, Gate 50%, Swing 50%: no timer', r.m(V_OWN), 0)
r, ev = arp_sync(30)
check('sync, Gate 30%: measuring timer runs', (r.m(V_OWN), r.m(V_FINE)), (1, 2))
d = on_to_off(ev)[:4]
print('sync gate 30% on->off:', d)
check('sync, Gate 30%: gate-off 0.3 x 240 = 72 timer ticks after each note (within 2)',
      all(abs(x - 72) <= 2 for x in d) and len(d) == 4, True)
r, ev = arp_sync(100)
check('sync, Gate 100%: no timer, no gate-offs', (r.m(V_OWN), [x for x in ev if x[1] == 'off']), (0, []))

# ===================================================================
# Step sequencer: Gate is field 5 (row 6); all fields fit, status on row 7
# ===================================================================
r = Rig()
for i in range(16):
    r.m(0x80D0 + i, 0)
page(r, 25)
r.m(0x81C4, 5); r.lcd.clear(); r.printlog.clear(); r.edit('t_minus'); r.edit('t_plus')
scr = rows(r)
print('\n'.join(r.screen()))
check('sequencer cursor on Gate: rows 1-6 show all 6 fields', [scr[i][:12].strip() for i in range(1, 7)],
      ['Mode', 'Rate', 'Tempo Sync', 'Latch', 'Swing', 'Gate'])
check('sequencer Gate 50%, status still on row 7', (scr[6][12:].strip(), scr[7].strip().startswith('Steps')), ('50%', True))
r.edit('t_cursor')
check('cursor Gate -> Direction (page scrolls)', (r.m(0x81C4), rows(r)[6][:12].strip()), (6, 'Direction'))
r.edit('t_cursor'); r.edit('t_cursor')
check('cursor Length -> Mode', (r.m(0x81C4), rows(r)[1][:12].strip()), (0, 'Mode'))

r.m(0x81C4, 0); r.edit('t_plus')                # Rec
for n in (60, 62, 64, 65):
    r.keys([n]); main_loop(r); r.keys([]); main_loop(r)
r.m(0x81C4, 0); r.edit('t_plus')                # Play
r.m(S_GATE, 25)
r.cpu.steps = 0; r.cpu.call(r.S['clock_config'])
r.keys([60]); main_loop(r)
ev = record(r, 384 * 2)
check('sequencer Gate 25%: gate-off 48 subticks into each step', on_to_off(ev)[:3], [48] * 3)
check('arp Gate untouched', r.m(V_GATE), 50)
r.keys([]); main_loop(r)

print(f'\n{len(fails)} failures')
sys.exit(1 if fails else 0)
