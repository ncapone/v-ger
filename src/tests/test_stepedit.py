"""New arpeggiator patterns, sequencer Direction / Length, step Edit and ratchets,
on the real firmware in emulation."""
import os
import random
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa

SEQ = 25
V_ON, V_MODE, V_OCT, V_SYNC, V_OWN, V_FINE = 0x9900, 0x9901, 0x9902, 0x9905, 0x990F, 0x9911
S_ACT, S_MODE, S_LEN, S_DIR, S_PLEN, S_ESTEP = 0x99F8, 0x99F9, 0x91C5, 0x99B6, 0x99BF, 0x99D6
S_GATE, S_RATE, S_SYNC = 0x99CD, 0x91C0, 0x91C2
STEPS = 0x9180
fails = []


def check(name, got, exp):
    ok = got == exp
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'\n     got {got}\n     exp {exp}'))
    if not ok:
        fails.append(name)


class Seq:
    def __init__(self):
        self.r = r = Rig()
        self.cpu = r.cpu
        self.S = r.S
        self.midi = []
        self.cpu.traps[0x868E] = lambda c: self.midi.append(('S', c.a))
        self.cpu.traps[0x86D8] = lambda c: self.midi.append(('D', c.a))
        self.cpu.traps[0x2CAC] = lambda c: self.midi.append(('EDIT-firmware',))
        self.cpu.traps[0x3250] = lambda c: self.midi.append(('MASTER-firmware',))
        r.m(0x8382, 0xFF)
        r.m(0x8148, 0x02)
        for i in range(16):
            r.m(0x80D0 + i, 0)
        self.held = []

    def page(self, item=SEQ):
        r = self.r
        r.m(0x8139, r.m(0x8139) & ~0x02)
        r.m(0x8127, r.m(0x8127) | 0x02)
        r.m(0x8121, item)
        r.lcd.clear(); r.printlog.clear()
        r.edit('t_enter')

    def field(self, n):
        self.r.m(0x81C4, n)

    def plus(self, k=1):
        for _ in range(k):
            self.r.edit('t_plus')

    def minus(self, k=1):
        for _ in range(k):
            self.r.edit('t_minus')

    def mode(self, m):
        self.field(0)
        while self.r.m(S_MODE) < m:
            self.plus()
        while self.r.m(S_MODE) > m:
            self.minus()

    def edit_btn(self):
        self.cpu.call(self.S['b_edit'])

    def master_btn(self):
        self.cpu.call(self.S['b_master'])

    def screen(self):
        return [row[2:-1] for row in self.r.screen()]

    def keys(self, notes):
        self.held = list(notes)
        self.r.keys(notes)
        self.loop()

    def press(self, n):
        self.keys(self.held + [n])

    def release(self, n):
        self.keys([x for x in self.held if x != n])

    def tap(self, n):
        self.press(n); self.release(n)

    def loop(self):
        k = 0
        while self.r.note_routine() and k < 4:
            k += 1

    def run(self, nticks, raw=False):
        """Events with their tick: (t, 'on', pitch) at gate rise, (t, 'off') at gate fall."""
        ev = []
        g0 = self.r.gate()
        for t in range(nticks):
            (self.r.prt1_raw if raw else self.r.prt1_irq)()
            self.loop()
            g1 = self.r.gate()
            if g0 is not True and g1 is True:
                ev.append((t, 'on', self.r.pitch()))
            elif g0 is True and g1 is not True:
                ev.append((t, 'off'))
            g0 = g1
        return ev

    def flags(self, i):
        return self.r.m(STEPS + 4 * i + 3)

    def steps(self):
        out = []
        for i in range(self.r.m(S_LEN)):
            b = [self.r.m(STEPS + 4 * i + k) for k in range(4)]
            c = b[3] & 3
            out.append(('rest',) if c == 0 else
                       (tuple(b[:c]), ('tie' if b[3] & 0x80 else '') + (f'x{((b[3] >> 2) & 3) + 1}' if b[3] & 0x0C else '')))
        return out

    def ons(self):
        msgs, cur = [], None
        for x in self.midi:
            if x[0] == 'S':
                cur = [x[1]]; msgs.append(cur)
            elif x[0] == 'D' and cur is not None:
                cur.append(x[1])
        return [m[1] for m in msgs if m[0] & 0xF0 == 0x90]


