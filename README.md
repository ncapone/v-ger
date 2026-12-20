# Minimoog Voyager OS 4.0

An update to the Voyager's OS 3.6 firmware. It adds an arpeggiator, a step sequencer, MIDI note out, extra envelope controls, paraphonic modes and MIDI CC control of every new setting.

> **Not fully tested on hardware.** You can always go back to stock 3.6 (see below).

## Install

1. Send `Install/1_bank_A_OS4.0.syx`
2. Send `Install/2_bank_C_OS4.0.syx`
3. Send `Install/3_bank_D_OS4.0.syx`

**Never send bank B.** When it's done, the main screen reads **"(Prog ROM Ver. 4.0)"**.

**Going back to 3.6:** send the A, C and D files in `Restore_original_3.6/` the same way.

**Patcher:** `Voyager_OS_4.0_patcher.html` builds the same three files from your own OS 3.6 bank A, C and D `.syx` files. It runs in your browser and checks every byte.

## New features

All new pages are added to the **EDIT** menu, after the stock items.

### Arpeggiator
- **On / Off**
- **Mode:** Up, Down, Up&Down, Random, Assign
- **Octave:** 1–3
- **Rate:** shows the Speed (20–240 BPM) while Tempo Sync is Off, and the division (1/1 to 1/64) while it is On
- **Tempo Sync:** follows MIDI clock
- **Latch:** holding EDIT for 2 seconds also toggles it (the LED flashes)
- **Swing** and **Gate** (see below)
- The page scrolls to fit all eight settings.

### Step sequencer
- **Mode:** Off, Rec, Play
- **Rate**, **Tempo Sync**, **Latch**, **Swing**, **Gate**: same as the arpeggiator, with divisions 1/1 to 1/32
- **Rec:** each key you play is a step, up to 16 steps.
  - MASTER adds a rest.
  - EDIT, or playing legato, adds a tie.
  - With a Para mode on, keys held together make a chord step.
- **Play:** the key you hold transposes the sequence.
- A status line on the bottom row shows what the sequencer is doing.
- The sequence is not saved at power-off.

### Swing (arpeggiator and sequencer)
- **0–100 % in 1 % steps.** 50 % is straight and is the default.
- Below 50 % the off-beats come earlier; above 50 % they come later.
- At 0 % only the off-beats play; at 100 % only the on-beats play. The pattern keeps moving through the silent steps.
- **Under MIDI clock:** the time between clock ticks is measured and the off-beats are placed between them. If the incoming clock wobbles, the off-beats jitter slightly with it.
- With the Voyager's own internal MIDI clock switched on, swing is rounded to that clock's ticks.
- Resets to 50 % at power-on.

### Gate length (arpeggiator and sequencer)
- **Off, then 1–100 %** of each step. The default is 50 %.
- When the gate ends, the envelopes go into release.
- **100 %** is legato: no gap between notes and no retrigger. MIDI notes overlap.
- **Off** means no gate at all: the pitch still steps, but there is no envelope and no MIDI note.
- Resets to 50 % at power-on.

### MIDI note out
- Arpeggiator and sequencer notes go out on the Voyager's MIDI out channel when **MIDI Enables > note out** is on.
- The keyboard's own notes are held back while the arpeggiator or sequencer plays.

### Envelope additions (Filter Envelope and Volume Envelope)
- **Delay:** a wait before the attack starts, from 1 ms to 10 s.
- **Hold:** keeps the envelope at its peak before the decay starts, Off or 1 ms to 10 s.
- **Vel Amt:** how much key velocity scales the envelope, 0–100 %.
- **KB Track:** how much higher notes shorten the envelope times, from 0.00:1 to 2.00:1.
- **Reset:** drops the envelope to zero for a moment before each new attack.
- **Loop:** repeats the envelope for as long as the note is held.
- Each envelope has its own six settings.
- **Knob shift:** hold CURSOR and turn Attack, Decay, Sustain or Release to set Delay, Hold, Vel Amt or KB Track.

### Paraphonic keyboard modes
Two new **Keyboard Modes** settings, saved with the preset:
- **Para 2:** Oscillators 1 and 2 play separate notes. Oscillator 3 stays on its own knobs.
- **Para 3:** all three oscillators play separate notes.

Held keys go to the oscillators from lowest to highest. The lowest note keeps glide and pitch bend. Spare oscillators double the lowest note. The envelopes are not retriggered while any key is still held.

### Oscillator Tune page
- **Tuning** of Oscillators 2 and 3 for the paraphonic modes: Oscillator, Point, Coarse and Fine.
- **Beat Freq:** detunes Oscillator 2 or 3 by up to ±3.5 Hz, in any keyboard mode.

## MIDI CC map

The new settings listen on the Voyager's MIDI receive channel.

- **Switch settings** split the 0–127 range into equal bands, one per choice. For an On/Off setting, 0–63 is Off and 64–127 is On.
- **Number settings** spread 0–127 across their whole range.

| CC | Setting | Values |
|---:|---|---|
| 89 | Arp On | Off / On |
| 90 | Arp Mode | Up / Down / Up&Down / Random / Assign |
| 91 | Arp Octave | 1 / 2 / 3 |
| 92 | Rate (Arp + Seq) | Division when synced, otherwise 20–240 BPM |
| 93 | Tempo Sync (Arp + Seq) | Off / On |
| 94 | Arp Latch | Off / On |
| 95 | Arp Swing | 0–100 % |
| 96 | Arp Gate | Off–100 % |
| 97 | Seq Mode | Off / Rec / Play |
| 98 | Seq Latch | Off / On |
| 99 | Seq Swing | 0–100 % |
| 100 | Seq Gate | Off–100 % |
| 101 | VCF Env Delay | 1 ms – 10 s |
| 102 | VCF Env Hold | Off, 1 ms – 10 s |
| 103 | VCF Env Vel Amt | 0–100 % |
| 104 | VCF Env Kbd Track | 0.00:1 – 2.00:1 |
| 105 | VCF Env Loop On | Off / On |
| 106 | VCF Env Reset | Off / On |
| 107 | VCA Env Delay | 1 ms – 10 s |
| 108 | VCA Env Hold | Off, 1 ms – 10 s |
| 109 | VCA Env Vel Amt | 0–100 % |
| 110 | VCA Env Kbd Track | 0.00:1 – 2.00:1 |
| 111 | VCA Env Loop On | Off / On |
| 112 | VCA Env Reset | Off / On |
| 113 | Beat Freq | −3.5 to +3.5 Hz (64 = 0) |

### Notes on the CC map
- **CC 92 and 93 control both the arpeggiator and the sequencer.**
  - Each one follows its own Tempo Sync setting. While synced, the same CC value gives both the same division. The sequencer's shortest division is 1/32, so at the top of the range, where the arpeggiator reaches 1/64, the sequencer stays at 1/32.
  - While not synced, CC 92 sets both Speeds to the same BPM.
- **Beat Freq** applies to the oscillator selected on the Oscillator Tune page.
- **Front panel only:** the Oscillator Tune page's Oscillator, Point, Coarse and Fine settings.
- **CC 98–101 are also the MIDI RPN/NRPN numbers.** A DAW or controller that sends RPN or NRPN messages on the Voyager's channel will move Seq Latch, Seq Swing, Seq Gate and VCF Env Delay. Setting pitch-bend range is a common way this happens.
- **CC 114–121 and 124–127** are ignored, as on the stock firmware. CC 122 and 123 keep their standard MIDI jobs.
- **All stock Voyager CC assignments are unchanged.**

## Source

`source/README.md` describes the code. `source/run_all.sh` rebuilds the firmware and runs the tests.
