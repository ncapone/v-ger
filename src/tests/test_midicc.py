"""MIDI CC control (CC 89-113) of the new settings, through the firmware's own MIDI parser."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa

fails = []


def check(name, got, exp):
    ok = got == exp
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'\n     got {got}\n     exp {exp}'))
    if not ok:
        fails.append(name)


def rig():
    r = Rig()
    for a in range(0x836C, 0x8384):
        r.m(a, 0xFF)                    # MIDI receive enables on (as at a real boot)
    r.m(0x8147, 0)                      # receive channel 1
    return r


def send(r, *msg):
    for b in msg:
        r.cpu.steps = 0
        r.cpu.a = b
        r.cpu.call(0x5817)


def service(r):
    r.cpu.steps = 0
    r.cpu.de = 0x1234
    r.cpu.call(r.S['svc_poll'])
    return r.cpu.de


def cc(r, n, v):
    send(r, 0xB0, n, v)
    return service(r)


def nrpn(r, lsb, v):
    send(r, 0xB0, 99, 1, 0xB0, 98, lsb, 0xB0, 6, v)
    service(r)


def m(r, a):
    return r.m(a)


V = dict(ON=0x9900, MODE=0x9901, OCT=0x9902, RATE=0x9903, SPEED=0x9904, SYNC=0x9905, LAST=0x9906,
         LATCH=0x9907, SW=0x9913, GATE=0x99CC)
S = dict(MODE=0x99F9, RATE=0x91C0, SPEED=0x91C1, SYNC=0x91C2, LAST=0x91C3, LATCH=0x91C4, SW=0x91FF, GATE=0x99CD,
         INIT=0x99FB)
E_F, E_V = 0x99A8, 0x99B0
C_OSC, C_PT, B_OSC2 = 0x999D, 0x999E, 0x98FE

# ---- the table: only CC 89-113 changed; everything else stock
stock = Rig(patched=False)
r = rig()
diff = [n for n in range(128) if r.cpu.rw(0x9077 + 2 * n) != stock.cpu.rw(0x9077 + 2 * n)]
check('CC table: exactly CC 89-113 rerouted (6, 38, 114-127 stock)', diff, list(range(89, 114)))
check('LFO reading kept through svc_poll', service(r), 0x1234)

# ---- Arpeggiator 89-96
r = rig()
cc(r, 89, 0); a = m(r, V['ON'])
cc(r, 90, 0); b = m(r, V['MODE'])
cc(r, 90, 14); c = m(r, V['MODE'])
cc(r, 90, 15); d = m(r, V['MODE'])
cc(r, 90, 127); e = m(r, V['MODE'])
check('CC 90 Arp Mode: 9 bands (0, 14 -> Up; 15 -> Down; 127 -> Bounce)', (b, c, d, e), (0, 0, 1, 8))
got = []
for v in (0, 25, 26, 51, 52, 76, 77, 102, 103, 127):
    cc(r, 91, v); got.append((m(r, 0x99D7), m(r, V['OCT'])))
check('CC 91 Arp Octave: 5 bands -2 / -1 / 1 / 2 / 3 (down flag, octaves - 1)', got,
      [(1, 2), (1, 2), (1, 1), (1, 1), (0, 0), (0, 0), (0, 1), (0, 1), (0, 2), (0, 2)])
cc(r, 91, 64)
# Rate: BPM while not synced, division while synced
cc(r, 92, 0); a = (m(r, V['SPEED']), m(r, S['SPEED']))
cc(r, 92, 64); b = (m(r, V['SPEED']), m(r, S['SPEED']))
cc(r, 92, 127); c = (m(r, V['SPEED']), m(r, S['SPEED']))
mid = 20 + round(64 * 220 / 127)
check('CC 92 Rate, not synced = Speed of arp AND sequencer: 20 / 131 / 240 BPM',
      (a, b, c, m(r, V['RATE']), m(r, S['RATE'])), ((20, 20), (mid, mid), (240, 240), 7, 7))
cc(r, 93, 127)
check('CC 93 Tempo Sync On for both: rates = last synced (1/8)',
      (m(r, V['SYNC']), m(r, V['RATE']), m(r, S['SYNC']), m(r, S['RATE'])), (1, 3, 1, 3))
cc(r, 92, 90); a = (m(r, V['RATE']), m(r, S['RATE']))
cc(r, 92, 127); b = (m(r, V['RATE']), m(r, S['RATE']))
cc(r, 92, 0); c = (m(r, V['RATE']), m(r, S['RATE']))
check('CC 92 synced: same division for both (90 -> 1/16); 127 -> arp 1/64, seq stops at 1/32; 0 -> 1/1',
      (a, b, c, m(r, V['SPEED']), m(r, S['SPEED'])), ((4, 4), (6, 5), (0, 0), 240, 240))
cc(r, 93, 0)
check('CC 93 Tempo Sync Off for both: Free, divisions kept',
      (m(r, V['SYNC']), m(r, V['RATE']), m(r, V['LAST']), m(r, S['SYNC']), m(r, S['RATE']), m(r, S['LAST'])),
      (0, 7, 0, 0, 7, 0))
cc(r, 93, 64)
r.m(S['SYNC'], 0); r.m(S['RATE'], 7)              # sequencer synced separately (panel) ...
cc(r, 92, 127)
check('each follows its own sync: arp synced -> 1/64, sequencer free -> 240 BPM',
      (m(r, V['RATE']), m(r, S['RATE']), m(r, S['SPEED'])), (6, 7, 240))
cc(r, 93, 0)
cc(r, 94, 127); a = m(r, V['LATCH'])
cc(r, 95, 0); b = m(r, V['SW'])
cc(r, 95, 64); c = m(r, V['SW'])
cc(r, 95, 127); d = m(r, V['SW'])
check('CC 94 Latch On, CC 95 Swing 0 / 50 / 100 %', (a, b, c, d), (1, 0, 50, 100))
cc(r, 95, 64)
cc(r, 96, 0); a = m(r, V['GATE'])
cc(r, 96, 127); b = m(r, V['GATE'])
cc(r, 96, 64); c = r.cpu.rw(0x99A6)
check('CC 96 Arp Gate: Off .. 100 %, reaches the engine', (a, b, c), (0, 100, 192 * 50 // 100))

r = rig()
r.keys([60, 64]); r.note_routine()
cc(r, 89, 127)
for _ in range(3):
    r.note_routine()
check('CC 89 Arp On (127): starts with the held keys', (m(r, V['ON']), m(r, 0x9908)), (1, 1))
cc(r, 89, 0)
r.note_routine()
check('CC 89 Arp Off (0): stops', (m(r, V['ON']), m(r, 0x9908)), (0, 0))

# ---- Sequencer 97-100
r = rig()
cc(r, 97, 127)
check('CC 97 Seq Mode 127 = Play', (m(r, S['INIT']), m(r, S['MODE']), m(r, 0x99F8)), (1, 2, 1))
cc(r, 97, 64)
check('CC 97 Seq Mode 64 = Rec', m(r, S['MODE']), 1)
cc(r, 97, 0)
check('CC 97 Seq Mode 0 = Off', (m(r, S['MODE']), m(r, 0x99F8)), (0, 0))
cc(r, 114, 127); cc(r, 115, 127)
check('CC 114 / 115: ignored now (stock)', (m(r, S['SPEED']), m(r, S['SYNC'])), (120, 0))
cc(r, 98, 127); a = m(r, S['LATCH'])
cc(r, 99, 32); b = m(r, S['SW'])
cc(r, 100, 0); c = m(r, S['GATE'])
check('CC 98 Latch, 99 Swing, 100 Gate', (a, b, c), (1, round(32 * 100 / 127), 0))
check('arp settings untouched by sequencer CCs', (m(r, V['SPEED']), m(r, V['SW']), m(r, V['GATE'])), (120, 50, 50))

# ---- Envelopes 101-112 (Loop before Reset)
r = rig()
rows = ['Delay', 'Hold', 'Vel Amt', 'KB Track', 'Loop', 'Reset']
idx = [0, 1, 2, 3, 5, 4]                          # row in E_F / E_V
top = {0: 64, 1: 64, 2: 100, 3: 100, 4: 1, 5: 1}
got, exp = [], []
for k, (name, row) in enumerate(zip(rows, idx)):
    cc(r, 101 + k, 127); cc(r, 107 + k, 127)
    got.append((name, m(r, E_F + row), m(r, E_V + row)))
    exp.append((name, top[row], top[row]))
check('CC 101-106 VCF, 107-112 VCA envelope: 127 = top of each setting', got, exp)
cc(r, 105, 0); cc(r, 106, 63); cc(r, 111, 64); cc(r, 112, 0)
check('VCF Loop Off (105=0), VCF Reset Off (106=63), VCA Loop On (111=64), VCA Reset Off (112=0)',
      (m(r, E_F + 5), m(r, E_F + 4), m(r, E_V + 5), m(r, E_V + 4)), (0, 0, 1, 0))
cc(r, 101, 64); cc(r, 103, 64)
check('mid values: Delay 32 of 64, Vel Amt 50 %', (m(r, E_F), m(r, E_F + 2)), (32, 50))

# ---- Beat Freq 113
r = rig()
cc(r, 113, 127); a = m(r, B_OSC2)
cc(r, 113, 0); b = m(r, B_OSC2)
cc(r, 113, 64); c = m(r, B_OSC2)
check('CC 113 Beat Freq (selected oscillator): +3.5 / -3.5 / 0 Hz', (a, b, c), (35, 0x100 - 35, 0))

# ---- untouched numbers behave as stock
r = rig()
p0 = r.cpu.rw(0x8026)
send(r, 0xB0, 99, 1, 0xB0, 98, 0, 0xB0, 6, 100); service(r)
check('CC 6 is the Voyager parameter again (no NRPN handling)', r.cpu.rw(0x8026) != p0, True)
check('... and CC 99/98 there set Seq Swing / Seq Latch, as mapped', (m(r, S['SW']), m(r, S['LATCH'])), (1, 0))
before = [m(r, a) for a in range(0x9900, 0x9A00)]
for n in (114, 115, 116, 117, 118, 119, 120, 121, 124, 125, 126, 127):
    send(r, 0xB0, n, 127); service(r)
check('CC 114-121, 124-127: ignored as on the stock firmware', [m(r, a) for a in range(0x9900, 0x9A00)], before)

# ---- other channel ignored
r = rig()
send(r, 0xB3, 95, 0); service(r)
check('CC on another channel is ignored', m(r, V['SW']), 50)

# ---- redraw when the page is on screen
r = rig()
r.m(0x8139, r.m(0x8139) & ~0x02); r.m(0x8127, r.m(0x8127) | 0x02); r.m(0x8121, 24)
r.lcd.clear(); r.printlog.clear(); r.edit('t_enter')
cc(r, 90, 127)
check('Arpeggiator page on screen: redrawn (Mode Bounce)', r.screen()[2][14:23].strip(), 'Bounce')
cc(r, 92, 0)
check('... Rate row redrawn (20 BPM)', ' '.join(r.screen()[4][14:23].split()), '20 BPM')
r.m(0x8121, 26)
r.lcd.clear(); r.printlog.clear(); r.edit('t_enter')
cc(r, 103, 127)
check('Filter Envelope page on screen: Vel Amt redrawn', '100' in r.screen()[3], True)

print(f'\n{len(fails)} failures')
sys.exit(1 if fails else 0)