def record(s, notes):
    s.page(); s.mode(1)
    for n in notes:
        s.tap(n) if n is not None else s.master_btn()


def pitches(ev):
    return [e[2] for e in ev if e[1] == 'on']


# ===================================================================
# Arpeggiator patterns
# ===================================================================
def arp_run(mode, notes, octs=1, n=8):
    r = Rig()
    r.m(V_MODE, mode); r.m(V_OCT, octs - 1); r.m(V_ON, 1)
    r.keys(notes)
    seen = []
    k = 0
    while r.note_routine() and k < 4:
        k += 1
    if r.gate() is True:
        seen.append(r.pitch())
    g0 = r.gate()
    guard = 0
    while len(seen) < n and guard < 3000:
        guard += 1
        r.prt1_irq()
        k = 0
        while r.note_routine() and k < 4:
            k += 1
        g1 = r.gate()
        if g0 is not True and g1 is True:
            seen.append(r.pitch())
        g0 = g1
    return seen


check('Converge, 3 notes: lowest, highest, middle', arp_run(5, [60, 64, 67], n=6), [60, 67, 64, 60, 67, 64])
check('Converge, 2 notes x 2 octaves: 60 76 64 72', arp_run(5, [60, 64], 2, n=8), [60, 76, 64, 72, 60, 76, 64, 72])
check('Converge, 5 notes: outside in', arp_run(5, [60, 62, 64, 65, 67], n=5), [60, 67, 62, 65, 64])
check('Diverge, 3 notes: middle out', arp_run(6, [60, 64, 67], n=6), [64, 67, 60, 64, 67, 60])
check('Diverge, 5 notes: middle out', arp_run(6, [60, 62, 64, 65, 67], n=5), [64, 65, 62, 67, 60])
check('Repeat: every note twice', arp_run(7, [60, 64, 67], n=8), [60, 60, 64, 64, 67, 67, 60, 60])
check('Repeat, 2 octaves', arp_run(7, [60, 64], 2, n=8), [60, 60, 64, 64, 72, 72, 76, 76])
check('Bounce, 3 octaves: octaves up and back down', arp_run(8, [60, 64], 3, n=10),
      [60, 64, 72, 76, 84, 88, 72, 76, 60, 64])
check('Bounce, 2 octaves', arp_run(8, [60, 64, 67], 2, n=8), [60, 64, 67, 72, 76, 79, 60, 64])
check('Bounce, 1 octave = Up', arp_run(8, [60, 64, 67], 1, n=4), [60, 64, 67, 60])
check('Converge, one note', arp_run(5, [60], n=3), [60, 60, 60])
check('Diverge, top notes fold below 128', all(p < 128 for p in arp_run(6, [120, 124], 3, n=6)), True)

