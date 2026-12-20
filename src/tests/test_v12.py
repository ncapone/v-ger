"""v1.2 tests: Octave Transpose unchanged, EDIT-hold latch and EDIT LED flash (emulated firmware)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Rig  # noqa

V = dict(ON=0x9900, LATCH=0x9907, RUN=0x9908, OWN=0x990F, SYNC=0x9905, RATE=0x9903, SPEED=0x9904,
         T10=0x99F2, HSTATE=0x99F3, LEDOVR=0x99F7)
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


# ---------------------------------------------------------------- Octave Transpose screen
for patched in (False, True):
    r = Rig(patched=patched)
    cpu = r.cpu
    shown = []

    def big(c):
        hl, s = c.hl, ''
        while True:
            ch = c.rd(hl); hl += 1
            s += chr(ch & 0x7F)
            if ch & 0x80:
                break
        c.hl = hl
        shown.append((c.c & 0x7F, s, bool(c.c & 0x80)))
    cpu.traps[0x2452] = big
    cpu.cbr = 8                          # C page 7 at F000 (as when the screen is drawn)
    r.m(0x81DA, 0x58)                    # transpose value in the middle band (0x4C-0x63)
    cpu.hl = 0xF483
    cpu.call(0x2F16)
    check(('patched' if patched else 'stock') + ' transpose items (Null kept)', [s for _, s, _ in shown], ['-2', '-1', 'Null', '+1', '+2'])
    check(('patched' if patched else 'stock') + ' transpose positions', [x for x, _, _ in shown], [4, 28, 52, 92, 116])

# ---------------------------------------------------------------- service timer, EDIT hold, LED
r = Rig()
cpu = r.cpu
S = r.S


def poll():
    cpu.de = 0x1234
    cpu.call(S['svc_poll'])
    assert cpu.de == 0x1234


def port85():
    w = [v for (p, v) in [x for x in cpu.io_out if len(x) == 2] if p == 0x85]
    return w[-1] if w else None


def irq(n=1):
    for _ in range(n):
        r.prt1_irq()


r.m(0x8129, 0xFF)                        # no buttons
poll()
check('arp off: PRT1 left alone', r.m(V['OWN']), 0)
r.m(V['ON'], 1)
poll()
check('arp on: service timer owns PRT1', r.m(V['OWN']), 2)
check('service reload 15360 (10.24 ms)', cpu.ioregs[0x16] | cpu.ioregs[0x17] << 8, 15360)
check('TIE1 + TDE1 set', cpu.ioregs[0x10] & 0x22, 0x22)
t0 = r.m(V['T10'])
irq(10)
check('10 service interrupts = 10 time units', (r.m(V['T10']) - t0) & 0xFF, 10)

# hold EDIT
r.m(0x8129, 0xFD)
poll()
irq(150); poll()
check('EDIT held 1.5 s: not latched yet', r.m(V['LATCH']), 0)
irq(44); poll()
check('EDIT held 1.99 s: not latched yet', r.m(V['LATCH']), 0)
irq(1); poll()
check('EDIT held 2.0 s: latched', r.m(V['LATCH']), 1)
irq(300); poll()
check('keep holding: no second toggle', r.m(V['LATCH']), 1)
r.m(0x8129, 0xFF); poll()

# LED flashing: record port 0x85 after every interrupt for 3 cycles
cpu.io_out.clear()
base = r.m(0x8139)
seq = []
for _ in range(34 * 6):
    irq(); poll()
    seq.append(port85())
check('only the EDIT LED bit flashes', set(v ^ base for v in seq), {0x00, 0x02})
runs, cur, n = [], seq[0], 0
for v in seq:
    if v == cur:
        n += 1
    else:
        runs.append(n); cur, n = v, 1
check('LED toggles every 34 units (0.35 s) -> 0.7 s cycle', runs[1:4], [34, 34, 34])
check('mode byte 0x8139 itself never changed', r.m(0x8139), base)

# hold again: unlatch, LED back to the firmware value
r.m(0x8129, 0xFD); poll(); irq(196); poll()
check('second 2 s hold: latch off', r.m(V['LATCH']), 0)
check('LED returned to firmware state', port85(), r.m(0x8139))
r.m(0x8129, 0xFF); poll()

# short presses do nothing
r.m(0x8129, 0xFD); poll(); irq(100); r.m(0x8129, 0xFF); poll()
r.m(0x8129, 0xFD); poll(); irq(100); poll()
check('two 1 s presses: no latch', r.m(V['LATCH']), 0)
r.m(0x8129, 0xFF); poll()

# latched arp with notes: arp's Free clock takes PRT1, timing keeps counting
r.m(V['LATCH'], 1)
r.keys([60, 64]); main_loop(r); poll()
check('arp playing in Free: arp owns PRT1', r.m(V['OWN']), 1)
r.m(V['SPEED'], 120)
cpu.hl = S['prt1_program']; cpu.call(S['call_d6'])   # prt1_program lives in bank D page 6
t0 = r.m(V['T10'])
irq(96)                                  # 96 interrupts of 31250 counts = 2.0 s
dt = (r.m(V['T10']) - t0) & 0xFF
check('time base follows the arp clock (2.0 s = 195 units)', dt in (195, 196), True)
r.m(0x8129, 0xFD); poll()
for _ in range(10):
    irq(10); poll()
check('EDIT hold while arp clock runs: unlatched', r.m(V['LATCH']), 0)
r.m(0x8129, 0xFF); poll()

# firmware internal MIDI clock takes PRT1 while the service timer runs
r = Rig(); cpu = r.cpu; S = r.S
r.m(0x8129, 0xFF); r.m(V['ON'], 1); poll()
cpu.ioregs[0x16], cpu.ioregs[0x17] = 31250 & 0xFF, 31250 >> 8
r.m(0x81C6, r.m(0x81C6) | 0x10)
before = r.m(0x81E7)
irq(1)
check('internal clock on: service timer gives PRT1 back', r.m(V['OWN']), 0)
check('stock PRT1 path ran (prescaler decremented)', r.m(0x81E7), (before - 1) & 0xFF)
poll()
check('no service restart while internal clock runs', r.m(V['OWN']), 0)

# arp off: stop the service timer and the flashing
r = Rig(); cpu = r.cpu; S = r.S
r.m(0x8129, 0xFF); r.m(V['ON'], 1); r.m(V['LATCH'], 1); poll(); irq(5); poll()
check('latched: LED override active', r.m(V['LEDOVR']), 1)
r.m(V['ON'], 0); poll()
check('arp off: PRT1 released', (r.m(V['OWN']), cpu.ioregs[0x10] & 0x02), (0, 0))
check('arp off: LED back to firmware', (r.m(V['LEDOVR']), port85()), (0, r.m(0x8139)))
r.m(0x8129, 0xFD); poll()
for _ in range(3):
    cpu.ioregs[0x16], cpu.ioregs[0x17] = 0, 0x3C
    r.m(V['T10'], (r.m(V['T10']) + 100) & 0xFF); poll()
check('arp off: EDIT hold does nothing', r.m(V['LATCH']), 1)

# the real main-loop hook: the DAC loop reaches svc_poll and still stores the LFO reading
r = Rig(); cpu = r.cpu
r.m(0x8129, 0xFF); r.m(V['ON'], 1)
cpu.call(0x526C, max_steps=300000)
check('voltage loop runs svc_poll (service timer started)', r.m(V['OWN']), 2)

print('\n%d failures total' % len(fails))
