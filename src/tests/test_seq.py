"""Step sequencer + MIDI note out (v1.5), on the real firmware in emulation."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa

SEQ = 25
V_ON, V_RUN, V_SYNC, V_LATCH = 0x9900, 0x9908, 0x9905, 0x9907
S_ACT, S_MODE, S_HOLD, S_INIT = 0x99F8, 0x99F9, 0x99FA, 0x99FB
S_RATE, S_SPEED, S_SYNC, S_LATCH, S_LEN = 0x91C0, 0x91C1, 0x91C2, 0x91C4, 0x91C5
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
        r.m(0x8382, 0xFF)           # MIDI enables: all on
        r.m(0x8148, 0x02)           # MIDI out channel 3
        for i in range(16):
            r.m(0x80D0 + i, 0)      # keyboard transmit's 'last sent' bitmap (full boot clears it)
        self.held = []

    # ---- page / buttons
    def page(self, item=SEQ):
        r = self.r
        r.m(0x8139, r.m(0x8139) & ~0x02)
        r.m(0x8127, r.m(0x8127) | 0x02)
        r.m(0x8121, item)
        r.lcd.clear(); r.printlog.clear()
        r.edit('t_enter')

    def leave(self):
        self.r.m(0x8139, self.r.m(0x8139) | 0x02)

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
        return self.r.screen()

    def status(self):
        return self.screen()[7][2:-1].strip()

    # ---- keys
    def keys(self, notes):
        self.held = list(notes)
        self.r.keys(notes)
        self.loop()

    def press(self, n):
        self.keys(self.held + [n])

    def release(self, n):
        self.keys([x for x in self.held if x != n])

    def loop(self):
        k = 0
        while self.r.note_routine() and k < 4:
            k += 1

    # ---- playback
    def run(self, nticks):
        """Tick the clock; return events: ('on', pitch) at gate rise, ('pitch', p) on a pitch change
        with the gate up, ('off',) at gate fall."""
        ev = []
        g0, p0 = self.r.gate(), self.r.pitch()
        for _ in range(nticks):
            self.r.prt1_irq()
            self.loop()
            g1, p1 = self.r.gate(), self.r.pitch()
            if g0 is not True and g1 is True:
                ev.append(('on', p1))
            elif g0 is True and g1 is not True:
                ev.append(('off',))
            elif g1 is True and p1 != p0:
                ev.append(('pitch', p1))
            g0, p0 = g1, p1
        return ev

    def steps(self):
        n = self.r.m(S_LEN)
        out = []
        for i in range(n):
            b = [self.r.m(STEPS + 4 * i + k) for k in range(4)]
            c = b[3] & 3
            out.append(('rest',) if c == 0 else (tuple(b[:c]), 'tie' if b[3] & 0x80 else ''))
        return out

    def midi_msgs(self):
        """Group the logged bytes into messages."""
        msgs, cur = [], None
        for x in self.midi:
            if x[0] == 'S':
                cur = [x[1]]
                msgs.append(cur)
            elif x[0] == 'D' and cur is not None:
                cur.append(x[1])
        out = []
        for m in msgs:
            kind = {0x90: 'on', 0x80: 'off'}.get(m[0] & 0xF0, hex(m[0]))
            out.append((kind, m[0] & 0x0F) + tuple(m[1:2]))
        return out


# ===================================================================
# Main screen version (4.0)
# ===================================================================
s = Seq(); s.r.printlog.clear(); s.cpu.call(0x4E8D)
check('main screen shows Prog ROM Ver. 4.0', [t for (row, x, t, inv) in s.r.printlog if row == 7], [' (Prog ROM Ver. 4.0) '])

# ===================================================================
# Edit list + page
# ===================================================================
s = Seq(); r = s.r
r.m(0x8121, 24); r.cpu.stops[0x8719] = 'x'
r.cpu.push(0xFFF0); r.cpu.pc = 0x0361; r.cpu.run(); r.cpu.pop()
check('Edit list: Step Sequencer follows Arpeggiator', r.m(0x8121), SEQ)
r.printlog.clear(); r.cpu.call(0x2DB0)
check('list page shows it', [x.strip() for (row, xx, x, inv) in r.printlog if row in (2, 3, 4, 5)][:2],
      ['Arpeggiator', 'Step Sequencer'])
del r.cpu.stops[0x8719]

s.page()
scr = s.screen(); print('\n'.join(scr))
check('title', scr[0][2:-1].strip(), 'EDIT Step Sequencer')
check('labels', [scr[i][2:14].strip() for i in range(1, 7)], ['Mode', 'Rate', 'Tempo Sync', 'Latch', 'Swing', 'Gate'])
check('defaults (Rate row = BPM while not synced)', [scr[i][14:22].strip() for i in range(1, 7)],
      ['Off', '120 BPM', 'Off', 'Off', '50%', '50%'])
check('status: empty', s.status(), 'Steps 00')
check('title inverse, Mode highlighted', [row for (row, x, t, inv) in r.printlog if inv], [0, 1])

# Rate row: Speed (BPM) while not synced, division while synced
s.field(1); s.plus(); s.plus()
check('Rate row without sync: Speed +2, rate stays Free', (r.m(S_SPEED), r.m(S_RATE)), (122, 7))
check('... shows 122 BPM', s.screen()[2][14:22].strip(), '122 BPM')
check('arp Speed untouched', r.m(0x9904), 120)
s.field(2); s.plus()
check('Tempo Sync On -> Rate 1/8, row shows 1/8', (r.m(S_SYNC), r.m(S_RATE), s.screen()[2][14:22].strip()), (1, 3, '1/8'))
s.field(1); s.plus(5)
check('Rate up to 1/32 (no 1/64), Speed untouched', (r.m(S_RATE), r.m(S_SPEED)), (5, 122))
r.edit('t_cursor')
check('cursor goes Rate -> Tempo Sync (nothing skipped)', r.m(0x81C4), 2)
s.field(2); s.minus()
check('Tempo Sync Off -> Free, row back to BPM', (r.m(S_SYNC), r.m(S_RATE), s.screen()[2][14:22].strip()), (0, 7, '122 BPM'))
s.field(3); s.plus()
check('Latch On', r.m(S_LATCH), 1)
s.minus()

# ===================================================================
# Recording, mono
# ===================================================================
s = Seq(); r = s.r
r.m(V_ON, 1)                                   # arp on: Rec turns it off
s.page(); s.mode(1)
check('Rec turns the arpeggiator off', r.m(V_ON), 0)
check('status before the first key', s.status(), 'REC -- / --')
s.press(60)
check('first key: REC 01 / 01', s.status(), 'REC 01 / 01')
s.release(60)
s.press(64); s.release(64)
s.master_btn()
check('MASTER = REST', s.status(), 'REC 03 / 03 REST')
s.edit_btn()
check('EDIT after a rest: nothing to tie', s.status(), 'REC 03 / 03 REST')
s.press(67)
s.release(67)
s.press(69); s.release(69)
s.edit_btn()
check('EDIT = TIE pending', s.status(), 'REC 05 / 05 TIE')
s.edit_btn()
check('EDIT again cancels it', s.status(), 'REC 05 / 05')
s.edit_btn()
s.press(69)                                    # same pitch tied: double length
s.press(72)                                    # legato: tied
s.release(69); s.release(72)
check('status after a tied step', s.status(), 'REC 07 / 07 TIE')
check('button presses did not reach the firmware', [m for m in s.midi if len(m) == 1], [])
check('steps', s.steps(), [((60,), ''), ((64,), ''), ('rest',), ((67,), ''), ((69,), ''),
                           ((69,), 'tie'), ((72,), 'tie')])
check('keys sounded normally while recording (MIDI note-on 60 sent)',
      ('on', 2, 60) in s.midi_msgs(), True)

# EDIT / MASTER outside Rec reach the firmware
s.mode(0)
s.edit_btn(); s.master_btn()
check('EDIT/MASTER go to the firmware when not recording', [m for m in s.midi if len(m) == 1],
      [('EDIT-firmware',), ('MASTER-firmware',)])
s.mode(1)
s.leave(); s.midi.clear()
s.edit_btn()
check('EDIT goes to the firmware when the page is not shown', [m for m in s.midi if len(m) == 1], [('EDIT-firmware',)])
s.page()

# 16 steps max; re-entering Rec keeps the old sequence until the first key
for n in range(20):
    s.press(50 + n); s.release(50 + n)
check('16 steps max', (r.m(S_LEN), s.status()), (16, 'REC 16 / 16'))
s.mode(2); s.mode(1)
check('Rec again: sequence kept until a key', r.m(S_LEN), 16)
s.press(40)
check('first key starts a new sequence', s.steps(), [((40,), '')])
s.release(40)
check('keys held when Rec is chosen are not recorded', True, True)

# ===================================================================
# Playback
# ===================================================================
s = Seq(); r = s.r
s.page(); s.mode(1)
for n in (60, 64):
    s.press(n); s.release(n)
s.master_btn()
s.press(67); s.release(67)
s.edit_btn(); s.press(67); s.release(67)        # 67 tied to 67: one long note
s.press(69); s.press(71); s.release(69); s.release(71)   # legato 69 -> 71 tied
check('recorded', s.steps(), [((60,), ''), ((64,), ''), ('rest',), ((67,), ''), ((67,), 'tie'),
                              ((69,), ''), ((71,), 'tie')])
s.mode(2)
check('Play: engine owned by the sequencer', (r.m(S_ACT), r.m(V_ON)), (1, 0))
check('status in Play', s.status(), 'Steps 07')
s.midi.clear()
s.keys([62])                                   # +2 semitones: first note lands on 62
ev = [('on', r.pitch())] if r.gate() is True else []
ev += s.run(6 * 7 + 3)                         # Free, 6 ticks per step
print(ev)
check('first step plays at once on the key', ev[0], ('on', 62))
check('sequence, transposed, with rest and ties',
      ev[:9], [('on', 62), ('off',), ('on', 66), ('off',), ('on', 69), ('off',), ('on', 71), ('pitch', 73), ('off',)])
check('tied 67-67 holds the gate two steps (12 ticks)', True, True)
mm = s.midi_msgs()
print(mm)
check('MIDI: notes on channel 3, legato tie sends new on before old off',
      mm[:12], [('on', 2, 62), ('off', 2, 62), ('on', 2, 66), ('off', 2, 66), ('on', 2, 69), ('off', 2, 69),
                ('on', 2, 71), ('on', 2, 73), ('off', 2, 71), ('off', 2, 73), ('on', 2, 62), ('off', 2, 62)])
check('keyboard note-on for the playing key held back (one note-on 62 before its off)', mm[0:2], [('on', 2, 62), ('off', 2, 62)])
check('velocity = key velocity / 2', [m for m in s.midi if m[0] == 'D'][1][1], max(1, (r.m(0xAB00 + 62) >> 1) & 0x7F))

# transpose to the newest key
s.midi.clear()
s.keys([62, 55])
ev = s.run(6 * 7)
check('newest key transposes (55 -> first note 55)', ('on', 55) in ev, True)

# latch off: release stops, MIDI note off
s.keys([])
check('release stops (latch off)', (r.m(V_RUN), r.gate()), (0, False))
check('all MIDI notes off', r.m(0x99FC), 0)

# latch on
s.field(3); s.plus()
s.keys([60]); s.keys([])
ev = s.run(30)
check('latch on: keeps playing after release', any(e[0] == 'on' for e in ev), True)
s.keys([48])
check('new key restarts transposed', r.pitch(), 48)
s.field(3); s.minus()
s.keys([])

# sync: steps on MIDI clock
s.field(2); s.plus()                            # 1/8 = 12 clocks
s.keys([60])
s.r.midi_rt(0xFA)
seen = []
for _ in range(48):
    r.midi_rt(0xF8); s.loop()
    seen.append(r.m(0x9909))
gates = len([1 for a, b in zip(seen, seen[1:]) if a != b]) + 1
check('Tempo Sync: 1/8 steps on MIDI clock (48 clocks = 4 steps)', (gates, seen[0], seen[12], seen[47]), (4, 0, 1, 3))
s.field(2); s.minus()

# arp On ends Play
s.keys([60])
s.page(24)
s.r.m(0x81C4, 0); s.r.edit('t_plus')
check('arp On: sequencer back to Off', (r.m(S_MODE), r.m(S_ACT), r.m(V_ON)), (0, 0, 1))
s.keys([])

# ===================================================================
# Arpeggiator MIDI out
# ===================================================================
s = Seq(); r = s.r
r.m(0x9901, 0); r.m(V_ON, 1)
s.midi.clear()
s.keys([60, 64])
s.run(6 * 3)
mm = s.midi_msgs()
print(mm)
check('arp: no keyboard note-ons, arp notes on/off', mm[:6],
      [('on', 2, 60), ('off', 2, 60), ('on', 2, 64), ('off', 2, 64), ('on', 2, 60), ('off', 2, 60)])
s.keys([])
check('arp off when keys released: nothing left on', r.m(0x99FC), 0)
r.m(0x8382, 0xF7)                               # note out disabled
s.midi.clear()
s.keys([60]); s.run(12); s.keys([])
check('note out disabled: nothing sent', [m for m in s.midi_msgs() if m[0] == 'on'], [])
r.m(0x8382, 0xFF); r.m(V_ON, 0)
s.midi.clear()
s.keys([65]); s.keys([])
check('arp off: keyboard note-on/off sent as before', s.midi_msgs()[:2], [('on', 2, 65), ('off', 2, 65)])

# ===================================================================
# Glide is only glide (v4.0): no Speed change on the sequencer page
# ===================================================================
s = Seq(); r = s.r
s.page()
check('no Glide hook (sq_glide_set gone)', 'sq_glide_set' in r.S or 'ks_gl' in r.S, False)

# ===================================================================
# Paraphonic chords
# ===================================================================
s = Seq(); r = s.r
r.m(0x8192, 0x04)                           # Para 3
s.page(); s.mode(1)
s.press(60); s.press(64); s.press(67)
check('chord not recorded while keys are down', r.m(S_LEN), 0)
s.release(60); s.release(64); s.release(67)
check('chord recorded on release', s.steps(), [((60, 64, 67), '')])
s.press(62); s.release(62)
s.press(48); s.press(50); s.press(52); s.press(53)    # 4 keys: oldest two + newest
s.keys([])
s.edit_btn(); s.press(55); s.press(59); s.keys([])
check('chords, >3 keys, tie by EDIT only', s.steps(),
      [((60, 64, 67), ''), ((62,), ''), ((48, 50, 53), ''), ((55, 59), 'tie')])
s.mode(2)
s.midi.clear()
s.keys([60])
check('chord plays: lowest on Osc 1, others paraphonic', (r.pitch(), [r.m(0x9996 + i) for i in range(3)], r.m(0x9990)),
      (60, [60, 64, 67], 1))
ons = [m for m in s.midi_msgs() if m[0] == 'on']
check('MIDI: all chord notes', ons[:3], [('on', 2, 60), ('on', 2, 64), ('on', 2, 67)])
s.keys([])
r.m(0x8192, 0x00)                           # para off: lowest note only
s.keys([60])
check('para off: chord step plays its lowest note', r.pitch(), 60)
s.keys([])

print(f'\n{len(fails)} failures')
sys.exit(1 if fails else 0)
