Minimoog Voyager OS 4.0 (built on OS 3.6)
NOT FULLY TESTED ON HARDWARE

Install: send 1 (bank A), then 2 (bank C), then 3 (bank D). Never send bank B.
The main screen then reads "(Prog ROM Ver. 4.0)".
To go back: send the files in Restore_original_3.6/ (A, C, D) the same way.

Voyager_OS_4.0_patcher.html builds the same three files from your own
OS 3.6 bank A, C and D .syx files, in the browser, checking every byte.

EDIT menu additions (after the stock items):
  Arpeggiator      On, Mode (Up/Down/Up&Down/Random/Assign), Octave 1-3,
                   Rate, Tempo Sync, Latch, Swing, Gate (the page scrolls).
                   Rate shows the Speed (20-240 BPM) while Tempo Sync is
                   Off, and the division (1/1..1/64) while it is On. Holding
                   EDIT 2 s toggles Latch (LED flashes).
  Step Sequencer   Mode Off/Rec/Play, Rate (Speed in BPM, or 1/1..1/32
                   when synced, as on the Arpeggiator page), Tempo Sync,
                   Latch, Swing, Gate. Status line on the bottom row. Rec: each key is a step (up to 16),
                   MASTER = rest, EDIT = tie, legato = tie; with a Para
                   mode on, keys held together make a chord step. Play: the
                   held key transposes the sequence. Not saved at power-off.
  Filter Envelope, Volume Envelope
                   Delay, Hold, Vel Amt, KB Track, Reset, Loop.
                   Knob shift: hold CURSOR and turn Attack/Decay/Sustain/
                   Release for Delay/Hold/Vel Amt/KB Track.
  Oscillator Tune  Tuning for the paraphonic modes, and Beat Freq
                   (+/-3.5 Hz detune of Osc 2/3).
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

MIDI control (receive channel; CC switch settings split 0-127 into equal
bands, number settings scale 0-127 over their whole range):
  CC  89 Arp On            CC 103 Seq Mode          CC 109 Filter Delay
  CC  90 Arp Mode          CC 104 Seq Rate          CC 110 Filter Hold
  CC  91 Arp Octave        CC 105 Seq Speed         CC 111 Filter Vel Amt
  CC  92 Arp Rate          CC 106 Seq Latch         CC 112 Filter KB Track
  CC  93 Arp Speed         CC 107 Seq Swing         CC 113 Filter Reset
  CC  94 Arp Latch         CC 108 Seq Gate          CC 114 Filter Loop
  CC  95 Arp Swing                                  CC 115 Volume Delay
  CC 102 Arp Gate                                   CC 116 Volume Hold
                                                    CC 117 Volume Vel Amt
  NRPN (CC 99 = 1, CC 98 = n, value on CC 6):       CC 118 Volume KB Track
  1/0 Arp Tempo Sync       1/4 Osc Tune Coarse      CC 119 Volume Reset
  1/1 Seq Tempo Sync       1/5 Osc Tune Fine        CC 127 Volume Loop
  1/2 Osc Tune Oscillator  1/6 Beat Freq
  1/3 Osc Tune Point
  CC 6 / 38 go to the Voyager's own parameter unless NRPN 1/0-1/6 is
  selected; an RPN select (CC 101 / 100) deselects it.

source/README.md describes the code; source/run_all.sh rebuilds and tests it.