# ===================================================================
# Sequencer page: Direction and Length
# ===================================================================
s = Seq(); r = s.r
record(s, [60, 62, 64, 65])
s.mode(0)
s.field(7)
s.r.lcd.clear(); s.r.printlog.clear(); s.r.edit('t_enter'); s.field(7); s.plus(0)
s.minus()
scr = s.screen()
check('Length -1: 3 of 4 steps', (r.m(S_PLEN), scr[6][:12].strip(), scr[6][12:].strip()), (3, 'Length', '3'))
s.plus()
check('Length back to 4 = all (follows the recording)', (r.m(S_PLEN), s.screen()[6][12:].strip()), (0, '4'))
s.plus()
check('Length stops at the steps recorded', r.m(S_PLEN), 0)
s.minus(10)
check('Length stops at 1', r.m(S_PLEN), 1)
s.field(6); s.plus()
check('Direction Reverse (row 6 with the cursor there)', (r.m(S_DIR), s.screen()[6][:12].strip(), s.screen()[6][12:].strip()), (1, 'Direction', 'Reverse'))
s.plus(); check('Direction PingPong', s.screen()[6][12:].strip(), 'PingPong')
s.plus(); check('Direction Random', s.screen()[6][12:].strip(), 'Random')
s.plus(); check('Direction stops at Random', r.m(S_DIR), 3)
s.minus(5); check('Direction stops at Forward', (r.m(S_DIR), s.screen()[6][12:].strip()), (0, 'Forward'))
r.m(S_PLEN, 0)
s.mode(1); s.tap(48)
check('a new recording resets Length to all', (r.m(S_PLEN), r.m(S_LEN)), (0, 1))

s = Seq(); r = s.r
s.page(); s.field(6); r.edit('t_cursor')
check('Length with nothing recorded shows --', (s.screen()[6][:12].strip(), s.screen()[6][12:].strip()), ('Length', '--'))
s.minus(); s.plus()
check('... and cannot be changed', r.m(S_PLEN), 0)


def play(dir_, plen=0, notes=(60, 62, 64, 65), nsteps=10):
    s = Seq(); r = s.r
    record(s, list(notes))
    r.m(S_DIR, dir_); r.m(S_PLEN, plen)
    s.mode(2)
    s.keys([60])
    ev = [(0, 'on', r.pitch())] if r.gate() is True else []
    ev += s.run(6 * nsteps)
    return pitches(ev)[:nsteps], s


check('Forward', play(0)[0], [60, 62, 64, 65, 60, 62, 64, 65, 60, 62])
check('Reverse', play(1)[0], [65, 64, 62, 60, 65, 64, 62, 60, 65, 64])
check('Ping-pong (ends once)', play(2)[0], [60, 62, 64, 65, 64, 62, 60, 62, 64, 65])
p, _ = play(3, nsteps=24)
check('Random: only the recorded steps', set(p) <= {60, 62, 64, 65}, True)
check('Random: moves around (3+ different steps in 24)', len(set(p)) >= 3, True)
check('Forward, Length 2', play(0, 2)[0], [60, 62, 60, 62, 60, 62, 60, 62, 60, 62])
check('Reverse, Length 3', play(1, 3)[0], [64, 62, 60, 64, 62, 60, 64, 62, 60, 64])
check('Ping-pong, Length 2', play(2, 2)[0], [60, 62, 60, 62, 60, 62, 60, 62, 60, 62])
check('Ping-pong, one step', play(2, 0, (60,))[0], [60] * 10)

# a tie follows the direction: reversed, the gate holds into the step that comes next
s = Seq(); r = s.r
record(s, [60, 62, 64])
r.m(STEPS + 4 * 1 + 3, r.m(STEPS + 4 * 1 + 3) | 0x80)     # step 2 tied to step 1
s.mode(2); s.keys([60])
ev = s.run(6 * 6)
on_off = [e[1] for e in ev]
check('Forward with a tie: 60 holds into 62 (one gate for two steps)', pitches([(0, 'on', 60)] + ev)[:3], [60, 64, 60])

