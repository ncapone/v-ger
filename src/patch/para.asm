; =====================================================================
;  Paraphonic keyboard modes, Oscillator Tune page.
;
;  Keyboard Modes gets "Para 2" (bits 2+3 of 8192: Osc 1+2, Osc 3 stays on its
;  own knobs) and "Para 3" (bit 2: all three oscillators). Saved with the
;  preset. Held keys are given to the oscillators: lowest -> Osc 1 (keyboard
;  voltage, keeps glide and bend), next -> Osc 2, next -> Osc 3. With more
;  keys than voices, the oldest keys and the newest are kept. Unused
;  oscillators double the lowest note. The gate stays up while any key is
;  held, so the envelopes are not retriggered.
;  Osc 2/3 pitch is set by overriding their Frequency voltages (DAC channels
;  802A/802C) using a per-oscillator tuning (Edit > Oscillator Tune). Wide
;  intervals are split into whole octaves + a remainder of -4..+7 semitones:
;  the remainder goes on the Frequency voltage, the octaves on the
;  oscillator's Octave voltage (0x28F5 DAC units per octave). If that would go
;  past the top of the DAC, the note folds down instead. Beat Freq adds a
;  constant-Hz detune to Osc 2/3 in any keyboard mode.
;
;  Code: second RAM block, copied at boot from C:1C40-1FFF to 9200-95BF.
; =====================================================================
PT_ITEM         EQU 28          ; Edit item index of the tuning page
; The DAC routine is called with D = group select (0x02,0x04,0x08,0x10,0x20)
; and B = 0..7 within the group. Confirmed on hardware: the Osc 2/3 Frequency
; knobs are parameters 802A and 802C = group 0x04, positions 4 and 5.
CH_GRP          EQU 0x04
CH_OSC2         EQU 4           ; parameter 802A (Osc 2 Frequency)
CH_OSC3         EQU 5           ; parameter 802C (Osc 3 Frequency)
KM_DRAW         EQU 0xF4B7      ; original Keyboard Modes handlers (C page 4, CBR 5)
KM_MINUS        EQU 0xF4E1
KM_PLUS         EQU 0xF502
KM_NAMES        EQU 0xFC1E      ; 10-char option names, C page 4

; runtime (inside the 9900-99FF block cleared at boot)
P_ACTIVE        EQU 0x9990      ; 1 = voices assigned since entering the mode
P_OSC2          EQU 0x9992      ; DAC value for Osc 2 Frequency
P_OSC3          EQU 0x9994      ; DAC value for Osc 3 Frequency
P_N             EQU 0x9996      ; 3 assigned notes
P_STEP2         EQU 0x9999      ; DAC units per semitone (signed), Osc 2
P_STEP3         EQU 0x999B      ; ... Osc 3
C_OSC           EQU 0x999D      ; tuning page: 0 = Osc 2, 1 = Osc 3
C_PT            EQU 0x999E      ; tuning page: 0 = unison, 1 = +7 semitones
P_OCT2          EQU 0x99A0      ; octaves added to Osc 2 Octave voltage
P_OCT3          EQU 0x99A1      ; ... Osc 3
BT_CH           EQU 0x99A2      ; beat: DAC channel being sent (4 / 5)
BT_VAL          EQU 0x99A3      ; beat: value in / result out (word)
B_MAGIC         EQU 0x98FD      ; beat settings, kept like the tuning (0xB7 = valid)
B_OSC2          EQU 0x98FE      ; signed, 0.1 Hz units, -35..+35
B_OSC3          EQU 0x98FF
OCT_UNITS       EQU 0x28F5      ; one octave on the Octave voltage (A:71E9 table steps)
CH_OCT_GRP      EQU 0x01        ; plain DAC routine A:5520: E = group, B = 0x80+n
CH_OCT2         EQU 0x85        ; parameter 800C (Osc 2 Octave)
CH_OCT3         EQU 0x86        ; parameter 800E (Osc 3 Octave)

