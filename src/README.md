# Minimoog Voyager OS 4.0 (built on OS 3.6)

Arpeggiator (9 patterns), step sequencer (direction, length, step Edit, ratchets), MIDI note out, envelope extras (Delay, Hold,
Vel Amt, KB Track, Reset, Loop), Para 2 / Para 3 keyboard modes with the
Oscillator Tune page. Bank B (boot) is never changed.

| Path | What |
|---|---|
| `patch/arp.asm` | arpeggiator engine, Edit dispatcher, boot copy, hooks; memory map in its header |
| `patch/env.asm` | envelope pages and engine (bank D page 5) |
| `patch/seq.asm` | arpeggiator + sequencer pages, playback (direction, ratchets), MIDI out (bank D page 6) |
| `patch/d7.asm` | sequencer recording, step Edit, arp patterns Converge / Diverge / Repeat / Bounce (bank D page 7) |
| `patch/para.asm` | paraphonic modes, Oscillator Tune, Beat Freq |
| `patch/build.py` | assembles all five, checks every patch site, writes `build/bank_{A,C,D}_os40.syx` |
| `tools/` | assembler, Z180 emulator, disassembler cross-check, SysEx codec, dead-code scan |
| `tests/` | emulator tests on the real firmware, plus a random soak |
| `patcher/` | the browser patcher: `make_patcher.py` builds `Voyager_OS_4.0_patcher.html` |
| `orig/` | stock OS 3.6 bank files (input) |

`./run_all.sh` builds, runs every test, scans for dead code and rebuilds the patcher.

Install: send bank A, then C, then D. Never send bank B. To go back, send the stock 3.6 A, C and D.
