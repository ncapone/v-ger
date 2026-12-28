import os
"""Edit menu, page display, knob and clock-ownership tests (real firmware in emulation)."""
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa
from test_arp import check, fails, V, main_loop  # noqa  (re-runs engine tests first)

print('\n--- menu / display / knob ---')


def run_until(r, addr, stop):
    r.cpu.stops[stop] = 'stop'
    r.cpu.push(0xFFF0)
    r.cpu.pc = addr
    res = r.cpu.run()
    del r.cpu.stops[stop]
    r.cpu.pop()
    return res


# ---- Edit list navigation wraps over 25 items
r = Rig()
r.m(0x8121, 23)
run_until(r, 0x0361, 0x8719)
check('next item after 23 is 24 (Arpeggiator)', r.m(0x8121), 24)
run_until(r, 0x0361, 0x8719)
check('next item after 24 is 25 (Step Sequencer)', r.m(0x8121), 25)
run_until(r, 0x0361, 0x8719)
check('next item after 25 is 26 (Filter Envelope)', r.m(0x8121), 26)
run_until(r, 0x0361, 0x8719)
check('next item after 26 is 27 (Volume Envelope)', r.m(0x8121), 27)
LAST = 28                               # Oscillator Tune is the last Edit item
for _ in range(LAST - 27):
    run_until(r, 0x0361, 0x8719)
run_until(r, 0x0361, 0x8719)
check(f'next item after {LAST} wraps to 0', r.m(0x8121), 0)
run_until(r, 0x03D5, 0x8719)
check(f'previous item before 0 is {LAST}', r.m(0x8121), LAST)

# ---- Edit list page shows the new name
r.lcd.clear()
r.m(0x8121, 24)
run_until(r, 0x2DA8, 0xFFF1) if False else None
r.cpu.call(0x2DB0)          # label + the 4 names of the current list page
names = [s for (row, x, s, inv) in r.printlog if row in (2, 3, 4, 5)]
check('list page 7 row 1 = Arpeggiator', names[0].strip(), 'Arpeggiator')
check('list page 7 rows 2-4 = Step Sequencer, Filter Envelope, Volume Envelope', [n.strip() for n in names[1:4]], ['Step Sequencer', 'Filter Envelope', 'Volume Envelope'])
inv_rows = [row for (row, x, s, inv) in r.printlog if inv and row in (2, 3, 4, 5)]
check('Arpeggiator row highlighted', inv_rows, [2])
r.m(0x8121, 20); r.printlog.clear(); r.cpu.call(0x2DB0)
names = [s.strip() for (row, x, s, inv) in r.printlog if row in (2, 3, 4, 5)]
check('page 6 names unchanged', names, ['MIDI CLK Divider', 'Preset Cursor', 'Sound Category', 'Preset Name'])

# ---- Entering the page
r = Rig(); r.enter_arp_page()
scr = r.screen()
print('\n'.join(scr))
check('title', scr[0][2:23].strip(), 'EDIT Arpeggiator')
check('defaults shown (Rate row = BPM while not synced)', [scr[i][14:23].strip() for i in range(1, 8)],
      ['Off', 'Up', '1', '120 BPM', 'Off', 'Off', '50%'])
check('labels', [scr[i][2:14].strip() for i in range(1, 8)],
      ['Arpeggiator', 'Mode', 'Octave', 'Rate', 'Tempo Sync', 'Latch', 'Swing'])
hl = [(row) for (row, x), (s, inv) in r.lcd.items() if inv and 0 < row < 8]
check('cursor on first field', hl, [1])

# ---- +1 on Arpeggiator turns it on and wakes the note routine
r.m(0x8128, 0)
r.edit('t_plus')
check('+1 sets On', r.m(V['ON']), 1)
check('note routine woken', bool(r.m(0x8128) & 0x80), True)

# ---- Cursor walks 8 fields (Gate last; page scrolls), none skipped
seen = []
for _ in range(8):
    r.edit('t_cursor'); seen.append(r.m(0x81C4))
check('cursor order', seen, [1, 2, 3, 4, 5, 6, 7, 0])
r.m(0x81C4, 5); r.edit('t_plus')
check('Latch +1 = On', (r.m(0x9907), r.screen()[6][14:23].strip()), (1, 'On'))
r.edit('t_minus')
check('Latch -1 = Off', (r.m(0x9907), r.screen()[6][14:23].strip()), (0, 'Off'))
# Mode +1 x9 clamps at Bounce (9 patterns), shown 8 wide
r.m(0x81C4, 1)
names = []
for _ in range(9):
    r.edit('t_plus'); names.append(r.screen()[2][14:23].strip())
check('mode clamps at Bounce', r.m(V['MODE']), 8)
check('mode names', names, ['Down', 'Up&Down', 'Random', 'Assign', 'Converge', 'Diverge', 'Repeat', 'Bounce', 'Bounce'])
r.m(0x81C4, 2)
shown = []
for _ in range(4):
    r.edit('t_plus'); shown.append(r.screen()[3][14:23].strip())
check('octave clamps at 3', (r.m(V['OCT']), shown), (2, ['2', '3', '3', '3']))
shown = []
for _ in range(5):
    r.edit('t_minus'); shown.append(r.screen()[3][14:23].strip())
check('octave down to -2 and stops', (r.m(V['OCT']), r.m(0x99D7), shown), (2, 1, ['2', '1', '-1', '-2', '-2']))
for _ in range(2):
    r.edit('t_plus')