; Wave lock (Oscillator Tune page): a locked oscillator's WAVE voltage is fixed at
; the Saw (088) or Square (178) setting, whatever the knob or MOD1/MOD2 pot
; mapping do. Settings 0 Knob, 1 Saw, 2 Square, 3 Triangle, 4 Pulse (25 %), packed
; in one byte as Osc1 + 5 x Osc2 + 25 x Osc3 (0..124).
; The WAVE knobs are parameters 802E / 8030 / 8032, sent as group 04 position
; 6, group 04 position 7 and group 08 position 0 (voltage loop, A:53AC-53D0).
W_LOCK          EQU 0x98FC      ; kept like the tuning
W_LOCKN         EQU 0x98FB      ; W_LOCK XOR 0xA5 (else: Knob for all three)
W_SAW           EQU 0x5880      ; WAVE 088 on the parameter display (high byte)
W_SQR           EQU 0xB280      ; WAVE 178
W_TRI           EQU 0x0000      ; WAVE 000
W_P25           EQU 0xEB80      ; WAVE 235 (between the Model D's 35 % at 220 and 15 % at 250)

; tuning (kept outside the cleared block; survives power-off only if RAM is battery-backed)
CAL_MAGIC       EQU 0x98F0
CAL_BASE        EQU 0x98F2      ; Osc2 unison, Osc2 +7, Osc3 unison, Osc3 +7 (words)
CAL_SUM         EQU 0x98FA
CAL_DEF_U       EQU 0x8000      ; uncalibrated defaults: knob centre = unison,
CAL_DEF_7       EQU 0xFFFF      ; full clockwise = +7 semitones

        ORG 0x5520
        JP p_oct                        ; was XOR A / OUT (0x86),A

        ORG 0x9200
; ---------------------------------------------------------------------
; Reached from arp_note when the arpeggiator is Off (replaces its tail).
; ---------------------------------------------------------------------
para_check:
        BIT 2,(IX+2)
        JP NZ,para_note
        XOR A
        LD (P_ACTIVE),A
        BIT 1,(IX+2)                    ; original keyboard-mode dispatch
        JP NZ,FW_LASTNOTE
        JP FW_KEYMODE_ALT

para_note:
        LD A,(V_LATCH)                  ; scan held keys with latch forced off
        PUSH AF
        XOR A
        LD (V_LATCH),A
        CALL arp_scan
        POP AF
        LD (V_LATCH),A
        LD A,(V_CNT)
        OR A
        JP Z,gate_off                   ; all keys up: release, keep last pitches
        BIT 3,(IX+2)
        JR Z,pn_3v
        CP 3                            ; Para 2 Osc: 3+ keys -> oldest + newest
        JR NC,pn2_many
        JR pn_few
pn_3v:  CP 4
        JR NC,pn_many
pn_few:
        LD B,A                          ; 1..3 keys: the lowest ones, ascending
        LD C,A
        LD HL,V_SORTED
        LD DE,P_N
pn_cp:  LD A,(HL)
        LD (DE),A
        INC HL
        INC DE
        DJNZ pn_cp
        LD A,C
        JR pn_have
pn2_many:
        LD HL,V_ORDER
        LD A,(HL)
        LD (P_N),A
        LD A,(V_OCNT)
        DEC A
        ADD A,L
        LD L,A
        LD A,(HL)
        LD (P_N+1),A
        LD HL,P_N
        CALL sort2
        LD A,2
        JR pn_have
pn_many:                                ; oldest two + newest, then sort
        LD HL,V_ORDER
        LD A,(HL)
        LD (P_N),A
        INC HL
        LD A,(HL)
        LD (P_N+1),A
        LD A,(V_OCNT)
        DEC A
        LD HL,V_ORDER
        ADD A,L
        LD L,A
        LD A,(HL)
        LD (P_N+2),A
        LD HL,P_N
        CALL sort2
        INC HL
        CALL sort2
        DEC HL
        CALL sort2
        LD A,3
pn_have:
        ; A = voices (1..3). Osc 2 interval
        LD B,A
        LD C,0
        CP 2
        JR C,pn_i2
        LD A,(P_N+1)
        LD HL,P_N
        SUB (HL)
        LD C,A
pn_i2:  LD A,C
        PUSH BC
        LD HL,CAL_BASE
        LD DE,(P_STEP2)
        CALL cal_value
        LD (P_OSC2),HL
        LD A,C
        LD (P_OCT2),A
        POP BC
        ; Osc 3 interval
        LD C,0
        LD A,B
        CP 3
        JR C,pn_i3
        LD A,(P_N+2)
        LD HL,P_N
        SUB (HL)
        LD C,A
pn_i3:  LD A,C
        LD HL,CAL_BASE+4
        LD DE,(P_STEP3)
        CALL cal_value
        LD (P_OSC3),HL
        LD A,C
        LD (P_OCT3),A
        LD A,1
        LD (P_ACTIVE),A
        LD A,(P_N)
        JP play                         ; Osc 1: pitch, velocity, gate (stays up: no retrigger)

; sort2: order the bytes at (HL) and (HL+1) ascending. Preserves HL.
sort2:  LD A,(HL)
        INC HL
        CP (HL)
        JR C,s2_ok
        JR Z,s2_ok
        LD B,(HL)
        LD (HL),A
        DEC HL
        LD (HL),B
        RET
s2_ok:  DEC HL
        RET

; cal_value: A = interval (0..127), HL -> unison word, DE = step.
; Splits the interval into C octaves + a remainder of -4..+7 and returns
; HL = unison + remainder*step (Frequency voltage), C = octaves.
cal_value:
        LD C,0
cv_fold:
        CP 8
        JR C,cv_ok
        INC C
        SUB 12                          ; >= 8: one octave up on the Octave voltage
        BIT 7,A
        JR NZ,cv_ok
        JR cv_fold
cv_ok:  PUSH BC
        CALL cv_val
        POP BC
        RET
cv_val: LD C,(HL)
        INC HL
        LD H,(HL)
        LD L,C                          ; HL = unison value
        OR A
        RET Z
        BIT 7,A
        JR NZ,cv_neg
        LD B,A
cv_add: ADD HL,DE
        DJNZ cv_add
        RET
cv_neg: NEG
        LD B,A
cv_sub: OR A
        SBC HL,DE
        DJNZ cv_sub
        RET

; ---------------------------------------------------------------------
; DAC hook (replaces XOR A / OUT (0x86),A at A:55E5). B = channel, HL = value.
; While paraphonic voices play, Osc 2/3 Frequency = chord value + (knob - centre):
; a centred knob plays the tuned interval, turning it detunes as usual.
; ---------------------------------------------------------------------
p_dac:
        LD A,D
        CP CH_GRP
        JP NZ,pd_x                      ; not the oscillator group
        LD A,B
        CP CH_OSC2
        JR Z,pd_osc
        CP CH_OSC3
        JP NZ,pd_x
pd_osc: CALL pt_page
        JR Z,pd_para
        LD A,(C_OSC)                    ; tuning page: play the edited value
        OR A
        LD A,CH_OSC2
        JR Z,pd_c
        LD A,CH_OSC3
pd_c:   CP B
        JR NZ,pd_bt
        PUSH DE
        CALL pt_ptr
        LD E,(HL)
        INC HL
        LD D,(HL)
        EX DE,HL
        POP DE
        JR pd_bt
pd_para:
        LD A,(P_ACTIVE)
        OR A
        JR Z,pd_bt
        BIT 2,(IX+2)
        JR Z,pd_bt
        LD A,(V_ON)
        OR A
        JR NZ,pd_bt                     ; arpeggiator wins
        LD A,B
        CP CH_OSC2
        JR NZ,pd_3
        PUSH DE
        LD DE,(P_OSC2)
        JR pd_add
pd_3:   BIT 3,(IX+2)                    ; Para 2 Osc: Osc 3 stays on its knob
        JR NZ,pd_bt
        PUSH DE
        LD DE,(P_OSC3)
pd_add: ; the Frequency knob still tunes: add (knob - centre) to the chord value
        LD A,H
        XOR 0x80
        LD H,A
        ADD HL,DE
        JR C,pd_cy
        RLA
        JR NC,pd_ok
        LD HL,0x0000
        JR pd_ok
pd_cy:  RLA
        JR C,pd_ok
        LD HL,0xFFFF
pd_ok:  POP DE
pd_bt:  ; Beat Freq (any keyboard mode; on the tuning page only on its Beat row)
        LD A,B
        CP CH_OSC2
        LD A,(B_OSC2)
        JR Z,pb_1
        LD A,(B_OSC3)
pb_1:   OR A
        JP Z,pd_x
        CALL pt_page
        JR Z,pb_go
        LD A,(IX+0x34)
        CP 4
        JP NZ,pd_x
pb_go:  LD (BT_VAL),HL
        LD A,B
        LD (BT_CH),A
        PUSH BC
        PUSH DE
        LD HL,beat_calc
        CALL call_d
        POP DE
        POP BC
        LD HL,(BT_VAL)
pd_x:   JP e_dac                        ; envelope overrides, then the DAC

; pt_page: NZ while the tuning page is on screen
pt_page:
        BIT 1,(IX-0x57)
        JR NZ,pp_no
        BIT 1,(IX-0x69)
        JR Z,pp_no
        LD A,(EDIT_INDEX)
        CP PT_ITEM
        JR NZ,pp_no
        OR 1
        RET
pp_no:  XOR A
        RET

; pt_ptr: HL -> tuning word being edited (CAL_BASE + 4*osc + 2*point)
pt_ptr: LD A,(C_OSC)
        ADD A,A
        LD L,A
        LD A,(C_PT)
        ADD A,L
        ADD A,A
        LD HL,CAL_BASE
        ADD A,L
        LD L,A
        RET

; ---------------------------------------------------------------------
; Tuning storage
; ---------------------------------------------------------------------
cal_init:                               ; at boot: keep a valid tuning, else defaults
        LD A,(B_MAGIC)                  ; beat settings: keep, or start at 0 Hz
        CP 0xB7
        JR Z,ci_b
        LD A,0xB7
        LD (B_MAGIC),A
        XOR A
        LD (B_OSC2),A
        LD (B_OSC3),A
ci_b:   LD A,(CAL_MAGIC)
        CP 0x5A
        JR NZ,ci_def
        CALL cal_sum
        LD HL,CAL_SUM
        CP (HL)
        JR Z,cal_steps
ci_def: LD HL,CAL_DEF_U
        LD (CAL_BASE),HL
        LD (CAL_BASE+4),HL
        LD HL,CAL_DEF_7
        LD (CAL_BASE+2),HL
        LD (CAL_BASE+6),HL
cal_save:
        LD A,0x5A
        LD (CAL_MAGIC),A
        CALL cal_sum
        LD (CAL_SUM),A
cal_steps:                              ; step = (plus7 - unison) / 7, signed
        LD HL,(CAL_BASE+2)
        LD DE,(CAL_BASE)
        CALL step7
        LD (P_STEP2),HL
        LD HL,(CAL_BASE+6)
        LD DE,(CAL_BASE+4)
        CALL step7
        LD (P_STEP3),HL
        RET

cal_sum:                                ; A = sum of the 8 tuning bytes + 0x5A
        LD HL,CAL_BASE
        LD B,8
        LD A,0x5A
cs_lp:  ADD A,(HL)
        INC HL
        DJNZ cs_lp
        RET

step7:  OR A                            ; HL = (HL - DE) / 7, signed
        SBC HL,DE
        BIT 7,H
        JR Z,div7
        CALL neg_hl
        CALL div7
neg_hl: LD A,L
        CPL
        LD L,A
        LD A,H
        CPL
        LD H,A
        INC HL
        RET
div7:   LD C,7                          ; HL = HL / 7 (unsigned)
        LD B,16
        XOR A
d7_lp:  ADD HL,HL
        RLA
        CP C
        JR C,d7_sk
        SUB C
        INC L
d7_sk:  DJNZ d7_lp
        RET

; ---------------------------------------------------------------------
; Keyboard Modes item: wrap the original handlers, add "Paraphonic"
; ---------------------------------------------------------------------
km_enter:
        CALL KM_DRAW
        BIT 2,(IX+2)
        RET Z
        CALL km_name
        LD C,0x1B
        RST 0x30
        RET

; order: ... 1 Key only, Para 2 (bits 2+3), Para 3 (bit 2)
km_minus:
        BIT 2,(IX+2)
        JP Z,KM_MINUS
        BIT 3,(IX+2)
        JR NZ,km_m1
        SET 3,(IX+2)                    ; Para 3 -> Para 2
        JR km_changed
km_m1:  RES 2,(IX+2)                    ; Para 2 -> 1 Key only
        RES 3,(IX+2)
        JR km_changed
km_plus:
        BIT 2,(IX+2)
        JR Z,km_p1
        BIT 3,(IX+2)
        JP Z,FW_DISPTIMEOUT             ; Para 3 is the last option
        RES 3,(IX+2)                    ; Para 2 -> Para 3
        JR km_changed
km_p1:  LD A,(IX+2)
        AND 3
        CP 3
        JP NZ,KM_PLUS
        SET 2,(IX+2)                    ; 1 Key only -> Para 2
        SET 3,(IX+2)
km_changed:
        SET 7,(IX-0x68)                 ; re-run the note routine in the new mode
        BIT 2,(IX+2)
        JR Z,km_std
        CALL km_name
        JR km_pr
km_std: LD A,(IX+2)
        AND 3
        LD E,A
        LD D,10
        MLT DE
        LD HL,KM_NAMES
        ADD HL,DE
km_pr:  LD C,0x1B
        RST 0x30
        JP FW_DISPTIMEOUT
km_name:
        LD HL,s_para2
        BIT 3,(IX+2)
        RET NZ
        LD HL,s_para3
        RET

s_para2: DB "Para 2    "^                ; padded to the 10-character field
s_para3: DB "Para 3    "^

para_end:
        ASSERT para_end <= 0x95C0

; (placed in the spare end of the service block, 9880-98DF, also copied at boot)
        ORG 0x9880
; ---------------------------------------------------------------------
; Octave-voltage hook (replaces XOR A / OUT (0x86),A at A:5520).
; E = group, B = 0x80+n, HL = value. Adds P_OCT2/P_OCT3 octaves to the
; Osc 2/3 Octave voltages while paraphonic voices are assigned.
; ---------------------------------------------------------------------
p_oct:  LD A,E
        CP CH_OCT_GRP
        JR NZ,po_x
        LD A,B
        CP CH_OCT2
        JR Z,po_2
        CP CH_OCT3
        JR NZ,po_x
        BIT 3,(IX+2)                    ; Para 2 Osc: Osc 3 octave untouched
        JR NZ,po_x
        LD A,(P_OCT3)
        JR po_go
po_2:   LD A,(P_OCT2)
po_go:  OR A
        JR Z,po_x
        PUSH BC
        LD C,A
        CALL p_on                       ; paraphonic in charge of Osc 2/3?
        JR Z,po_pop
        PUSH DE
        LD DE,OCT_UNITS
po_lp:  ADD HL,DE
        JR C,po_top
        DEC C
        JR NZ,po_lp
        JR po_dn
po_top: OR A
        SBC HL,DE                       ; no room: stay at the last octave that fits
po_dn:  POP DE
po_pop: POP BC
po_x:   XOR A
        OUT (0x86),A
        JP 0x5523

; p_on: NZ when paraphonic voices drive Osc 2/3 (not on the tuning page,
; not while the arpeggiator is on). Uses A only.
p_on:   CALL pt_page
        JR NZ,pon_no
        LD A,(P_ACTIVE)
        OR A
        RET Z
        BIT 2,(IX+2)
        JR Z,pon_no
        LD A,(V_ON)
        OR A
        JR NZ,pon_no
        OR 1
        RET
pon_no: XOR A
        RET

p_oct_end:
        ASSERT p_oct_end <= 0x98D8
        ORG 0x98D8                      ; ratchet variables (arp.asm: V_RSUB..), zero at boot
        DS 8,0

; =====================================================================
;  Bank D page 5 (F000 window, CBR 14): Oscillator Tune page + Beat Freq
; =====================================================================
        ORG 0xF880
; ---------------------------------------------------------------------
; beat_calc: BT_CH = 4 (Osc 2) / 5 (Osc 3), BT_VAL = Frequency value in,
;   result out. Detunes the oscillator by B_OSCn x 0.1 Hz at its pitch:
;     offset = step * beat * T[n] / 65536,  T[n] = 1.73123 / f(n) * 65536
;   (12*log2(1+df/f) ~ 17.3123*df/f semitones; step = units per semitone)
;   n = keyboard note + 12 * the oscillator's octave + its interval.
; ---------------------------------------------------------------------
beat_calc:
        LD A,(BT_CH)
        SUB 4
        LD C,A                          ; C = 0 Osc 2, 1 Osc 3
        CALL bc_int                     ; A = interval (signed semitones)
        LD D,A
        LD HL,(0x800C)
        LD A,C
        OR A
        JR Z,bt_1
        LD HL,(0x800E)
bt_1:   PUSH BC
        PUSH DE
        CALL bc_oct                     ; E = octaves (signed)
        LD A,E
        POP DE
        POP BC
        LD E,A                          ; A = 12*oct + interval
        ADD A,A
        ADD A,E
        ADD A,A
        ADD A,A
        ADD A,D
        LD E,A                          ; HL = note + that, clamped 0..127
        LD D,0
        BIT 7,A
        JR Z,bt_2
        DEC D
bt_2:   LD A,(0x805D)
        SRL A
        LD L,A
        LD H,0
        ADD HL,DE
        BIT 7,H
        JR Z,bt_3
        LD HL,0
bt_3:   LD A,H
        OR A
        JR NZ,bt_4
        LD A,L
        CP 128
        JR C,bt_5
bt_4:   LD A,127
bt_5:   ADD A,A                         ; DE = T[n]
        LD L,A
        LD H,0
        LD DE,t_beat
        ADD HL,DE
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD HL,(P_STEP2)                 ; |step|, sign in B
        LD A,C
        OR A
        JR Z,bt_6
        LD HL,(P_STEP3)
bt_6:   LD B,0
        BIT 7,H
        JR Z,bt_7
        CALL bc_neghl
        INC B
bt_7:   CALL bc_mulhi                   ; HL = |step| * T >> 16
        LD A,H
        CP 8
        JR C,bt_8
        LD HL,0x07FF
bt_8:   LD A,C                          ; |beat|, sign into B
        OR A
        LD A,(B_OSC2)
        JR Z,bt_9
        LD A,(B_OSC3)
bt_9:   BIT 7,A
        JR Z,bt_10
        NEG
        INC B
bt_10:  LD E,A                          ; DE = HL * |beat|
        LD D,L
        LD C,H
        MLT DE
        LD H,C
        LD L,A
        MLT HL
        LD A,L
        ADD A,D
        LD D,A
        LD HL,(BT_VAL)                  ; apply, clamped
        BIT 0,B
        JR NZ,bt_sub
        ADD HL,DE
        JR NC,bt_st
        LD HL,0xFFFF
        JR bt_st
bt_sub: OR A
        SBC HL,DE
        JR NC,bt_st
        LD HL,0
bt_st:  LD (BT_VAL),HL
        RET

; bc_oct: HL = octave word -> E = round((HL - 0x8000) / 0x28F5)
bc_oct: LD E,0
bo_up:  PUSH HL
        LD BC,0x947A                    ; 0x8000 + half an octave
        OR A
        SBC HL,BC
        POP HL
        JR C,bo_dn
        LD BC,0x28F5
        OR A
        SBC HL,BC
        INC E
        JR bo_up
bo_dn:  PUSH HL
        LD BC,0x6B86                    ; 0x8000 - half an octave
        OR A
        SBC HL,BC
        POP HL
        RET NC
        LD BC,0x28F5
        ADD HL,BC
        DEC E
        JR bo_dn

; bc_int: C = oscillator -> A = its interval above the keyboard note
bc_int: CALL pt_page
        JR Z,bi_para
        LD A,(C_OSC)                    ; tuning page: the oscillator being tuned
        CP C
        JR NZ,bi_knob
        LD A,(C_PT)
        OR A
        RET Z
        LD A,7
        RET
bi_para:
        LD A,(P_ACTIVE)
        OR A
        JR Z,bi_knob
        BIT 2,(IX+2)
        JR Z,bi_knob
        LD A,(V_ON)
        OR A
        JR NZ,bi_knob
        LD A,C
        OR A
        JR Z,bi_p
        BIT 3,(IX+2)
        JR NZ,bi_knob                   ; Para 2 Osc: Osc 3 on its knob
bi_p:   LD HL,P_N+1
        LD A,L
        ADD A,C
        LD L,A
        LD A,(HL)
        LD HL,P_N
        SUB (HL)
        RET
bi_knob:                                ; round((value - unison) / step)
        PUSH BC
        LD HL,CAL_BASE
        LD A,C
        ADD A,A
        ADD A,A
        ADD A,L
        LD L,A
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD HL,(BT_VAL)
        LD B,0
        OR A
        SBC HL,DE
        JR NC,bk_1
        CALL bc_neghl
        INC B
bk_1:   PUSH HL
        LD HL,(P_STEP2)
        LD A,C
        OR A
        JR Z,bk_2
        LD HL,(P_STEP3)
bk_2:   BIT 7,H
        JR Z,bk_3
        CALL bc_neghl
        INC B
bk_3:   EX DE,HL                        ; DE = |step|
        POP HL
        XOR A
        OR D
        OR E
        JR Z,bk_x                       ; no step: 0
        PUSH DE
        SRL D
        RR E
        ADD HL,DE                       ; + step/2: rounds
        POP DE
        LD A,0xFF
bk_l:   INC A
        OR A
        SBC HL,DE
        JR C,bk_d
        CP 48
        JR C,bk_l
bk_d:   BIT 0,B
        JR Z,bk_x
        NEG
bk_x:   POP BC
        RET

bc_neghl:
        LD A,L
        CPL
        LD L,A
        LD A,H
        CPL
        LD H,A
        INC HL
        RET

; bc_mulhi: HL = (HL * DE) >> 16, unsigned. Keeps BC.
bc_mulhi:
        PUSH BC
        LD B,H
        LD C,L
        LD H,B
        LD L,D
        MLT HL                          ; ah*bh
        PUSH HL
        LD H,C
        LD L,E
        MLT HL                          ; al*bl
        LD A,H
        LD H,B
        LD L,E
        MLT HL                          ; ah*bl
        ADD A,L
        LD L,A
        JR NC,mh_1
        INC H
mh_1:   PUSH HL
        LD H,C
        LD L,D
        MLT HL                          ; al*bh
        POP DE
        ADD HL,DE                       ; middle sum, 17 bits
        LD A,0
        ADC A,0
        LD E,H
        LD D,A                          ; middle >> 8
        POP HL
        ADD HL,DE
        POP BC
        RET

t_beat:
        DW 13877,13098,12363,11669,11014,10396,9813,9262,8742,8251,7788,7351,6939,6549,6182,5835
        DW 5507,5198,4906,4631,4371,4126,3894,3676,3469,3275,3091,2917,2754,2599,2453,2315
        DW 2186,2063,1947,1838,1735,1637,1545,1459,1377,1300,1227,1158,1093,1031,974,919
        DW 867,819,773,729,688,650,613,579,546,516,487,459,434,409,386,365
        DW 344,325,307,289,273,258,243,230,217,205,193,182,172,162,153,145
        DW 137,129,122,115,108,102,97,91,86,81,77,72,68,64,61,57
        DW 54,51,48,46,43,41,38,36,34,32,30,29,27,26,24,23
        DW 22,20,19,18,17,16,15,14,14,13,12,11,11,10,10,9

; =====================================================================
;  Edit item "Oscillator Tune" (item 27)
;  Fields (IX+0x34): 0 Oscillator, 1 Point, 2 Coarse, 3 Fine, 4 Beat Freq,
;  5-7 Osc 1-3 Wave (Knob / Saw / Square / Triangle / Pulse). Rows 1-7 show 7 of them, scrolled
;  so the cursor is visible.
; =====================================================================
pt_enter:
        SET 0,(IX+0x2e)
        LD (IX+0x34),0
        JP pt_draw
pt_exit:
        JP FW_EDITLIST
pt_cursor:
        LD A,(IX+0x34)
        INC A
        CP 8
        JR C,pc_ok
        XOR A
pc_ok:  LD (IX+0x34),A
        JP pt_draw
pt_minus:
        LD B,0xFF
        JR pt_change
pt_plus:
        LD B,1
pt_change:
        LD A,(IX+0x34)
        OR A
        JR Z,pg_osc
        DEC A
        JR Z,pg_pt
        CP 3
        JR Z,pg_beat
        JR NC,pg_wave
        DEC A                           ; Z: coarse (high byte), else fine (low byte)
        PUSH AF
        CALL pt_ptr
        POP AF
        JR NZ,pg_byte
        INC HL
pg_byte:
        LD A,(HL)
        ADD A,B
        LD C,A
        LD A,B
        INC A
        JR Z,pg_dn
        LD A,C
        OR A
        JR Z,pg_done
        JR pg_st
pg_dn:  LD A,C
        INC A
        JR Z,pg_done
pg_st:  LD (HL),C
        CALL cal_save
        JR pg_done
pg_beat:                                ; -3.5 .. +3.5 Hz in 0.1 Hz
        LD HL,B_OSC2
        LD A,(C_OSC)
        OR A
        JR Z,pb_o
        INC HL
pb_o:   LD A,(HL)
        ADD A,B
        CP 36
        JR Z,pg_done
        CP 0xDC                         ; -35 - 1
        JR Z,pg_done
        LD (HL),A
        JR pg_done
pg_wave:                                ; Osc 1-3 Wave: Knob .. Pulse
        SUB 4
        LD D,A                          ; D = oscillator 0..2
        LD A,(W_LOCK)
        CALL w_get
        ADD A,B
        CP 5
        JR NC,pg_done
        LD C,1                          ; C = its weight: 1, 5, 25
        INC D
        JR pw_c
pw_w:   LD A,C
        ADD A,A
        ADD A,A
        ADD A,C
        LD C,A
pw_c:   DEC D
        JR NZ,pw_w
        LD HL,W_LOCK
        LD A,(HL)
        BIT 7,B
        JR NZ,pw_dn
        ADD A,C
        JR pw_st
pw_dn:  SUB C
pw_st:  LD (HL),A
        XOR 0xA5
        LD (W_LOCKN),A
        JR pg_done
pg_osc: LD HL,C_OSC
        JR pg_01
pg_pt:  LD HL,C_PT
pg_01:  LD A,B
        INC A
        JR Z,pg_0
        LD A,1
pg_0:   LD (HL),A
pg_done:
        CALL FW_DISPTIMEOUT
pt_draw:
        LD HL,pt_s_title
        LD BC,0x0080
        RST FW_PRINTSTR
        LD A,(IX+0x34)                  ; rows 1-7 show 7 of the 8 fields
        SUB 6
        JR NC,ptd_t
        XOR A
ptd_t:  LD E,A                          ; E = field, B = row
        LD B,1
ptd_lp: PUSH BC
        PUSH DE
        LD HL,pt_s_blank                ; clear the row (the page scrolls)
        LD C,2
        RST FW_PRINTSTR
        POP DE
        POP BC
        PUSH BC
        PUSH DE
        LD HL,pt_s_labels
        LD A,E
        CALL pt_str
        LD C,2
        RST FW_PRINTSTR
        POP DE
        POP BC
        PUSH BC
        PUSH DE
        LD C,74                         ; values x=74 (up to 8 wide)
        CALL pt_val
        POP DE
        POP BC
        INC E
        INC B
        LD A,B
        CP 8
        JR NZ,ptd_lp
        RET

; pt_str: HL -> entry A of a list of ^-terminated strings
pt_str: OR A
        RET Z
ps_lp:  BIT 7,(HL)
        INC HL
        JR Z,ps_lp
        DEC A
        JR NZ,ps_lp
        RET

; pt_val: value of field E at row B, x C (inverse when it is the cursor field)
pt_val: LD A,E
        OR A
        JR NZ,pv1
        LD A,(C_OSC)
        LD HL,pt_s_o2
        OR A
        JP Z,pt_hl
        LD HL,pt_s_o3
        JP pt_hl
pv1:    DEC A
        JR NZ,pv2
        LD A,(C_PT)
        LD HL,pt_s_uni
        OR A
        JR Z,pt_hl
        LD HL,pt_s_p7
        JR pt_hl
pv2:    DEC A
        JR NZ,pv3
        CALL pt_ptr                     ; Coarse: high byte
        INC HL
        LD A,(HL)
        JR pt_hl_num
pv3:    DEC A
        JR NZ,pv4
        CALL pt_ptr                     ; Fine: low byte
        LD A,(HL)
        JR pt_hl_num
pv4:    DEC A
        JR NZ,pv5
        PUSH BC                         ; Beat Freq: "+1.5Hz  "
        LD HL,B_OSC2
        LD A,(C_OSC)
        OR A
        JR Z,pd3
        INC HL
pd3:    LD A,(HL)
        PUSH IY
        LD IY,E_BUF
        LD (IY+0),0x2B                  ; "+"
        BIT 7,A
        JR Z,pd4
        NEG
        LD (IY+0),0x2D                  ; "-"
pd4:    OR A
        JR NZ,pd5
        LD (IY+0),0x20                  ; 0.0 Hz: no sign
pd5:    LD B,0x30
pd6:    SUB 10
        JR C,pd7
        INC B
        JR pd6
pd7:    ADD A,10+0x30
        LD (IY+1),B
        LD (IY+2),0x2E
        LD (IY+3),A
        LD (IY+4),0x48                  ; "Hz"
        LD (IY+5),0x7A
        LD (IY+6),0x20
        LD (IY+7),0xA0
        POP IY
        POP BC
        LD HL,E_BUF
        JR pt_hl
pv5:    DEC A                           ; Osc 1-3 Wave
        LD D,A
        LD A,(W_LOCK)
        CALL w_get
        LD HL,pt_s_waves
        CALL pt_str
pt_hl:  LD A,(IX+0x34)
        CP E
        JR NZ,ph_n
        SET 7,C
ph_n:   RST FW_PRINTSTR
        RET
pt_hl_num:
        PUSH AF
        LD A,(IX+0x34)
        CP E
        JR NZ,pn_n
        SET 7,C
pn_n:   POP AF
        JP FW_PRINTNUM

pt_s_title:  DB " EDIT Oscillator Tune"^
pt_s_labels: DB "Oscillator"^
             DB "Point"^
             DB "Coarse"^
             DB "Fine"^
             DB "Beat Freq"^
             DB "Osc 1 Wave"^
             DB "Osc 2 Wave"^
             DB "Osc 3 Wave"^
pt_s_waves:  DB "Knob    "^
             DB "Saw     "^
             DB "Square  "^
             DB "Triangle"^
             DB "Pulse   "^
pt_s_blank:  DB "                    "^
pt_s_o2:     DB "Osc 2  "^
pt_s_o3:     DB "Osc 3  "^
pt_s_uni:    DB "Unison "^
pt_s_p7:     DB "+7 semi"^

para_d_end:
        ASSERT para_d_end <= 0x10000

; =====================================================================
;  Swing with MIDI sync (interrupt context): placed in the free end of the
;  paraphonic RAM block (copied at boot with it).
; =====================================================================
        ORG 0x9500
; sched: if the next event falls before the next F8, when to fire it
sched:  XOR A
        LD (V_DUEE),A
        LD A,(V_FINE)
        CP 2
        RET NZ
        PUSH HL
        PUSH DE
        PUSH BC
        LD DE,(V_NREAL)
        LD A,D
        OR E
        JR Z,sc_x                       ; tempo not measured yet
        LD HL,(V_SLEN)
        LD A,(V_GDONE)
        OR A
        JR NZ,sc_e
        LD BC,(V_GOFF)
        LD A,B
        AND C
        INC A
        JR Z,sc_e                       ; no gate-off pending (legato)
        LD H,B
        LD L,C
sc_e:   LD BC,(V_POS)
        OR A
        SBC HL,BC                       ; subticks to the event
        LD A,H
        OR A
        JR NZ,sc_x
        LD A,(V_TPOS)
        ADD A,L
        CP 32
        JR NC,sc_x                      ; at or after the next F8
        LD B,L                          ; B = offset from V_POS
        LD C,A                          ; C = subticks into this F8 period
        LD HL,16                        ; HL = (C * NREAL + 16) / 32, rounded
sc_m:   ADD HL,DE
        DEC C
        JR NZ,sc_m
        LD A,5
sc_sh:  SRL H
        RR L
        DEC A
        JR NZ,sc_sh
        LD (V_DUET),HL
        LD A,B
        LD (V_DUEE),A
sc_x:   POP BC
        POP DE
        POP HL
        RET

; rt_tick: 3.9 kHz timer (MIDI sync with swing)
rt_tick:
        PUSH HL
        LD HL,(V_RCNT)
        INC HL
        LD A,H
        OR L
        JR Z,rt_x                       ; saturate
        LD (V_RCNT),HL
        LD A,(V_DUEE)
        OR A
        JR Z,rt_x
        PUSH DE
        LD DE,(V_DUET)
        OR A
        SBC HL,DE
        POP DE
        JR C,rt_x
        LD A,(V_DUEE)                   ; event due: move to it
        PUSH AF
        CALL adv
        POP AF
        LD HL,V_TPOS
        ADD A,(HL)
        LD (HL),A
        POP HL
        JP sched
rt_x:   POP HL
        RET

sw_end:
        ASSERT sw_end <= 0x95C0
