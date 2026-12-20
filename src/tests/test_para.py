"""Paraphonic mode and Oscillator Tune tests."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa
from test_arp import check, fails, main_loop, V  # noqa  (arp engine re-tested on this build)

print('\n--- paraphonic ---')
STEP = (0xFFFF - 0x8000) // 7          # default tuning: 4681 units per semitone


def big_font(r):
    log = []

    def trap(cpu):
        hl, s = cpu.hl, ''
        while True:
            ch = cpu.rd(hl); hl += 1; s += chr(ch & 0x7F)
            if ch & 0x80:
                break
        cpu.hl = hl
        log.append(s)
    r.cpu.traps[0x2467] = trap
    return log


def dac(r, chan, value):  # chan n = parameter 8012+2n, called with D=group, B=n%8
    r.cpu.stops[0x55E8] = 'dac'
    r.cpu.b, r.cpu.hl = chan & 7, value
    r.cpu.d, r.cpu.e = 2 << (chan >> 3), 0x20 | (chan & 7)
    r.cpu.push(0xFFF0); r.cpu.pc = 0x55E5
    res = r.cpu.run()
    del r.cpu.stops[0x55E8]; r.cpu.pop()
    return r.cpu.hl if res == 'dac' else None


def octv(r, b, value):  # plain DAC routine A:5520, group E=1, B=0x80+n
    r.cpu.stops[0x5523] = 'oct'
    r.cpu.b, r.cpu.c, r.cpu.d, r.cpu.e, r.cpu.hl = b, 0x50, 0x08, 0x01, value
    r.cpu.push(0xFFF0); r.cpu.pc = 0x5520
    res = r.cpu.run()
    del r.cpu.stops[0x5523]; r.cpu.pop()
    return r.cpu.hl if res == 'oct' else None


OCT = 0x28F5


def item(r, idx):
    r.m(0x8139, r.m(0x8139) & ~2); r.m(0x8127, r.m(0x8127) | 2); r.m(0x8121, idx)


def gates(r):
    """Watch every write to the gate instruction during a main-loop pass."""
    seen = []
    old = r.cpu.wr

    def wr(a, v):
        old(a, v)
        if a == 0x8730:
            seen.append({0x80: True, 0x7F: False}.get(v, v))
    r.cpu.wr = wr
    return seen


# ---- Keyboard Modes: fifth option
r = Rig(); log = big_font(r)
item(r, 10); r.m(0x8192, 0x03)
r.edit('t_plus')
check('+1 after "1 Key only" selects Para 2', (r.m(0x8192), log[-1].strip()), (0x0F, 'Para 2'))
r.edit('t_plus')
check('+1 again selects Para 3', (r.m(0x8192), log[-1].strip()), (0x07, 'Para 3'))
r.edit('t_plus')
check('+1 again stays Para 3', r.m(0x8192), 0x07)
log.clear(); r.edit('t_enter')
check('page shows Para 3', log[-1].strip(), 'Para 3')
r.edit('t_minus')
check('-1 goes to Para 2', (r.m(0x8192), log[-1].strip()), (0x0F, 'Para 2'))
log.clear(); r.edit('t_enter')
check('page shows Para 2', log[-1].strip(), 'Para 2')
r.edit('t_minus')
check('-1 goes back to "1 Key only"', (r.m(0x8192), log[-1].strip()), (0x03, '1 Key only'))
r.m(0x8192, 0x07); log.clear(); r.edit('t_enter')
check('preset saved with v1.5 Paraphonic (bit 2 only) loads as Para 3', log[-1].strip(), 'Para 3')
check('names fill the 10-character field (no leftover letters)', len(log[-1]), 10)
r.m(0x8192, 0x00); r.edit('t_plus')
check('other options unchanged (Lower -> Higher)', r.m(0x8192) & 0x07, 0x01)
r.m(0x8192, 0x12); r.edit('t_plus'); r.edit('t_plus'); r.edit('t_plus')
check('trigger-mode bit kept (Last -> 1 Key -> Para 2 -> Para 3)', r.m(0x8192), 0x17)

# ---- Voices
r = Rig(); r.m(0x8192, 0x07)
g = gates(r)
r.keys([60]); main_loop(r)
check('one key: Osc 1 plays it, gate on', (r.pitch(), r.gate()), (60, True))
check('one key: Osc 2/3 double it (unison value)', (dac(r, 12, 0x8000), dac(r, 13, 0x8000)), (0x8000, 0x8000))
r.keys([60, 64]); main_loop(r)
r.keys([60, 64, 67]); main_loop(r)
check('chord: Osc 1 = lowest', r.pitch(), 60)
check('chord: Osc 2 = +4, Osc 3 = +7', (dac(r, 12, 0x8000), dac(r, 13, 0x8000)), (0x8000 + 4 * STEP, 0x8000 + 7 * STEP))
check('no retrigger while adding notes (gate never dropped)', False in g, False)
check('other DAC channels untouched', dac(r, 15, 0x4321), 0x4321)
r.keys([60, 67]); main_loop(r)
check('release middle note: Osc 2 = +7, Osc 3 doubles lowest', (dac(r, 12, 0x8000), dac(r, 13, 0x8000)), (0x8000 + 7 * STEP, 0x8000))
check('still no retrigger', (False in g, r.gate()), (False, True))
r.keys([60, 67, 64]); main_loop(r)     # back to three
r.keys([60, 64, 67, 72]); main_loop(r)  # fourth key (newest) replaces most recent voice
check('fourth key: oldest two + newest', (r.pitch(), dac(r, 12, 0x8000), dac(r, 13, 0x8000)),
      (60, 0x8000 + 7 * STEP, 0x8000))   # 60, 67 (oldest two: 60, 67), 72 -> +12 = octave + 0
check('fourth key: Osc 3 one octave up on its Octave voltage', (octv(r, 0x85, 0x8000), octv(r, 0x86, 0x8000)), (0x8000, 0x8000 + OCT))
r.keys([]); main_loop(r)
check('all keys up: gate off', r.gate(), False)
check('pitches held through the release (no jump)', (dac(r, 12, 0x8000), dac(r, 13, 0x8000)), (0x8000 + 7 * STEP, 0x8000))
r.keys([48, 64]); main_loop(r)
check('+16: Frequency voltage +4', dac(r, 12, 0x8000), 0x8000 + 4 * STEP)
check('Osc 2 knob turned up 0x0400: chord value + 0x0400', dac(r, 12, 0x8400), 0x8000 + 4 * STEP + 0x400)
check('Osc 2 knob turned down 0x0400: chord value - 0x0400', dac(r, 12, 0x7C00), 0x8000 + 4 * STEP - 0x400)
check('knob fully up clamps at the top', dac(r, 12, 0xFFFF), 0xFFFF)
check('Osc 3 knob offset applies to Osc 3 too', dac(r, 13, 0x8100), 0x8000 + 0x100)
check('+16: Osc 2 Octave voltage one octave up (8\' -> 4\')', octv(r, 0x85, 0x8000), 0x8000 + OCT)
check('Osc 3 doubles the lowest: Octave voltage untouched', octv(r, 0x86, 0x570A), 0x570A)
check('Osc 1 Octave voltage untouched', octv(r, 0x84, 0x8000), 0x8000)
r.cpu.stops[0x5523] = 'oct'; r.cpu.b, r.cpu.c, r.cpu.d, r.cpu.e, r.cpu.hl = 0x85, 0x50, 0x08, 0x20, 0x1234
r.cpu.push(0xFFF0); r.cpu.pc = 0x5520; r.cpu.run(); del r.cpu.stops[0x5523]; r.cpu.pop()
check('other DAC group with the same B: untouched', r.cpu.hl, 0x1234)
r.keys([36, 64]); main_loop(r)
check('+28: two octaves + 4', (dac(r, 12, 0x8000), octv(r, 0x85, 0x570A)), (0x8000 + 4 * STEP, 0x570A + 2 * OCT))
check('Octave selector at 1\' (no room): stays put, note folds', octv(r, 0x85, 0xFAE1), 0xFAE1)
check('room for one of two octaves: adds one', octv(r, 0x85, 0xD1EC), 0xD1EC + OCT)
check('new chord after release triggers the gate', r.gate(), True)
r.keys([60, 69]); main_loop(r)
check('+9 = octave - 3: Frequency voltage -3', dac(r, 12, 0x8000), 0x8000 - 3 * STEP)
check('+9 = octave - 3: Octave voltage +1 octave', octv(r, 0x85, 0x8000), 0x8000 + OCT)

# ---- Arp wins; leaving the mode restores the knobs
r.m(V['ON'], 1); r.m(0x8128, 0x80); main_loop(r)
check('arp on: no oscillator override', dac(r, 12, 0x1111), 0x1111)
check('arp on: no octave override', octv(r, 0x85, 0x8000), 0x8000)
r.m(V['ON'], 0); r.m(0x8128, 0x80); main_loop(r)
check('arp off again: override back', dac(r, 12, 0x8000), 0x8000 - 3 * STEP)
r.m(0x8192, 0x03); r.m(0x8128, 0x80); main_loop(r)
check('mode left: knobs control Osc 2/3 again', dac(r, 12, 0x2222), 0x2222)

# ---- Paraphonic Tune page
r = Rig()
r.m(0x8121, 24); r.cpu.stops[0x8719] = 'x'
r.cpu.push(0xFFF0); r.cpu.pc = 0x0361; r.cpu.run(); r.cpu.pop()
check('Edit list: item after Arpeggiator is 25 (Step Sequencer)', r.m(0x8121), 25)
for _ in range(3):
    r.cpu.push(0xFFF0); r.cpu.pc = 0x0361; r.cpu.run(); r.cpu.pop()
check('then 28 (Oscillator Tune)', r.m(0x8121), 28)
r.printlog.clear(); r.cpu.call(0x2DB0)
check('list page 8', [s.strip() for (row, x, s, inv) in r.printlog if row in (2, 3, 4, 5)],
      ['Oscillator Tune', '', '', ''])
item(r, 28); r.lcd.clear(); r.printlog.clear(); r.edit('t_enter')
scr = r.screen(); print('\n'.join(scr))
check('page title', scr[0][2:].strip(' |'), 'EDIT Oscillator Tune')
check('tune page values', [scr[i][15:23].strip() for i in (1, 2, 3, 4, 5)], ['Osc 2', 'Unison', '128', '0', '0.0Hz'])
check('Beat Freq label', scr[5][2:14].strip(), 'Beat Freq')
check('page plays the edited value on Osc 2', dac(r, 12, 0x1111), 0x8000)
r.m(0x81C4, 2); r.edit('t_plus')
check('coarse +1 -> unison 0x8100', r.cpu.rw(0x98F2), 0x8100)
check('step recomputed', r.cpu.rw(0x9999), (0xFFFF - 0x8100) // 7)
r.m(0x81C4, 1); r.edit('t_plus')
check('point +7 selected, page plays it', (r.m(0x999E), dac(r, 12, 0x8000)), (1, 0xFFFF))
r.m(0x81C4, 3); r.edit('t_minus')
check('fine -1 on +7 point', r.cpu.rw(0x98F4), 0xFFFE)
r.m(0x81C4, 0); r.edit('t_plus')
check('Osc 3 selected: page drives 802C, not 802A', (dac(r, 13, 0x8000), dac(r, 12, 0x3333)), (0xFFFF, 0x3333))
item(r, 24)
check('off the page: knob values again', dac(r, 13, 0x4444), 0x4444)

# ---- Tuning kept across a restart when RAM keeps it; defaults when it is not valid
saved = r.cpu.rw(0x98F2)
r.cpu.stops[0x525A] = 'init'; r.cpu.push(0xFFF0); r.cpu.pc = r.S['a_init']; r.cpu.run(); r.cpu.pop()
check('restart with valid tuning keeps it', r.cpu.rw(0x98F2), saved)
r.m(0x98FA, r.m(0x98FA) ^ 0xFF)
r.cpu.push(0xFFF0); r.cpu.pc = r.S['a_init']; r.cpu.run(); r.cpu.pop()
check('restart with corrupt tuning loads defaults', (r.cpu.rw(0x98F2), r.cpu.rw(0x98F4)), (0x8000, 0xFFFF))

# ---- Integration: the firmware's real voltage loop (526C) with paraphonic active
r = Rig(); r.m(0x8192, 0x07)
for a in range(0x8012, 0x8060, 2):
    r.cpu.ww(a, a)                     # tag each parameter with its own address
r.keys([60, 64, 67]); main_loop(r)
seen = {}
def tr(cpu, pc, op):
    if pc == 0x55E8:
        seen[(cpu.d, cpu.b)] = cpu.hl
r.cpu.trace = tr
r.cpu.call(0x526C, max_steps=300000)
r.cpu.trace = None
osc2, osc3 = seen.get((0x04, 4)), seen.get((0x04, 5))
check('real loop: 802A (Osc 2 Freq) = paraphonic value + knob offset', osc2, 0x8000 + 4 * STEP + (0x802A - 0x8000))
check('real loop: 802C (Osc 3 Freq) = paraphonic value + knob offset', osc3, min(0xFFFF, 0x8000 + 7 * STEP + (0x802C - 0x8000)))
others = {k: v for k, v in seen.items() if k not in ((0x04, 4), (0x04, 5), (0x20, 5))}  # 805C = keyboard pitch, set by the key
check('real loop: every other channel keeps its own value', all(v == 0x8012 + 2 * ((k[0].bit_length() - 2) * 8 + k[1]) for k, v in others.items()), True)
octs = {}
def tr2(cpu, pc, op):
    if pc == 0x5523 and cpu.e == 1:
        octs[cpu.b] = cpu.hl
r.cpu.trace = tr2; r.cpu.call(0x526C, max_steps=300000); r.cpu.trace = None
check('real loop: octave words reach the DAC unchanged for C-E-G (all within +7)', (octs[0x85], octs[0x86]), (r.cpu.rw(0x800C), r.cpu.rw(0x800E)))
check('real loop: 37 channels pass through the DAC routine (8048/805A use others)', len(seen), 37)

# ---- Para 2 Osc
r = Rig(); r.m(0x8192, 0x0F)
g = gates(r)
r.keys([60, 64]); main_loop(r)
check('Para 2: Osc 1 lowest, Osc 2 = +4', (r.pitch(), dac(r, 12, 0x8000)), (60, 0x8000 + 4 * STEP))
check('Para 2: Osc 3 left on its knob', dac(r, 13, 0x5555), 0x5555)
r.keys([60, 64, 67]); main_loop(r)
check('Para 2, 3 keys: oldest + newest (60, 67)', (r.pitch(), dac(r, 12, 0x8000)), (60, 0x8000 + 7 * STEP))
check('Para 2: no retrigger while adding notes', False in g, False)
r.keys([60, 76]); main_loop(r)
check('Para 2: Osc 2 octave voltage moves, Osc 3 octave untouched', (octv(r, 0x85, 0x8000), octv(r, 0x86, 0x8000)), (0x8000 + OCT, 0x8000))

# ---- Beat Freq
T = [round(1.73123 / (440 * 2 ** ((n - 69) / 12)) * 65536) for n in range(128)]


def beat_units(note, beat, step=STEP):
    m = (step * T[note]) >> 16
    return m * abs(beat) * (1 if beat >= 0 else -1)


r = Rig()
check('beat settings start at 0 Hz (marker set at boot)', (r.m(0x98FD), r.m(0x98FE), r.m(0x98FF)), (0xB7, 0, 0))
item(r, 28); r.lcd.clear(); r.printlog.clear(); r.edit('t_enter')
r.m(0x81C4, 4)
for _ in range(15):
    r.edit('t_plus')
check('Beat Freq +15 steps shows +1.5Hz', (r.screen()[5][15:23].strip(), r.m(0x98FE)), ('+1.5Hz', 15))
for _ in range(40):
    r.edit('t_plus')
check('Beat Freq stops at +3.5Hz', (r.screen()[5][15:23].strip(), r.m(0x98FE)), ('+3.5Hz', 35))
for _ in range(80):
    r.edit('t_minus')
check('Beat Freq stops at -3.5Hz', (r.screen()[5][15:23].strip(), r.m(0x98FE)), ('-3.5Hz', 0xDD))
r.m(0x81C4, 0); r.edit('t_plus'); r.m(0x81C4, 4); r.edit('t_minus')
check('Osc 3 has its own Beat Freq', (r.m(0x98FE), r.m(0x98FF)), (0xDD, 0xFF))

r = Rig(); r.m(0x8192, 0x03)
r.cpu.ww(0x800C, 0x8000); r.cpu.ww(0x800E, 0x8000)   # Octave selectors at 8'
r.m(0x98FE, 15)                                 # Osc 2: +1.5 Hz
for note in (69, 81, 45, 33):
    r.cpu.ww(0x805C, (2 * note) << 8)
    got = dac(r, 12, 0x8000) - 0x8000
    check(f'+1.5 Hz at note {note}: Frequency voltage +{beat_units(note, 15)}', got, beat_units(note, 15))
    hz = (440 * 2 ** ((note - 69) / 12)) * (2 ** (got / STEP / 12) - 1)
    check(f'... which is 1.5 Hz +-0.1 (got {hz:.2f})', abs(hz - 1.5) < 0.1, True)
r.cpu.ww(0x805C, (2 * 69) << 8)
r.cpu.ww(0x800C, 0xA8F6)                        # Osc 2 Octave one up (4')
check('octave switch one up: offset as at note 81', dac(r, 12, 0x8000) - 0x8000, beat_units(81, 15))
r.cpu.ww(0x800C, 0x8000)
check('knob at +3 semitones: offset as at note 72', dac(r, 12, 0x8000 + 3 * STEP) - (0x8000 + 3 * STEP), beat_units(72, 15))
r.m(0x98FE, 0xF1)                               # -1.5 Hz
check('-1.5 Hz lowers the voltage by the same amount', dac(r, 12, 0x8000) - 0x8000, -beat_units(69, 15))
check('Osc 3 at 0 Hz: untouched', dac(r, 13, 0x8000), 0x8000)
r.m(0x98FF, 10)
check('Osc 3 +1.0 Hz', dac(r, 13, 0x8000) - 0x8000, beat_units(69, 10))
check('other channels untouched', dac(r, 15, 0x4321), 0x4321)
r.m(0x98FE, 35); check('clamps at the top of the range', dac(r, 12, 0xFFF0), 0xFFFF)
r.m(0x98FE, 0)

# beat on top of a Para 3 chord: Osc 2 at +4, Osc 3 at +7 above the played note
r.m(0x8192, 0x07); r.m(0x98FE, 20); r.m(0x98FF, 20)
r.keys([57, 61, 62]); main_loop(r)
check('Para 3 chord A-C#-D, +2.0 Hz: Osc 2 offset at C#', dac(r, 12, 0x8000) - (0x8000 + 4 * STEP), beat_units(61, 20))
check('... Osc 3 offset at D', dac(r, 13, 0x8000) - (0x8000 + 5 * STEP), beat_units(62, 20))
# tuning page: beat heard only on its Beat Freq row
item(r, 28); r.edit('t_enter')
check('tuning page, other rows: pure tuning value', dac(r, 12, 0x1234), 0x8000)
r.m(0x81C4, 4)
check('tuning page, Beat Freq row: beat added', dac(r, 12, 0x1234) - 0x8000, beat_units(57, 20))

print('\n%d failures total' % len(fails))
sys.exit(1 if fails else 0)
