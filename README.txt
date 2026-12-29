Minimoog Voyager OS 4.0 (built on OS 3.6)
NOT FULLY TESTED ON HARDWARE

Install: send 1 (bank A), then 2 (bank C), then 3 (bank D). Never send bank B.
The main screen then reads "(Prog ROM Ver. 4.0)".
To go back: send the files in Restore_original_3.6/ (A, C, D) the same way.

Voyager_OS_4.0_patcher.html builds the same three files from your own
OS 3.6 bank A, C and D .syx files, in the browser, checking every byte.

EDIT menu additions (after the stock items):
  Arpeggiator      On, Mode (Up/Down/Up&Down/Random/Assign/Converge/Diverge/
                   Repeat/Bounce), Octave -2/-1/1/2/3,
                   Rate, Tempo Sync, Latch, Swing, Gate (the page scrolls).
                   Rate shows the Speed (20-240 BPM) while Tempo Sync is
                   Off, and the division (1/1..1/64) while it is On. Holding
                   EDIT 2 s toggles Latch (LED flashes).
  Step Sequencer   Mode Off/Rec/Play/Edit, Rate (Speed in BPM, or 1/1..1/32
                   when synced, as on the Arpeggiator page), Tempo Sync,
                   Latch, Swing, Gate, Direction (Forward/Reverse/PingPong/
                   Random), Length (steps played); EDIT held 2 s while it
                   plays toggles Latch. Status line on the bottom
                   row. Rec: each key is a step (up to 16),
                   MASTER = rest, EDIT = tie, legato = tie; with a Para
                   mode on, keys held together make a chord step. Play: the
                   held key transposes the sequence. Not saved at power-off.
                   Edit (sequencer stopped): 4x4 step grid; CURSOR = Mode /
                   Step / Ratchet; a key replaces the selected step and
                   moves on, MASTER = rest, EDIT = tie on/off; the slot after
                   the last step adds one. Ratchet 1-4 strikes per step.
                   Set Mode to Play or Off before leaving the page.
  Filter Envelope, Volume Envelope
                   Delay, Hold, Vel Amt, KB Track, Reset, Loop.
                   Knob shift: hold CURSOR and turn Attack/Decay/Sustain/
                   Release for Delay/Hold/Vel Amt/KB Track.
  Oscillator Tune  Tuning for the paraphonic modes, Beat Freq
                   (+/-3.5 Hz detune of Osc 2/3), and Osc 1/2/3 Wave:
                   Knob, Saw (WAVE 088), Square (178), Triangle (000)
                   or Pulse (235, about 25 %). A locked
                   wave ignores its knob and MOD1/MOD2 pot mapping; bus
                   modulation to Wave is analog and still applies.
Keyboard Modes:    adds Para 2 (Osc 1+2) and Para 3 (all three).
Swing:            0-100 %, 50 % = straight. Below 50 % the off-beats come
                   earlier, above 50 % later. 0 % plays only the off-beats,
                   100 % only the on-beats; the pattern keeps moving through
                   the silent steps. 1 % steps, also with MIDI clock (the
                   time between clock ticks is measured and off-beats are
                   placed between them). Resets to 50 % at power-on.
                   With the Voyager's own internal MIDI clock switched on,
                   swing is rounded to that clock's ticks.
Gate:             how long each note's gate stays on: Off, 1-100 % of the
                   step, default 50 %. After that the envelopes go into
                   release. 100 % = legato (no gap, no retrigger; MIDI
                   notes overlap). Off = no gate at all: the pitch still
                   steps, no envelope and no MIDI notes. With MIDI clock,
                   gate-offs between clock ticks are placed by the same
                   timer as Swing. Resets to 50 % at power-on.
MIDI note out:     arpeggiator and sequencer notes go out on the MIDI out
                   channel when MIDI Enables > note out is on; the keyboard's
                   own note-ons are held back while they play.

MIDI control (receive channel; switch settings split 0-127 into equal
bands, number settings scale 0-127 over their whole range):
  CC  89 Arp On                      CC 101 VCF Env Delay
  CC  90 Arp Mode                    CC 102 VCF Env Hold
  CC  91 Arp Octave                  CC 103 VCF Env Vel Amt
  CC  92 Rate (Arp + Seq)            CC 104 VCF Env Kbd Track
  CC  93 Tempo Sync (Arp + Seq)      CC 105 VCF Env Loop
  CC  94 Arp Latch                   CC 106 VCF Env Reset
  CC  95 Arp Swing                   CC 107 VCA Env Delay
  CC  96 Arp Gate                    CC 108 VCA Env Hold
  CC  97 Seq Mode                    CC 109 VCA Env Vel Amt
  CC  98 Seq Latch                   CC 110 VCA Env Kbd Track
  CC  99 Seq Swing                   CC 111 VCA Env Loop
  CC 100 Seq Gate                    CC 112 VCA Env Reset
                                     CC 113 Beat Freq
  CC 92 sets the Rate of both the arpeggiator and the sequencer, and CC 93
  switches Tempo Sync for both. Each follows its own Tempo Sync: the division
  while it is on (the same value gives the same division on both; the
  sequencer stops at 1/32), otherwise the Speed (20-240 BPM).
  Beat Freq applies to the oscillator selected on the Oscillator Tune page.
  Oscillator Tune's Oscillator, Point, Coarse and Fine, and the sequencer's
  Direction, Length, Edit mode and ratchets are front-panel only. CC 90
  covers all 9 arp modes; CC 97 covers Off / Rec / Play.
  CC 98-101 are also the MIDI RPN/NRPN select numbers: gear that sends
  RPN/NRPN on this channel will move Seq Latch, Seq Swing, Seq Gate and
  VCF Env Delay. CC 114-127 (except 122, 123) are ignored, as on stock.

source/README.md describes the code; source/run_all.sh rebuilds and tests it.