# ===================================================================
# Step Edit
# ===================================================================
s = Seq(); r = s.r
record(s, [60, 62, 64, 65])
s.mode(3)
scr = s.screen()
print('\n'.join(scr))
check('Edit: title', scr[0].strip(), 'EDIT Step Sequencer')
check('Edit: Mode row', (scr[1][:12].strip(), scr[1][12:].strip()), ('Mode', 'Edit'))
check('Edit: grid row 1', scr[2][:20], 'C4   D4   E4   F4   ')
check('Edit: grid row 2 empty', scr[3][:20], '  .    .    .    .  ')
check('Edit: Step 01 / 04', (scr[6][:12].strip(), scr[6][12:].strip()), ('Step', '01 / 04'))
check('Edit: Ratchet 1', (scr[7][:12].strip(), scr[7][12:].strip()), ('Ratchet', '1'))
inv = [(row, x, t) for (row, x, t, i) in r.printlog if i]
check('Edit: selected step and Mode in inverse', sorted(set((row, x) for (row, x, t) in inv if row in (1, 2, 6, 7))), [(1, 74), (2, 2)])
check('Edit: sequencer stopped, not recording', (r.m(S_ACT), r.m(0x91C6)), (0, 0))

s.tap(67)
check('key replaces the selected step and moves on', (s.steps()[0], r.m(S_ESTEP)), (((67,), ''), 1))
check('grid shows G4', s.screen()[2][:5], 'G4   ')
s.master_btn()
check('MASTER: rest, moves on', (s.steps()[1], r.m(S_ESTEP)), (('rest',), 2))
check('MASTER does not reach the firmware', [x for x in s.midi if x[0] == 'MASTER-firmware'], [])
check('grid shows the rest', s.screen()[2][:10], 'G4   ---  ')
s.field(1); s.minus()
check('Step -1', (r.m(S_ESTEP), s.screen()[6][12:].strip()), (1, '02 / 04'))
s.tap(61)
check('key on a rest makes it a note', s.steps()[1], ((61,), ''))
s.field(1); s.minus()
s.edit_btn()
check('EDIT: tie on', s.steps()[1], ((61,), 'tie'))
check('grid shows the tie', s.screen()[2][5:10], 'C#4~ ')
s.edit_btn()
check('EDIT again: tie off', s.steps()[1], ((61,), ''))
s.field(1); s.minus(5)
s.edit_btn()
check('EDIT on the first step: no tie', s.steps()[0], ((67,), ''))
check('EDIT does not reach the firmware', [x for x in s.midi if x[0] == 'EDIT-firmware'], [])

# ratchet
s.field(1); s.plus(2)                       # step 3
s.field(2); s.plus()
check('Ratchet +1 = 2', (s.steps()[2], s.screen()[7][12:].strip()), (((64,), 'x2'), '2'))
check('grid shows the ratchet', s.screen()[2][10:15], 'E4  2')
s.plus(5)
check('Ratchet stops at 4', s.steps()[2], ((64,), 'x4'))
s.minus(5)
check('Ratchet stops at 1', s.steps()[2], ((64,), ''))
s.plus()
s.tap(66)
check('a new note keeps the ratchet', s.steps()[2], ((66,), 'x2'))

# the empty slot after the sequence adds a step
s.field(1); s.plus(9)
check('Step stops at the empty slot (05)', (r.m(S_ESTEP), s.screen()[6][12:].strip()), (4, '05 / 04'))
s.field(2); s.plus()
check('no ratchet on the empty slot', (r.m(S_LEN), s.screen()[7][12:].strip()), (4, '-'))
s.tap(72)
check('key on the empty slot adds a step', (r.m(S_LEN), s.steps()[4], r.m(S_ESTEP)), (5, ((72,), ''), 5))
s.master_btn()
check('MASTER on the empty slot adds a rest', (r.m(S_LEN), s.steps()[5]), (6, ('rest',)))
check('grid row 2', s.screen()[3][:10], 'C5   ---  ')

# up to 16 steps, no more
for n in range(10):
    s.tap(50 + n)
check('16 steps, then the last is replaced', (r.m(S_LEN), r.m(S_ESTEP), s.steps()[15]), (16, 15, ((59,), '')))
s.tap(40)
check('... (still 16)', (r.m(S_LEN), s.steps()[15]), (16, ((40,), '')))

# cursor cycles Mode -> Step -> Ratchet
s.field(0); seen = []
for _ in range(3):
    r.edit('t_cursor'); seen.append(r.m(0x81C4))
