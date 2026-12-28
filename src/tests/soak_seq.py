"""Random soak of sequencer/arp/MIDI interplay: no crashes, sane state."""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_seq.py')).read().split('# ===================================================================\n# Edit list + page')[0])
bad = []
for seed in range(int(os.environ.get('SEEDS', '6'))):
    rnd = random.Random(seed)
    s = Seq(); r = s.r
    s.page()
    for step in range(400):
        a = rnd.random()
        sp0 = r.cpu.sp; r.cpu.steps = 0
        if a < 0.25:
            n = rnd.choice([48, 55, 60, 62, 64, 67, 72])
            (s.release if n in s.held else s.press)(n)
        elif a < 0.32:
            s.keys([])
        elif a < 0.40:
            s.page(); tgt = rnd.randrange(4)              # Off / Rec / Play / Edit
            for _k in range(4):
                if r.m(S_MODE) == tgt: break
                s.field(0); (s.plus if r.m(S_MODE) < tgt else s.minus)()
            if r.m(S_MODE) != tgt:
                bad.append((seed, step, 'mode change failed', r.m(S_MODE), tgt, r.m(0x8121), r.m(0x81C4), r.m(0x8139), r.m(0x8127))); break
        elif a < 0.45:
            s.edit_btn()
        elif a < 0.50:
            s.master_btn()
        elif a < 0.55:                          # any page field (Edit: Step / Ratchet)
            s.field(rnd.randrange(8 if r.m(S_MODE) != 3 else 3)); (s.plus if rnd.random() < .5 else s.minus)()
        elif a < 0.60:
            pg = rnd.choice([24, 25, 0])
            if pg == 0:
                s.leave()
            else:
                s.page(pg)
            if pg == 24:
                r.m(0x81C4, rnd.randrange(7)); r.edit('t_plus' if rnd.random() < .5 else 't_minus')
        elif a < 0.63:
            r.m(0x8192, rnd.choice([0, 4, 0x0C]))
        elif a < 0.66:
            r.midi_rt(rnd.choice([0xFA, 0xFC, 0xFB]))
        elif a < 0.68:                          # incoming CC for the new settings
            for x in range(0x836C, 0x8384): r.m(x, 0xFF)
            msg = [0xB0, rnd.randrange(89, 114), rnd.randrange(128)]
            for b in msg:
                r.cpu.steps = 0; r.cpu.a = b; r.cpu.call(0x5817)
            r.cpu.steps = 0; r.cpu.de = 0; r.cpu.call(r.S['svc_poll'])
            s.loop()
        elif a < 0.72:                          # swing and sync changes while playing
            r.m(0x9913, rnd.choice([0, 1, 33, 50, 66, 99, 100]))
            r.m(0x91FF, rnd.choice([0, 25, 50, 75, 100]))
            r.m(0x99CC, rnd.choice([0, 1, 30, 50, 99, 100]))      # arp Gate
            r.m(0x99CD, rnd.choice([0, 25, 50, 100]))            # sequencer Gate
            r.m(0x99B6, rnd.randrange(4))                        # Direction
            r.m(0x99BF, rnd.randrange(0, 17))                    # Length (past the end = all)
            for i in range(16):                                  # ratchets
                f = r.m(0x9183 + 4 * i)
                if f & 3 and rnd.random() < 0.3:
                    r.m(0x9183 + 4 * i, (f & 0xF3) | (rnd.randrange(4) << 2))
            if rnd.random() < 0.3:
                r.m(0x9905, rnd.randrange(2)); r.m(0x91C2, rnd.randrange(2))
            r.cpu.steps = 0; r.cpu.call(r.S['clock_config'])
        else:
            for _ in range(rnd.randrange(1, 10)):
                r.prt1_irq(); r.midi_rt(0xF8); s.loop()
        if r.cpu.sp != sp0:
            bad.append((seed, step, 'stack')); break
        if r.m(0x99FC) > 3 or r.m(S_LEN) > 16 or r.m(S_MODE) > 3 or r.m(0x98DC) > 3:
            bad.append((seed, step, 'range')); break
        if r.m(S_ACT) and r.m(V_ON):
            bad.append((seed, step, 'arp and seq both on')); break
        if r.m(S_ACT) != (1 if r.m(S_MODE) == 2 else 0):
            bad.append((seed, step, 'S_ACT/S_MODE')); break
        # nothing held, latch off on both, engine idle -> no MIDI notes left on
        if not s.held and not r.m(V_LATCH) and not r.m(S_LATCH) and r.m(V_RUN) == 0 and r.m(0x99FC):
            bad.append((seed, step, 'stuck MIDI note')); break
    # balanced MIDI: every on has an off by the end
    r.cpu.steps = 0; s.page(); s.mode(0); r.m(V_ON, 0); r.m(V_LATCH, 0); s.keys([]); s.loop()
    ons = {}
    for m in s.midi_msgs():
        if m[0] == 'on': ons[m[2]] = ons.get(m[2], 0) + 1
        elif m[0] == 'off' and ons.get(m[2]): ons[m[2]] -= 1
    left = {k: v for k, v in ons.items() if v}
    if left:
        bad.append((seed, 'end', 'unbalanced', left))
    print('seed', seed, 'ok' if not bad else bad[-1])
print('problems:', bad)
sys.exit(1 if bad else 0)
