"""Behaviour tests for the arpeggiator patch, run on the real firmware in emulation."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa

V = dict(ON=0x9900, MODE=0x9901, OCT=0x9902, RATE=0x9903, SPEED=0x9904, SYNC=0x9905,
         LASTRATE=0x9906, RUN=0x9908, OWN=0x990F, CLKRUN=0x9912)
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


def run_steps(r, nsteps, tick_fn=None):
    """Return the (note, gate) sequence seen at each step start, plus gate-off count."""
    tick_fn = tick_fn or r.prt1_irq
    notes, offs = [], 0
    main_loop(r)                       # key press -> immediate first step
    if r.gate() is True:
        notes.append(r.pitch())
    guard = 0
    while len(notes) < nsteps and guard < 5000:
        guard += 1
        g0 = r.gate()
        tick_fn()
        main_loop(r)
        g1 = r.gate()
        if g0 is True and g1 is False:
            offs += 1
        if g0 is False and g1 is True:
            notes.append(r.pitch())
    return notes, offs


def arp(r, mode=0, octs=1, on=1):
    r.m(V['MODE'], mode); r.m(V['OCT'], octs - 1); r.m(V['ON'], on)


# ---- Up, 1 octave, Free (own PRT1, prescale from the BPM table)
r = Rig(); arp(r, 0, 1); r.keys([60, 64, 67])
notes, offs = run_steps(r, 7)
check('Up 1 oct', notes, [60, 64, 67, 60, 64, 67, 60])
check('gate drops between steps', offs >= 6, True)
check('PRT1 owned in Free mode', r.m(V['OWN']), 1)
tcr = [v for p, *rest in [(x[0], *x[1:]) for x in r.cpu.io_out] if p == 'int' for v in [rest] if rest[0] == 0x10]
check('PRT1 down-count enabled (TCR bit1)', any(v[1] & 2 for v in tcr), True)

# ---- Up, 2 octaves
r = Rig(); arp(r, 0, 2); r.keys([60, 64, 67])
check('Up 2 oct', run_steps(r, 8)[0], [60, 64, 67, 72, 76, 79, 60, 64])

# ---- Down, 2 octaves
r = Rig(); arp(r, 1, 2); r.keys([60, 64, 67])
check('Down 2 oct', run_steps(r, 7)[0], [79, 76, 72, 67, 64, 60, 79])

# ---- Up & Down, 1 octave
r = Rig(); arp(r, 2, 1); r.keys([60, 64, 67])
check('Up&Down', run_steps(r, 9)[0], [60, 64, 67, 64, 60, 64, 67, 64, 60])

# ---- Random: only held notes/octaves, not constant
r = Rig(); arp(r, 3, 2); r.keys([60, 64, 67])
seq = run_steps(r, 40)[0]
check('Random stays in note set', set(seq) <= {60, 64, 67, 72, 76, 79}, True)
check('Random varies', len(set(seq)) >= 4, True)

# ---- Assign (as played): press 67, 60, 72, 64 (press order differs from pitch order)
r = Rig(); arp(r, 4, 1)
held = []
for n in (67, 60, 72, 64):
    held.append(n); r.keys(held); main_loop(r)
seq = run_steps(r, 9)[0]
order = [67, 60, 72, 64]
ok = all(order[(order.index(seq[i]) + 1) % 4] == seq[i + 1] for i in range(len(seq) - 1))
check('Assign follows press order 67->60->72->64', ok, True)
r.keys([67, 72, 64]); main_loop(r)          # release 60
seq = run_steps(r, 6)[0]
order = [67, 72, 64]
ok = all(order[(order.index(seq[i]) + 1) % 3] == seq[i + 1] for i in range(len(seq) - 1))
check('Assign after releasing a note', (ok, 60 in seq), (True, False))

# ---- Octave top: 3 octaves from note 120 stays <= 127 (dropped an octave)
r = Rig(); arp(r, 0, 3); r.keys([118, 120])
seq = run_steps(r, 6)[0]
check('Top notes dropped an octave', seq, [118, 120, 118, 120, 118, 120])

# ---- Release all keys: gate off, arp stops, PRT1 released
r = Rig(); arp(r, 0, 1); r.keys([60, 64]); run_steps(r, 3)
r.keys([]); main_loop(r)
check('release: gate off', r.gate(), False)
check('release: not running', r.m(V['RUN']), 0)
check('release: PRT1 released', r.m(V['OWN']), 0)

# ---- Rate in sync mode: 1/8 = 12 MIDI clocks per step, gate off at 6
r = Rig(); arp(r, 0, 1); r.m(V['SYNC'], 1); r.m(V['RATE'], 3); r.keys([60, 64])
main_loop(r)
first = r.pitch()
ticks_to_next, gate_off_at = None, None
for t in range(1, 30):
    g0 = r.gate(); r.midi_rt(0xF8); main_loop(r); g1 = r.gate()
    if g0 is True and g1 is False and gate_off_at is None:
        gate_off_at = t
    if g0 is False and g1 is True:
        ticks_to_next = t
        break
check('sync 1/8: next step after 12 clocks', ticks_to_next, 12)
check('sync 1/8: gate off after 6 clocks', gate_off_at, 6)
check('sync: PRT1 not owned', r.m(V['OWN']), 0)
check('sync: steps alternate notes', (first, r.pitch()), (60, 64))

# ---- MIDI start (FA) restarts the pattern; stop (FC) = firmware all-notes-off
for _ in range(14):
    r.midi_rt(0xF8); main_loop(r)
r.midi_rt(0xFA)
r.midi_rt(0xF8); main_loop(r)
check('MIDI start restarts pattern at first note', r.pitch(), 60)
r.midi_rt(0xFC); main_loop(r)
check('MIDI stop: firmware clears held notes, arp stops', (r.m(V['RUN']), r.gate()), (0, False))

# ---- 1/64: steps alternate 2 and 1 clocks
r = Rig(); arp(r, 0, 1); r.m(V['SYNC'], 1); r.m(V['RATE'], 6); r.keys([60, 64])
main_loop(r)
gaps, last = [], 0
for t in range(1, 13):
    p0 = r.pitch(); r.midi_rt(0xF8); main_loop(r)
    if r.pitch() != p0:
        gaps.append(t - last); last = t
check('1/64 alternates 2,1 clocks', gaps[:4], [2, 1, 2, 1])

# ---- Free ignores MIDI clock; Sync ignores the internal timer
r = Rig(); arp(r, 0, 1); r.keys([60, 64]); main_loop(r)
p = r.pitch()
for _ in range(30):
    r.midi_rt(0xF8); main_loop(r)
check('Free mode ignores MIDI clock', r.pitch(), p)

# ---- Turning the arp off hands control back to the keyboard modes
r = Rig(); arp(r, 0, 1); r.keys([60, 64, 67]); run_steps(r, 2)
r.m(V['ON'], 0); r.m(0x8128, r.m(0x8128) | 0x80); main_loop(r)
check('arp off: low-note priority again', (r.pitch(), r.gate()), (60, True))
check('arp off: PRT1 released', r.m(V['OWN']), 0)

# ---- Latch
LATCH = 0x9907


def pattern(r, n):
    return set(run_steps(r, n)[0])


r = Rig(); arp(r, 0, 1); r.m(LATCH, 1)
r.keys([60, 64, 67]); main_loop(r)
check('latch: chord plays', pattern(r, 6), {60, 64, 67})
r.keys([64, 67]); main_loop(r)          # lift one finger early
r.keys([]); main_loop(r)                # then the rest
check('latch: keeps playing with no keys held', (r.m(V['RUN']), pattern(r, 6)), (1, {60, 64, 67}))
r.keys([72]); main_loop(r)              # new note after release: new pattern
check('latch: new note replaces the pattern', pattern(r, 4), {72})
r.keys([72, 76]); main_loop(r)          # added while held
check('latch: notes added while held join', pattern(r, 4), {72, 76})
r.keys([]); main_loop(r)
r.m(0x81C4, 5); r.m(0x8139, r.m(0x8139) & ~2); r.m(0x8127, r.m(0x8127) | 2); r.m(0x8121, 24)
r.edit('t_minus'); main_loop(r)         # Latch Off with no keys held
check('latch off with no keys: arp stops, gate off', (r.m(V['RUN']), r.gate()), (0, False))

r = Rig(); arp(r, 4, 1); r.m(LATCH, 1)  # Assign + latch keeps press order
held = []
for n in (67, 60, 72):
    held.append(n); r.keys(held); main_loop(r)
r.keys([]); main_loop(r)
seq = run_steps(r, 7)[0]
order = [67, 60, 72]
check('latch + Assign keeps press order',
      all(order[(order.index(seq[i]) + 1) % 3] == seq[i + 1] for i in range(len(seq) - 1)), True)

r = Rig(); arp(r, 0, 1); r.m(LATCH, 1); r.keys([60, 64]); main_loop(r); r.keys([]); main_loop(r)
r.m(V['ON'], 0); r.m(0x8128, r.m(0x8128) | 0x80); main_loop(r)
check('arp off while latched: stops', (r.m(V['RUN']), r.gate()), (0, False))

r = Rig(); arp(r, 0, 1); r.keys([60, 64]); main_loop(r); r.keys([]); main_loop(r)
check('latch off (default): release stops the arp', (r.m(V['RUN']), r.gate()), (0, False))

print('\n%d failures' % len(fails))
if __name__ == '__main__':
    sys.exit(1 if fails else 0)