check('Edit cursor: Step, Ratchet, Mode', seen, [1, 2, 0])

# Mode from Edit back to Play: the normal page returns
s.field(0); s.minus()
check('Mode Edit -> Play', (r.m(S_MODE), r.m(S_ACT), s.screen()[1][12:].strip(), s.screen()[2][:12].strip()),
      (2, 1, 'Play', 'Rate'))
s.plus()
check('Play -> Edit stops playback', (r.m(S_MODE), r.m(S_ACT)), (3, 0))

# paraphonic: keys held together make a chord step
s = Seq(); r = s.r
record(s, [60, 62])
s.mode(3)
r.m(0x8192, 0x04)                           # Para 3
s.press(67); s.press(64); s.press(60)
check('chord not written while keys are held', s.steps()[0], ((60,), ''))
s.keys([])
check('chord written on release, sorted', (s.steps()[0], r.m(S_ESTEP)), (((60, 64, 67), ''), 1))
check('grid shows a chord', s.screen()[2][:5], 'C4 + ')
r.m(0x8192, 0)

# first ever note sets the transposition reference
s = Seq(); r = s.r
s.page(); s.mode(3)
s.tap(55)
check('Edit on an empty sequence: first step, reference note', (r.m(S_LEN), s.steps()[0], r.m(0x91CD)), (1, ((55,), ''), 55))

# ===================================================================
# Ratchet playback
# ===================================================================
s = Seq(); r = s.r
record(s, [60, 62, 64])
r.m(STEPS + 4 * 1 + 3, r.m(STEPS + 4 * 1 + 3) | 0x04)    # step 2: 2 strikes
s.mode(2); s.midi.clear()
s.keys([60])
ev = [(-1, 'on', r.pitch())] + s.run(6 * 6)
print(ev)
check('ratchet 2: step 2 strikes twice', pitches(ev)[:5], [60, 62, 62, 64, 60])
t = [e[0] for e in ev if e[1] == 'on']
check('... evenly: strikes 3 ticks apart, steps still 6 ticks', (t[2] - t[1], t[3] - t[1], t[4] - t[3]), (3, 6, 6))
offs = [e[0] for e in ev if e[1] == 'off']
check('... each strike has its own gate-off (Gate 50 % of a strike)', [o - t[1] for o in offs if t[1] <= o < t[3]], [2, 5])
check('MIDI: a note-on per strike', s.ons()[:5], [60, 62, 62, 64, 60])

s = Seq(); r = s.r
record(s, [60, 62])
r.m(STEPS + 3, r.m(STEPS + 3) | 0x0C)                    # step 1: 4 strikes
s.mode(2)
s.keys([60])
ev = [(-1, 'on', r.pitch())] + s.run(32 * 6 * 3, raw=True)
t = [e[0] for e in ev if e[1] == 'on' and e[2] == 60]
check('ratchet 4: four strikes per step', pitches(ev)[:6], [60, 60, 60, 60, 62, 60])
check('... 48 subticks apart (a 1/16 step = 192)', [b - a for a, b in zip(t[1:3], t[2:4])], [48, 48])

# tie + ratchet: only the last strike holds into the next step
s = Seq(); r = s.r
record(s, [60, 62, 64])
r.m(STEPS + 3, r.m(STEPS + 3) | 0x04)                    # step 1: 2 strikes
r.m(STEPS + 4 + 3, r.m(STEPS + 4 + 3) | 0x80)            # step 2 tied to step 1
s.mode(2)
s.keys([60])
ev = [(-1, 'on', r.pitch())] + s.run(6 * 4)
print(ev)
seq = [e[1] if e[1] == 'off' else e[2] for e in ev]
check('tie after a ratchet: strike, off, strike, held into 62', seq[:5], [60, 'off', 60, 'off', 64])