check('back to 1 (the default)', (r.m(V['OCT']), r.m(0x99D7), r.screen()[3][14:23].strip()), (0, 0, '1'))
# Rate row while not synced: it is the Speed (rate stays Free)
r.m(0x81C4, 3); r.edit('t_minus')
check('Rate row without sync: -1 = Speed 119, rate stays Free', (r.m(V['SPEED']), r.m(V['RATE'])), (119, 7))
check('Rate row shows 119 BPM', r.screen()[4][14:23].strip(), '119 BPM')
r.edit('t_plus')
# Sync on -> Rate becomes last synced (1/8) and the row shows the division
r.m(0x81C4, 4); r.edit('t_plus')
check('sync on', (r.m(V['SYNC']), r.m(V['RATE'])), (1, 3))
check('Rate row shows 1/8 while synced', r.screen()[4][14:23].strip(), '1/8')
r.m(0x81C4, 3); r.edit('t_plus'); r.edit('t_plus')
check('rate 1/8 -> 1/32, Speed untouched', (r.m(V['RATE']), r.m(V['SPEED'])), (5, 120))
check('Rate row shows 1/32', r.screen()[4][14:23].strip(), '1/32')
r.m(0x81C4, 4); r.edit('t_minus')
check('sync off -> Free, last rate kept', (r.m(V['SYNC']), r.m(V['RATE']), r.m(V['LASTRATE'])), (0, 7, 5))
check('Rate row back to BPM, no leftover characters', r.screen()[4][14:23].strip(), '120 BPM')
r.edit('t_plus')
check('sync on again restores 1/32', r.m(V['RATE']), 5)
r.edit('t_minus')

# ---- Speed via -1/+1 on the Rate row (not synced)
r.m(0x81C4, 3)
r.edit('t_plus')
check('speed +1', r.m(V['SPEED']), 121)
r.m(V['SPEED'], 240); r.edit('t_plus')
check('speed max 240', r.m(V['SPEED']), 240)
r.m(V['SPEED'], 20); r.edit('t_minus')
check('speed min 20', r.m(V['SPEED']), 20)
r.m(V['SPEED'], 120)

# ---- Exit goes back to the list
r.cpu.stops[0x2DE8] = 'list'
r.cpu.hl = r.S['t_exit']; r.cpu.push(0xFFF0); r.cpu.pc = 0x2D3D
check('exit jumps to Edit list redraw', r.cpu.run(), 'list')
del r.cpu.stops[0x2DE8]

# ---- Glide Rate knob (v4.0): stock again, no Speed control
r = Rig(); r.enter_arp_page()
check('Glide store A:538C is stock', bytes(r.cpu.rd(0x538C + i) for i in range(4)).hex(), 'ed531b89')
# ---- PRT1 programming matches the internal clock's table
r = Rig()
r.m(V['ON'], 1); r.keys([60]); main_loop(r)
regs = {p: v for (t, p, v) in [x for x in r.cpu.io_out if x[0] == 'int']}
r.cpu.cbr = 7
e = 2 * (120 - 20)
def sub_reload(bpm):
    # 32 subticks per 24 ppqn tick: table entry x prescaler / 32, rounded
    i = bpm - 20
    t = r.cpu.rd(0xFD00 + 2 * i) | r.cpu.rd(0xFD01 + 2 * i) << 8
    presc = 4 if i < 9 else (2 if i < 0x26 else 1)
    v = (t * presc + 16) // 32
    return (v & 0xFF, v >> 8)


check('RLDR1 = 120 BPM table entry / 32 (subticks)', (regs.get(0x16), regs.get(0x17)), sub_reload(120))
check('Free clock in subtick mode', r.m(0x9911), 1)
# changing speed while running reprograms
r.io = r.cpu.io_out.clear()
r.m(0x81C4, 3); r.m(0x8139, r.m(0x8139) & ~2); r.m(0x8127, r.m(0x8127) | 2); r.m(0x8121, 24)
r.edit('t_plus')
regs = {p: v for (t, p, v) in [x for x in r.cpu.io_out if x[0] == 'int']}
r.cpu.cbr = 7
e = 2 * (121 - 20)
check('speed change reprograms RLDR1', (regs.get(0x16), regs.get(0x17)), sub_reload(121))

# ---- Internal MIDI clock running: arp does not take PRT1, follows its ticks
r = Rig()
r.m(0x81C6, r.m(0x81C6) | 0x10)             # internal clock on
r.m(0x81E6, 80)                             # Master BPM 100
r.m(0x8367, 1); r.m(0x81E7, 1)
r.m(V['ON'], 1); r.m(V['MODE'], 0); r.keys([60, 64]); main_loop(r)
check('internal clock on: PRT1 not taken', r.m(V['OWN']), 0)
p0 = r.pitch()
for i in range(6):
    r.prt1_irq(); main_loop(r)
check('internal clock ticks drive Free steps (6 per step)', (p0, r.pitch()), (60, 64))
r.enter_arp_page()
check('Rate row shows the Master BPM', r.screen()[4][14:17], '100')

# ---- Without the arp, the PRT1 ISR runs the original internal-clock code
r = Rig()
r.m(0x81C6, r.m(0x81C6) | 0x10); r.m(0x8367, 3); r.m(0x81E7, 1)
r.prt1_irq()
check('original ISR reload of 81E7 from 8367', r.m(0x81E7), 3)

print('\n%d failures total' % len(fails))
sys.exit(1 if fails else 0)