# Gate Off: ratchets stay silent
s = Seq(); r = s.r
record(s, [60, 62])
r.m(STEPS + 3, r.m(STEPS + 3) | 0x04)
r.m(S_GATE, 0)
s.mode(2); s.midi.clear()
s.keys([60])
ev = s.run(6 * 4)
check('Gate Off: no gate, no MIDI notes with ratchets', (pitches(ev), s.ons()), ([], []))

# MIDI sync: a ratchet needs the timer that places events between F8s
s = Seq(); r = s.r
record(s, [60, 62])
r.m(S_SYNC, 1); r.m(S_RATE, 4)              # 1/16
s.mode(2)
s.keys([60])
check('synced, no ratchet: no timer (Swing 50 %, Gate 50 %)', r.m(V_OWN), 0)
s.keys([])
r.m(STEPS + 3, r.m(STEPS + 3) | 0x04)
s.keys([60])
check('synced with a ratchet: the 3.9 kHz timer runs', (r.m(V_OWN), r.m(V_FINE)), (1, 2))
r.midi_rt(0xFA)
evs = []
g0 = r.gate()
for tick in range(6 * 4):
    r.midi_rt(0xF8)
    for _ in range(40):                     # ~ 3.9 kHz between F8s at 120 BPM (about 81 per F8)
        r.prt1_raw(); s.loop()
        g1 = r.gate()
        if g0 is not True and g1 is True:
            evs.append((tick, r.pitch()))
        g0 = g1
    s.loop()
print(evs)
check('synced ratchet: second strike half way through the step (tick 3), next step at tick 6',
      evs[:3], [(3, 60), (6, 62), (12, 60)])

# Rec still records plain steps (no ratchet bits), and switching to Rec keeps Edit work
s = Seq(); r = s.r
record(s, [60, 62])
check('recorded steps have no ratchet', [s.flags(i) & 0x0C for i in range(2)], [0, 0])

# ===================================================================
# Random edits and playback: nothing out of range, no stuck gate
# ===================================================================
bad = []
for seed in range(12):
    rnd = random.Random(seed)
    s = Seq(); r = s.r
    record(s, [rnd.randrange(40, 80) for _ in range(rnd.randrange(1, 9))])
    s.mode(3)
    for _ in range(40):
        x = rnd.random()
        if x < 0.3:
            s.tap(rnd.randrange(36, 96))
        elif x < 0.4:
            s.master_btn()
        elif x < 0.5:
            s.edit_btn()
        elif x < 0.75:
            s.field(1); (s.plus if rnd.random() < 0.5 else s.minus)()
        else:
            s.field(2); (s.plus if rnd.random() < 0.6 else s.minus)()
    ln = r.m(S_LEN)
    if not (1 <= ln <= 16) or r.m(S_ESTEP) > min(ln, 15):
        bad.append((seed, 'len', ln, r.m(S_ESTEP)))
    r.m(S_DIR, rnd.randrange(4))
    r.m(S_PLEN, rnd.randrange(0, ln + 1))
    s.mode(2)
    s.keys([60])
    s.run(6 * 20)
    s.keys([])
    s.run(12)
    if r.gate() is True:
        bad.append((seed, 'gate stuck'))
    if r.m(0x98DC) != 0:
        bad.append((seed, 'ratchet count left', r.m(0x98DC)))
check('random edits + playback: lengths in range, gate closes, ratchets finish', bad, [])

# ===================================================================
# Octave -1 / -2: the range goes down
# ===================================================================
def arp_oct(mode, notes, octs, down, n):
    r = Rig()
    r.m(V_MODE, mode); r.m(V_OCT, octs - 1); r.m(0x99D7, down); r.m(V_ON, 1)
    r.keys(notes)
    seen = []
    k = 0
    while r.note_routine() and k < 4:
        k += 1
    if r.gate() is True:
        seen.append(r.pitch())
    g0 = r.gate(); guard = 0
    while len(seen) < n and guard < 3000:
        guard += 1
        r.prt1_irq()
        k = 0
        while r.note_routine() and k < 4:
            k += 1
        g1 = r.gate()
        if g0 is not True and g1 is True:
            seen.append(r.pitch())
        g0 = g1
    return seen


check('Octave -1, Up: one octave below, then the held notes', arp_oct(0, [60, 64], 2, 1, 6), [48, 52, 60, 64, 48, 52])
check('Octave -2, Up: two octaves below', arp_oct(0, [60, 64], 3, 1, 7), [36, 40, 48, 52, 60, 64, 36])
check('Octave -1, Down', arp_oct(1, [60, 64], 2, 1, 4), [64, 60, 52, 48])
check('Octave 2 unchanged: up', arp_oct(0, [60, 64], 2, 0, 4), [60, 64, 72, 76])
check('Octave -2, Converge (page 7 patterns too)', arp_oct(5, [60, 64], 3, 1, 6), [36, 64, 40, 60, 48, 52])
check('Octave -2, Bounce', arp_oct(8, [60], 3, 1, 5), [36, 48, 60, 48, 36])
check('Octave -2 near the bottom: no note below 0', min(arp_oct(0, [5, 10], 3, 1, 6)) >= 0, True)
check('Octave -1 on note 5: both octaves land on 5 (nothing lower)', arp_oct(0, [5], 2, 1, 2), [5, 5])

# ===================================================================
# EDIT held 2 s latches the sequencer while it plays
# ===================================================================
s = Seq(); r = s.r; cpu = r.cpu; S = r.S


def poll():
    cpu.de = 0x1234; cpu.steps = 0
    cpu.call(S['svc_poll'])


def hold(units):
    for _ in range(units):
        r.prt1_irq()
    poll()


record(s, [60, 62])
s.mode(2)
r.m(0x8129, 0xFF); poll()
check('sequencer playing: service timer / clock running for the hold timer', r.m(V_OWN) in (1, 2), True)
s.keys([60])
r.m(0x8129, 0xFD); poll()
t0 = r.m(0x99F2)
while (r.m(0x99F2) - t0) & 0xFF < 150:
    r.prt1_irq(); s.loop()
poll()
check('EDIT held 1.5 s: sequencer not latched', r.m(0x91C4), 0)
while (r.m(0x99F2) - t0) & 0xFF < 200:
    r.prt1_irq(); s.loop()
poll(); s.loop()                          # the main loop picks up the held keys again
check('EDIT held 2 s: sequencer Latch on, arp Latch untouched', (r.m(0x91C4), r.m(0x9907)), (1, 0))
r.m(0x8129, 0xFF); poll()
s.keys([])
ev = s.run(6 * 4)
check('latched: keeps playing after the key is let go', len(pitches(ev)) >= 3, True)
check('EDIT LED flashing (we drive port 0x85)', r.m(0x99F7), 1)
s.page(); scr = s.screen()
check('page shows Latch On', [row[12:].strip() for row in scr if row.startswith('Latch')], ['On'])
r.m(0x8129, 0xFD); poll()
t0 = r.m(0x99F2)
while (r.m(0x99F2) - t0) & 0xFF < 200:
    r.prt1_irq(); s.loop()
poll()
r.m(0x8129, 0xFF); poll()
check('second hold: Latch off, LED back to the firmware', (r.m(0x91C4), r.m(0x99F7)), (0, 0))
ev = s.run(6 * 3)
check('unlatched with no keys: stops', pitches(ev), [])

# Rec / Edit: EDIT is Tie there, no hold-latch
s = Seq(); r = s.r; cpu = r.cpu; S = r.S
record(s, [60])
r.m(0x8129, 0xFD); poll()
for _ in range(220):
    r.prt1_irq()
poll(); r.m(0x8129, 0xFF); poll()
check('Rec: holding EDIT does not latch', r.m(0x91C4), 0)

print('\n%d failures' % len(fails))
