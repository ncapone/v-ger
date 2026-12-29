; =====================================================================
;  Minimoog Voyager OS 4.0 (built on OS 3.6)  --  arpeggiator engine,
;  Edit dispatcher, boot hooks. Assembled with env.asm, seq.asm and para.asm
;  by build.py (tools/z80asm.py), which checks every patch site.
;
;  Where things live:
;    bank A patch sites            hooks into the firmware (EXPECT_A in build.py)
;    A:7AB0..                      Edit tables + boot copy (bank A free space)
;    9A00-9FFF  (RAM, C:2A00)      arp engine + sequencer/MIDI RAM side
;    9600-98DF  (RAM, C:3D00)      service poll, envelope RAM hooks, Para 2 octave
;    9200-95BF  (RAM, C:1C40)      paraphonic engine
;    9900-99FF  (RAM)              variables, cleared at boot
;    9180-91FF  (RAM)              sequencer steps and settings
;    bank D page 5 (CBR 14)        envelope pages + engine, Oscillator Tune page
;    bank D page 6 (CBR 15)        arpeggiator + sequencer pages, playback, MIDI out
;    bank D page 7 (CBR 16)        sequencer recording + step Edit, new arp patterns
;    C:0864                        Edit menu name table (relocated)
;    A:7DEB                        "4.0" in the main-screen version string
; =====================================================================

; ---------------- firmware addresses (bank A / RAM code) ------------
CC_TABLE        EQU 0x9077      ; firmware: CC number -> handler (RAM copy of C:28E5)
CC_N            EQU 25
CC_PEND         EQU 0x9770      ; 25 values waiting for cc_run (0xFF = none)
CC_FLAG         EQU CC_PEND+CC_N ; something is waiting
FW_RET_525A     EQU 0x525A      ; original call at A:0138
FW_KEYMODE_ALT  EQU 0x050E      ; original continuation after BIT 1,(IX+2)
FW_LASTNOTE     EQU 0x06E9      ; last-note priority path
FW_KBDMOD       EQU 0x8401      ; keyboard-as-mod-source update (A=0x26, H=pitch)
FW_DISPTIMEOUT  EQU 0x2C12      ; restart display timeout (preserves A)
FW_EDITLIST     EQU 0x2DE8      ; redraw Edit list (exit an item)
FW_PRINTNUM     EQU 0x23AF      ; print A (0-255) at B=row, C=x
FW_PRINTSTR     EQU 0x20        ; RST 20: print string at HL, B=row, C=x (bit7=inverse)
FW_PRT1_CONT    EQU 0x6CC9      ; PRT1 ISR after prescaler hit zero
FW_ISR_EXIT     EQU 0x6D1C      ; EX AF,AF' / EI / RETI
FW_RT_F8_CONT   EQU 0x5891      ; MIDI F8 handler body
FW_RT_OTHER     EQU 0x58C5      ; MIDI realtime: non-F8 statuses (expects A)
FW_INTCLK_SET   EQU 0x41B9      ; apply internal MIDI clock BPM from 81E6
BPM_TABLE       EQU 0xFD00      ; PRT1 reload per (BPM-20), C page 6 (CBR=7)

; ---------------- firmware RAM ---------------------------------------
KEYS_LOCAL      EQU 0x80C0      ; 16-byte bitmap of held keys
CUR_NOTE        EQU 0x8115      ; current pitch (note*2)
EDIT_INDEX      EQU 0x8121      ; current Edit item
PTR_PITCH       EQU 0x8742      ; -> pitch source word
PTR_VELO        EQU 0x8744      ; -> velocity source word
GATE_OP         EQU 0x872F      ; self-modified AND 7F / OR 80 on the gate bit
GATE_ON_OP      EQU 0x80F6      ; bytes F6 80 = OR 0x80
GATE_OFF_OP     EQU 0x7FE6      ; bytes E6 7F = AND 0x7F
VELO_TABLE      EQU 0xAB00      ; note-on velocity per note
INT_BPM         EQU 0x81E6      ; internal clock BPM-20
LFO_NEW         EQU 0x88DD      ; LFO Rate knob: new reading (operand)
; IX = 0x8190 everywhere:
;   (IX+2)      8192  keyboard mode bits
;   (IX+0x34)   81C4  page cursor / field index
;   (IX+0x36)   81C6  bit4 = internal MIDI clock running (PRT1 in use)
;   (IX-0x57)   8139  menu LEDs: bit1 = 0 while in Edit
;   (IX-0x68)   8128  bit7 = run note routine on next main-loop pass
;   (IX-0x69)   8127  bit1 = inside an Edit item
;   (IX-0x73)   811D  bit4 = gate flag

ARP_ITEM        EQU 24          ; Edit item index of the arpeggiator
SEQ_ITEM        EQU 25          ; Edit item index of the step sequencer
N_ITEMS         EQU 29          ; 24 stock + Arpeggiator + Step Sequencer + Filter / Volume Envelope
CBR_D6          EQU 15          ; bank D page 6 at F000: arp + sequencer pages, MIDI out
CBR_D7          EQU 16          ; bank D page 7 at F000: recording, step Edit, arp patterns

; ---------------- arp variables (RAM) --------------------------------
V_BASE          EQU 0x9900
V_ON            EQU 0x9900      ; 0/1
V_MODE          EQU 0x9901      ; 0 Up,1 Down,2 Up&Down,3 Random,4 Assign,
                                ; 5 Converge,6 Diverge,7 Repeat,8 Bounce (bank D page 7)
V_OCT           EQU 0x9902      ; 0..2  (1..3 octaves)
V_ODN           EQU 0x99D7      ; 1 = the octaves go down: Octave -1 / -2 (V_OCT 1 / 2)
V_RATE          EQU 0x9903      ; 0..6 = 1/1..1/64, 7 = Free
V_SPEED         EQU 0x9904      ; 20..240 BPM (own clock)
V_SYNC          EQU 0x9905      ; 0 off, 1 on (MIDI clock)
V_LASTRATE      EQU 0x9906      ; last synced rate
V_RUN           EQU 0x9908      ; arp running (notes held, arp on)
V_STEP          EQU 0x9909      ; position in pattern
V_TPOS          EQU 0x990A      ; MIDI sync: subticks already advanced since the last F8
V_PAIR          EQU 0x990B      ; 0 = current step is an on-beat, 1 = off-beat
V_FLAGS         EQU 0x990C      ; bit0 step due, bit1 gate-off due
V_SKIP          EQU 0x990D      ; zero-length steps passed (swing 0 / 100 %): play silently
V_RNG           EQU 0x990E
V_OWN           EQU 0x990F      ; 1 = arp owns PRT1, 2 = service timer (EDIT hold / LED)
V_GDONE         EQU 0x9910      ; 1 = this step's gate-off is done
V_FINE          EQU 0x9911      ; while we own PRT1: 1 = 32 subticks per clock tick (Free), 2 = 3.9 kHz timer (sync)
V_CLKRUN        EQU 0x9912      ; MIDI clock running (FA/FB vs FC)
V_SW            EQU 0x9913      ; arpeggiator Swing 0..100 % (50 = straight)
V_LKEYR         EQU 0x9914      ; rate / swing the step lengths were worked out for
V_LKEYS         EQU 0x9919
V_GATE          EQU 0x99CC      ; arpeggiator Gate: 0 = Off, 1..100 % (50 = half a step)
V_LKEYG         EQU 0x99CE      ; gate the gate-off points were worked out for
V_GON           EQU 0x99A6      ; gate-off point of an on-beat step (0xFFFF = never: legato)
V_GOFFB         EQU 0x99CA      ; ... of an off-beat step
V_FASTART       EQU 0x991E      ; MIDI Start seen: next F8 restarts the pattern
V_SILENT        EQU 0x991F      ; 1 while do_step passes a zero-length step
V_POS           EQU 0x98E0      ; subticks (1/32 clock tick) into the current step
V_SLEN          EQU 0x98E2      ; subticks in the current step
V_GOFF          EQU 0x98E4      ; gate-off point (half the step)
V_LON           EQU 0x98E6      ; on-beat step length (subticks)
V_LOFF          EQU 0x98E8      ; off-beat step length
V_RCNT          EQU 0x98EA      ; MIDI sync: 3.9 kHz timer ticks since the last F8
V_NREAL         EQU 0x98EC      ; ... per F8, measured (0 = not known yet)
V_DUET          EQU 0x98EE      ; ... count at which the next in-between event falls (0 = none)
V_DUEE          EQU 0x99A5      ; ... subticks from V_POS to that event (0 = no event pending)
; ratchets (sequencer): a step split into equal sub-steps, each with its own gate.
; 98D8-98DF: tail of the service block, copied as zeros at boot (para.asm)
V_RSUB          EQU 0x98D8      ; sub-step length (subticks)
V_RLAST         EQU 0x98DA      ; last sub-step length (takes the rounding)
V_RATN          EQU 0x98DC      ; sub-steps still to come in this step
V_REPT          EQU 0x98DD      ; 1 = the step that just started is a repeat (sub-step)
V_CNT           EQU 0x9915      ; notes in V_SORTED
V_OCNT          EQU 0x9916      ; notes in V_ORDER
V_MAGIC         EQU 0x9917      ; 0xA5 once initialised
V_LATCH         EQU 0x9907      ; 0/1 latch setting
V_LATCHED       EQU 0x9918      ; 1 = all keys up, pattern held by latch
V_SET           EQU 0x9960      ; 16-byte bitmap: notes in the pattern
V_ORDER         EQU 0x9920      ; 16 notes, press order
V_SORTED        EQU 0x9930      ; 16 notes, ascending
V_PREV          EQU 0x9940      ; 16-byte bitmap seen last time
V_CUR           EQU 0x9950      ; 16-byte bitmap now
V_NEW           EQU 0x9970      ; 16-byte bitmap: newly pressed. arp_scan reaches PREV/SET/NEW
                                ; from V_CUR with RES 4,L / SET 5,L / SET 4,L, never by name
        ASSERT V_PREV == V_CUR - 0x10 and V_SET == V_CUR + 0x10 and V_NEW == V_CUR + 0x20
TOP_NOTE        EQU 127

; =====================================================================
;  Bank A patch sites
; =====================================================================
        ORG 0x0138
        CALL a_init                     ; was CALL 0x525A

        ORG 0x0366
        DB N_ITEMS                      ; CP 0x18 -> CP 25 (next item wrap)
        ORG 0x03DD
        DB N_ITEMS-1                    ; LD A,0x17 -> 24 (previous item wrap)
        ORG 0x2D42
        DB N_ITEMS                      ; dispatcher range check

        ORG 0x2D3B
        DW t_enter                      ; was 0x2E19
        ORG 0x2D4D
        DW t_cbr                        ; was 0x2E01
        ORG 0x2D6D
        DW t_exit                       ; was 0x2E49
        ORG 0x2D80
        DW t_minus                      ; was 0x2E79
        ORG 0x2D89
        DW t_plus                       ; was 0x2EA9
        ORG 0x2DA0
        DW t_cursor                     ; was 0x2ED9
        ORG 0x2DD9
        DW 0xF864                       ; Edit names table, C page 0 (was 0xF4D7)

        ORG 0x04BA
        CALL tx_keys                    ; was LD A,(0x8382): no keyboard note-ons while arp/sequencer play
        ORG 0x02D5
        CALL b_edit                     ; was CALL 0x2CAC (EDIT button)
        ORG 0x02DE
        CALL b_master                   ; was CALL 0x3250 (MASTER button)

        ORG 0x7DEB
        DB "4.0"                        ; main screen: " (Prog ROM Ver. 4.0)" (was 3.6)

        ORG 0x0507
        JP arp_note                     ; was BIT 1,(IX+2) / JP NZ,06E9

        ORG 0x537E
        CALL svc_poll                   ; was LD (0x88DD),DE (svc_poll ends by doing that store)
        NOP

        ORG 0x588D
        JP arp_midi_rt                  ; was CP 0xF8 / JR NZ,58C5

        ORG 0x6CC4
        JP svc_prt1                     ; was DEC (IX+0x57) / JR NZ,6D1C

; =====================================================================
;  Bank A free space: init + relocated Edit tables
; =====================================================================
        ORG 0x7AB0
a_init:
        PUSH AF
        PUSH BC
        PUSH DE
        PUSH HL
        IN0 A,(0x38)
        PUSH AF
        LD A,4                          ; C page 3 at F000: EDIT-hold block
        OUT0 (0x38),A
        LD HL,0xFD00                    ; C:3D00
        LD DE,0x9600
        LD BC,0x02E0                    ; 9600-98DF: EDIT hold, envelope hooks
        LDIR
        LD A,3                          ; C page 2 at F000
        OUT0 (0x38),A
        LD HL,0xFA00                    ; C:2A00
        LD DE,0x9A00
        LD BC,0x0600
        LDIR
        LD A,2                          ; C page 1 at F000: second code block
        OUT0 (0x38),A
        LD HL,0xFC40                    ; C:1C40
        LD DE,0x9200
        LD BC,0x03C0
        LDIR
        POP AF
        OUT0 (0x38),A
        LD HL,V_BASE                    ; clear variables
        LD (HL),0
        LD DE,V_BASE+1
        LD BC,0x00FF
        LDIR
        LD HL,V_POS                     ; swing timing 98E0-98EF
        LD (HL),0
        LD DE,V_POS+1
        LD BC,15
        LDIR
        LD A,120
        LD (V_SPEED),A
        LD A,7
        LD (V_RATE),A                   ; Free
        LD A,3
        LD (V_LASTRATE),A               ; 1/8
        LD A,1
        LD (V_CLKRUN),A
        LD A,0x5A
        LD (V_RNG),A
        LD A,50
        LD (V_SW),A                     ; Swing: straight
        LD (V_GATE),A                   ; Gate: half a step
        LD A,0xA5
        LD (V_MAGIC),A
        CALL cal_init                   ; paraphonic tuning: keep or set defaults
        CALL w_boot                     ; wave locks: keep or clear
        POP HL
        POP DE
        POP BC
        POP AF
        JP FW_RET_525A

; CBR byte per Edit item (24 originals + arpeggiator)
t_cbr:  DB 6,6,6,5,5,5,5,5,5,5,5,5,5,5,5,5,6,6,6,4,5,1,5,1
        DB 15,15,14,14,14                  ; Arpeggiator, Step Sequencer (bank D page 6), envelopes (D page 5)
t_enter:
        DW 0xF000,0xF09B,0xF0C5,0xF000,0xF15F,0xF1CD,0xF25E,0xF295
        DW 0xF2CF,0xF3DC,km_enter,0xF511,0xF54C,0xF629,0xF6C4,0xF719
        DW 0xF0EF,0xFA62,0xFA9E,0xF45B,0xF771,0x4730,0xF7CF,0x3070
        DW m_enter,sq_enter,env_enter,env_enter,pt_enter
t_exit:
        DW 0xF031,0xF0B0,0xF0DA,0xF0FE,0xF1A8,0xF21D,0xF272,0xF2AC
        DW 0xF31B,0xF435,0xF4DE,0xF536,0xF5F5,0xF67B,0xF6F0,0xF747
        DW 0xF14B,0xFA85,0xFAC1,0xF4B1,0xF7B7,0x479B,0xF7EE,0x310C
        DW m_exit,sq_exit,env_exit,env_exit,pt_exit
t_minus:
        DW 0xF034,0xF0C0,0xF0EA,0xF10F,0xF1AB,0xF220,0xF275,0xF2AF
        DW 0xF31E,0xF438,km_minus,0xF539,0xF5F8,0xF67E,0xF6F3,0xF74A
        DW 0xF3A6,0xFA88,0xFAC4,0xF5C7,0xF7BA,0x479E,0xF7F1,0x310E
        DW m_minus,sq_minus,env_minus,env_minus,pt_minus
t_plus:
        DW 0xF045,0xF0C1,0xF0EB,0xF131,0xF1B3,0xF22E,0xF27D,0xF2B7
        DW 0xF352,0xF46D,km_plus,0xF542,0xF60F,0xF6A0,0xF70C,0xF764
        DW 0xF546,0xFA89,0xFAC5,0xF638,0xF7C4,0x47B5,0xF7FC,0x3127
        DW m_plus,sq_plus,env_plus,env_plus,pt_plus
t_cursor:
        DW 0xF04F,0xF0C2,0xF0EC,0xF159,0xF1CC,0xF25D,0xF294,0xF2CE
        DW 0xF380,0xF49B,0xF510,0xF54B,0xF628,0xF6BE,0xF718,0xF770
        DW 0xF67B,0xFA8A,0xFAC6,0xF6AD,0xF7CE,0x47CA,0xF81B,0x3140
        DW m_cursor,sq_cursor,env_cursor,env_cursor,pt_cursor
; ---------------------------------------------------------------------
; MIDI control of the new settings. The firmware's CC handler table (RAM
; 9077, copied at boot from C:28E5) sends CC 89-113 here. A handler only
; records the value (interrupt-safe); cc_run (bank D page 6) applies it
; from the main loop with the same side effects as a panel edit.
; Entry: A = CC value 0..127.
; ---------------------------------------------------------------------
cc_89:   LD L,0
        JR cc_set
cc_90:   LD L,1
        JR cc_set
cc_91:   LD L,2
        JR cc_set
cc_92:   LD L,3
        JR cc_set
cc_93:   LD L,4
        JR cc_set
cc_94:   LD L,5
        JR cc_set
cc_95:   LD L,6
        JR cc_set
cc_96:   LD L,7
        JR cc_set
cc_97:   LD L,8
        JR cc_set
cc_98:   LD L,9
        JR cc_set
cc_99:   LD L,10
        JR cc_set
cc_100:  LD L,11
        JR cc_set
cc_101:  LD L,12
        JR cc_set
cc_102:  LD L,13
        JR cc_set
cc_103:  LD L,14
        JR cc_set
cc_104:  LD L,15
        JR cc_set
cc_105:  LD L,16
        JR cc_set
cc_106:  LD L,17
        JR cc_set
cc_107:  LD L,18
        JR cc_set
cc_108:  LD L,19
        JR cc_set
cc_109:  LD L,20
        JR cc_set
cc_110:  LD L,21
        JR cc_set
cc_111:  LD L,22
        JR cc_set
cc_112:  LD L,23
        JR cc_set
cc_113:  LD L,24
        JR cc_set
cc_set: LD E,A                          ; pending[L] = value
        LD A,L
        ADD A,CC_PEND & 0xFF
        LD L,A
        LD H,CC_PEND >> 8
        LD (HL),E
        LD A,1
        LD (CC_FLAG),A
        RET
; cc_poll: main loop (from svc_poll): apply what arrived
cc_poll:
        LD A,(CC_FLAG)
        OR A
        RET Z
        XOR A
        LD (CC_FLAG),A
        PUSH HL
        LD HL,cc_run
        CALL call_d6
        POP HL
        RET

; ---------------------------------------------------------------------
; Wave lock (para.asm: W_LOCK): every voltage write passes here first
; (A:55E5 -> dac_hook -> w_hook), then the paraphonic / envelope hooks.
; ---------------------------------------------------------------------
w_hook: LD A,(W_LOCK)
        OR A
        CALL NZ,w_dac
        JP p_dac
; w_dac: A = W_LOCK, D = group, B = position, HL = value: a locked oscillator's
; WAVE goes out at its setting. Keeps BC, DE.
w_dac:  PUSH BC
        PUSH DE
        LD C,A
        LD A,D
        CP 0x08
        JR Z,wd_g8
        CP 0x04
        JR NZ,wd_x
        LD A,B
        SUB 6                           ; position 6 Osc 1, 7 Osc 2
        JR C,wd_x
        JR wd_have
wd_g8:  LD A,B                          ; group 08 position 0: Osc 3
        OR A
        JR NZ,wd_x
        LD A,2
wd_have:
        LD D,A
        LD A,C
        CALL w_get
        OR A
        JR Z,wd_x                       ; Knob
        ADD A,A
        LD E,A
        LD D,0
        LD HL,w_vals-2
        ADD HL,DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
wd_x:   POP DE
        POP BC
        RET
w_vals: DW W_SAW, W_SQR, W_TRI, W_P25

; w_get: A = W_LOCK, D = oscillator 0..2 -> A = its setting 0..4. Keeps the rest.
; (Also called from the Oscillator Tune page in bank D page 5.)
w_get:  PUSH BC
        LD B,D
        INC B
        JR wg_c
wg_d:   LD C,0xFF                       ; A = A / 5
wg_5:   INC C
        SUB 5
        JR NC,wg_5
        LD A,C
wg_c:   DJNZ wg_d
wg_m:   SUB 5                           ; A mod 5
        JR NC,wg_m
        ADD A,5
        POP BC
        RET

; w_boot: keep the wave locks if they are in range and the check byte agrees,
; else Knob for all three
w_boot: LD A,(W_LOCK)
        CP 125
        JR NC,wb_clr
        XOR 0xA5
        LD HL,W_LOCKN
        CP (HL)
        RET Z
wb_clr: XOR A
        LD (W_LOCK),A
        LD A,0xA5
        LD (W_LOCKN),A
        RET

a_end:
        ASSERT a_end <= 0x7DC8                   ; 7DC9 = version string

; =====================================================================
;  RAM engine (stored at C:2A00, copied to 9A00 at boot)
; =====================================================================
        ORG 0x9A00

; ---------------------------------------------------------------------
; Note routine hook (replaces BIT 1,(IX+2) / JP NZ,06E9 at A:0507).
; Runs in the main loop whenever 8128 bit 7 was set.
; ---------------------------------------------------------------------
arp_note:
        CALL an_pre                     ; sequencer recording; A = arp On or sequencer Play
        JR NZ,an_on
        LD A,(V_RUN)
        OR A
        CALL NZ,arp_stop
        JP para_check
an_on:
        CALL arp_scan
        LD A,(V_CNT)
        OR A
        JR NZ,an_have
        LD A,(V_RUN)
        OR A
        RET Z
        JP arp_stop                     ; last key released
an_have:
        LD A,(V_RUN)
        OR A
        JR NZ,an_run
        CALL len_upd                    ; step lengths for this rate / swing
        DI                              ; start the pattern
        LD A,1
        LD (V_RUN),A
        XOR A
        LD (V_FASTART),A
        CALL pat_start                  ; first step now
        EI
an_run:
        CALL clock_config
        DI
        LD A,(V_FLAGS)
        LD B,A
        LD A,(V_SKIP)
        LD C,A
        XOR A
        LD (V_FLAGS),A
        LD (V_SKIP),A
        EI
        BIT 0,B
        JR Z,an_nostep
an_sk:  INC C                           ; zero-length steps first: they move the
        DEC C                           ; pattern on without sounding
        JR Z,an_one
        PUSH BC
        LD A,1
        LD (V_SILENT),A
        CALL do_step
        XOR A
        LD (V_SILENT),A
        POP BC
        DEC C
        JR an_sk
an_one: PUSH BC
        CALL do_step
        POP BC
        RET                             ; a step overrides a pending gate-off
an_nostep:
        BIT 1,B
        RET Z
        LD A,(S_HOLD)                   ; sequencer: next step is tied, keep the gate up
        OR A
        RET NZ
        JP gate_off

; ---------------------------------------------------------------------
arp_stop:
        XOR A
        LD (V_RUN),A
        LD (V_RATN),A
        LD (V_FLAGS),A
        LD (S_HOLD),A
        CALL scan_reset
        CALL clock_config
gate_off:
        CALL m_off                      ; MIDI note-offs for what the arp/sequencer sent
        RES 4,(IX-0x73)
        LD HL,GATE_OFF_OP
        LD (GATE_OP),HL
        RET

; scan_reset: forget the held-note history so the next scan rebuilds it
scan_reset:
        PUSH AF
        PUSH BC
        PUSH HL
        LD HL,V_PREV
        LD B,16
sr_lp:  LD (HL),0
        INC HL
        DJNZ sr_lp
        LD HL,V_SET
        LD B,16
sr_lp2: LD (HL),0
        INC HL
        DJNZ sr_lp2
        XOR A
        LD (V_OCNT),A
        LD (V_CNT),A
        LD (V_LATCHED),A
        POP HL
        POP BC
        POP AF
        RET

; ---------------------------------------------------------------------
; arp_scan: V_CUR = local|MIDI bitmaps. On any change, update the pattern:
;   latch off: V_SET = held keys; released notes leave V_ORDER.
;   latch on : V_SET only grows while any key is held; when all keys are up
;              the pattern is kept (V_LATCHED); the next key starts a new one.
; V_SORTED/V_CNT are rebuilt from V_SET; new notes are appended to V_ORDER.
; ---------------------------------------------------------------------
arp_scan:
        LD HL,KEYS_LOCAL
        LD DE,V_CUR
        LD B,16
        LD C,0                          ; change flag
as_or:  LD A,(HL)
        SET 5,L                         ; 80C0+i -> 80E0+i
        OR (HL)
        RES 5,L
        LD (DE),A
        EX DE,HL
        RES 4,L                         ; V_CUR+i -> V_PREV+i
        CP (HL)
        SET 4,L
        EX DE,HL
        JR Z,as_same
        LD C,1
as_same:
        INC HL
        INC DE
        DJNZ as_or
        LD A,C
        OR A
        RET Z                           ; no key change
        CALL g_latch
        OR A
        JR Z,as_nolatch
        ; --- latch on
        LD HL,V_CUR
        LD B,16
        XOR A
as_any: OR (HL)
        INC L
        DJNZ as_any
        OR A
        JR NZ,as_l_keys
        INC A                           ; all keys up: keep the pattern
        LD (V_LATCHED),A
        JP as_prev
as_l_keys:
        LD A,(V_LATCHED)
        OR A
        JR Z,as_l_go
        CALL scan_reset                 ; first key after release: new pattern,
        XOR A                           ; restarted at once like a fresh press
        LD (V_RUN),A
as_l_go:
        LD HL,V_CUR                     ; bitmaps: PREV 40, CUR 50, SET 60, NEW 70
        LD B,16
as_l_lp:
        LD C,(HL)                       ; cur
        RES 4,L
        LD A,(HL)
        CPL
        AND C
        LD D,A                          ; cur & ~prev
        SET 5,L
        LD A,(HL)
        CPL
        AND D
        LD E,A                          ; ... & ~set = new
        LD A,(HL)
        OR C
        LD (HL),A                       ; set |= cur
        SET 4,L
        LD (HL),E
        RES 5,L
        INC L
        DJNZ as_l_lp
        JR as_build
        ; --- latch off
as_nolatch:
        LD HL,V_CUR                     ; NEW = CUR & ~PREV ; SET = CUR
        LD B,16
as_n_lp:
        LD C,(HL)
        RES 4,L
        LD A,(HL)
        CPL
        AND C
        SET 5,L
        LD (HL),C
        SET 4,L
        LD (HL),A
        RES 5,L
        INC L
        DJNZ as_n_lp
        ; drop released notes from V_ORDER
        LD HL,V_ORDER
        LD DE,V_ORDER
        LD A,(V_OCNT)
        LD B,A
        LD C,0
        INC B
        JR as_d_chk
as_d_lp:
        LD A,(HL)
        PUSH HL
        CALL bit_test                   ; in V_SET?
        POP HL
        JR Z,as_d_skip
        LD A,(HL)
        LD (DE),A
        INC DE
        INC C
as_d_skip:
        INC HL
as_d_chk:
        DJNZ as_d_lp
        LD A,C
        LD (V_OCNT),A
        XOR A
        LD (V_LATCHED),A
        ; --- one pass: V_SORTED from V_SET, append V_NEW notes to V_ORDER
as_build:
        LD B,0                          ; sorted count
        LD C,0                          ; note number
as_byte:
        LD A,C
        RRCA
        RRCA
        RRCA
        AND 0x0F
        LD HL,V_SET
        ADD A,L
        LD L,A
        LD A,(HL)
        OR A
        JR NZ,as_bits
        LD A,C
        ADD A,8
        LD C,A
        JR as_next
as_bits:
        LD D,A                          ; pattern bits
        SET 4,L                         ; V_SET+i -> V_NEW+i
        LD E,(HL)                       ; new bits
as_bit: BIT 0,D
        JR Z,as_nh
        LD A,B
        CP 16
        JR NC,as_nh
        LD HL,V_SORTED
        ADD A,L
        LD L,A
        LD (HL),C
        INC B
as_nh:  BIT 0,E
        JR Z,as_nn
        LD A,(V_OCNT)
        CP 16
        JR NC,as_nn
        LD HL,V_ORDER
        ADD A,L
        LD L,A
        LD (HL),C
        LD HL,V_OCNT
        INC (HL)
as_nn:  SRL D
        SRL E
        INC C
        LD A,C
        AND 7
        JR NZ,as_bit
as_next:
        BIT 7,C
        JR Z,as_byte
        LD A,B
        LD (V_CNT),A
as_prev:
        LD HL,V_CUR
        LD DE,V_PREV
        LD BC,16
        LDIR
        RET

; bit_test: A = note; NZ if set in V_SET.
; Preserves BC, DE.
bit_test:
        LD HL,V_SET
        PUSH BC
        LD B,A
        RRCA
        RRCA
        RRCA
        AND 0x0F
        ADD A,L
        LD L,A                          ; bitmaps are 16-byte aligned inside a page
        LD A,B
        AND 7
        LD B,A
        LD A,1
        JR Z,bt_done
bt_sh:  ADD A,A
        DJNZ bt_sh
bt_done:
        AND (HL)
        POP BC
        RET

; ---------------------------------------------------------------------
; do_step: advance the pattern and play one note
; ---------------------------------------------------------------------
do_step:
        CALL ds_hook                    ; sequencer Play: seq_step instead; A = V_MODE
        CP 4
        LD A,(V_CNT)
        JR NZ,ds_n
        LD A,(V_OCNT)
ds_n:   OR A
        RET Z
        LD D,A                          ; D = n
        LD A,(V_OCT)
        INC A
        LD B,A
        XOR A
ds_mul: ADD A,D
        DJNZ ds_mul
        LD E,A                          ; E = L = n * octaves (<= 48)
        LD A,(V_MODE)
        CP 5
        JP NC,ds_ext                    ; Converge / Diverge / Repeat / Bounce
        CP 3
        JR Z,ds_rand
        CP 2
        JR Z,ds_updn
        ; Up / Down / Assign: STEP = (STEP+1) mod L
        LD A,(V_STEP)
        INC A
        LD C,E
        CALL mod_c
        LD (V_STEP),A
        LD B,A
        LD A,(V_MODE)
        CP 1
        LD A,B
        JR NZ,ds_have_k
        LD A,E                          ; Down: k = L-1-STEP
        DEC A
        SUB B
        JR ds_have_k
ds_updn:
        LD A,E
        CP 2
        JR NC,ds_ud2
        XOR A                           ; L = 1
        LD (V_STEP),A
        JR ds_have_k
ds_ud2: ADD A,A
        SUB 2
        LD C,A                          ; P = 2L-2
        LD A,(V_STEP)
        INC A
        CALL mod_c
        LD (V_STEP),A
        CP E
        JR C,ds_have_k                  ; pos < L : k = pos
        LD B,A
        LD A,C
        SUB B                           ; k = P - pos
        JR ds_have_k
ds_rand:
        CALL rng
        LD C,E
        CALL mod_c
ds_have_k:
        ; k in A; idx = k mod n, octave = k / n
        LD B,0
ds_div: CP D
        JR C,ds_divd
        SUB D
        INC B
        JR ds_div
ds_divd:
        LD C,A                          ; C = idx, B = octave
        LD HL,V_SORTED
        LD A,(V_MODE)
        CP 4
        JR NZ,ds_list
        LD HL,V_ORDER
ds_list:
        LD A,L
        ADD A,C
        LD L,A
        LD A,(HL)                       ; base note
        INC B
        JR ds_oct_chk
ds_oct: ADD A,12
ds_oct_chk:
        DJNZ ds_oct
ds_dn:  LD C,A                          ; Octave -1 / -2: the whole range one / two
        LD A,(V_ODN)                    ; octaves lower (not below note 0)
        OR A
        LD A,C
        JR Z,ds_top
        LD A,(V_OCT)
        LD B,A
        INC B
        LD A,C
        JR ds_dc
ds_dl:  SUB 12
        JR NC,ds_dc
        ADD A,12
ds_dc:  DJNZ ds_dl
ds_top: CP TOP_NOTE+1
        JP C,play_m
        SUB 12
        JR ds_top
ds_ext: LD HL,arp_pat                   ; bank D page 7: note -> M_ARG
        CALL call_d7
        LD A,(M_ARG)
        JR ds_dn

; play: A = note number (0..127)
play:
        LD C,A
        ADD A,A                         ; pitch = note*2
        LD (CUR_NOTE),A
        LD B,A
        LD HL,(PTR_PITCH)
        LD (HL),0
        INC HL
        LD (HL),B
        PUSH BC
        LD H,B
        LD L,0
        LD A,0x26
        CALL FW_KBDMOD
        POP BC
        CALL p_vkey                     ; HL -> velocity of the key that plays this
        LD A,(HL)
        LD HL,(PTR_VELO)
        LD (HL),0
        INC HL
        LD (HL),A
        CALL g_gate                     ; Gate Off: the pitch moves, the gate stays shut
        OR A
        JP Z,gate_off
        SET 4,(IX-0x73)
        LD HL,GATE_ON_OP
        LD (GATE_OP),HL
        RET

; mod_c: A = A mod C (C >= 1)
mod_c:  CP C
        RET C
        SUB C
        JR mod_c

; rng: 8-bit Galois LFSR -> A
rng:    LD A,(V_RNG)
        SRL A
        JR NC,rng_nx
        XOR 0xB8
rng_nx: OR A
        JR NZ,rng_ok
        LD A,0x5A
rng_ok: LD (V_RNG),A
        RET

; ---------------------------------------------------------------------
; Step timing. Time is counted in subticks = 1/32 of a 24 ppqn clock tick.
; Steps come in pairs: the on-beat gets Swing % of the pair, the off-beat the
; rest (V_LON / V_LOFF, worked out by len_calc in bank D page 6). A step of
; length 0 (Swing 0 % or 100 %) is passed without sounding. Gate-off is at
; half a step. Sources of time:
;   Free, our own PRT1:      every interrupt = 1 subtick (V_FINE = 1)
;   internal MIDI clock:     every 24 ppqn tick = 32 subticks
;   MIDI clock (F8):         every F8 = 32 subticks; while Swing is not 50 %
;                            a 3.9 kHz timer (V_FINE = 2) measures the time
;                            between F8s and places events that fall between
;                            them (rt_tick / sched)
; ---------------------------------------------------------------------
; pat_start: begin the pattern at an on-beat (interrupts off)
pat_start:
        PUSH HL
        LD A,0xFF
        LD (V_STEP),A
        LD HL,0
        LD (V_POS),HL
        XOR A
        LD (V_TPOS),A
        LD (V_SKIP),A
        LD (V_DUEE),A
        LD (V_RATN),A
        INC A
        LD (V_PAIR),A                   ; nx_step flips it to the on-beat
        CALL nx_step
        LD HL,(V_POS)
        CALL adv_chk                    ; Swing 0 %: the on-beat has no length
        POP HL
        RET

; nx_step: a step starts now (interrupt context or interrupts off)
nx_step:
        PUSH HL
        LD A,(V_RATN)                   ; a ratchet sub-step of the same step?
        OR A
        JR NZ,nx_rat
        LD A,(V_PAIR)
        XOR 1
        LD (V_PAIR),A
        LD HL,(V_LON)
        JR Z,nx_l
        LD HL,(V_LOFF)
nx_l:   LD (V_SLEN),HL
        LD A,H
        OR L
        JR NZ,nx_nz
        LD A,(V_SKIP)                   ; zero length: passed silently
        INC A
        LD (V_SKIP),A
nx_nz:  LD A,(V_PAIR)                   ; gate-off point (Gate % of this step)
        OR A
        LD HL,(V_GON)
        JR Z,nx_g
        LD HL,(V_GOFFB)
nx_g:   LD (V_GOFF),HL
        XOR A
nx_rp:  LD (V_REPT),A
        XOR A
        LD (V_GDONE),A
        LD HL,V_FLAGS
        SET 0,(HL)
        SET 7,(IX-0x68)
        POP HL
        RET
nx_rat: DEC A                           ; same pair position, sub-step length,
        LD (V_RATN),A                   ; the gate-off point seq_step worked out
        LD HL,(V_RSUB)
        JR NZ,nx_rs
        LD HL,(V_RLAST)
nx_rs:  LD (V_SLEN),HL
        LD A,1
        JR nx_rp

; adv: move on A subticks (interrupt context; keeps all but AF)
adv:    PUSH HL
        PUSH DE
        LD E,A
        LD D,0
        LD A,(V_RUN)
        OR A
        JR Z,ad_x
        LD HL,(V_POS)
        ADD HL,DE
        CALL adv_chk
ad_x:   POP DE
        POP HL
        RET
; adv_chk: HL = new position: flag the gate-off and every step boundary passed
adv_chk:
        PUSH DE
ac_lp:  LD A,(V_GDONE)
        OR A
        JR NZ,ac_st
        LD DE,(V_GOFF)
        LD A,D
        AND E
        INC A
        JR Z,ac_st                      ; 0xFFFF: no gate-off (Gate 100 %, legato)
        OR A
        SBC HL,DE
        ADD HL,DE
        JR C,ac_st
        LD A,1
        LD (V_GDONE),A
        LD A,(V_FLAGS)
        SET 1,A
        LD (V_FLAGS),A
        SET 7,(IX-0x68)
ac_st:  LD DE,(V_SLEN)
        OR A
        SBC HL,DE
        JR C,ac_in
        LD (V_POS),HL                   ; next step
        CALL nx_step
        LD HL,(V_POS)
        JR ac_lp
ac_in:  ADD HL,DE
        LD (V_POS),HL
        POP DE
        RET

; len_upd: work out V_LON / V_LOFF again if rate or swing changed (main loop)
len_upd:
        LD HL,(V_LON)                   ; never worked out yet (both 0)?
        LD A,H
        OR L
        LD HL,(V_LOFF)
        OR H
        OR L
        JR Z,lu_do
        CALL g_rate
        LD HL,V_LKEYR
        CP (HL)
        JR NZ,lu_do
        CALL g_swing
        LD HL,V_LKEYS
        CP (HL)
        JR NZ,lu_do
        CALL g_gate
        LD HL,V_LKEYG
        CP (HL)
        RET Z
lu_do:  LD HL,len_calc
        JP call_d6

; ---------------------------------------------------------------------
; Clock ticks (interrupt context). Preserve everything but AF.
; ---------------------------------------------------------------------
tick_int:                               ; internal MIDI clock, 24 ppqn (Free)
        CALL g_sync
        OR A
        RET NZ
        LD A,32
        JP adv
tick_midi:                              ; MIDI F8
        CALL g_sync
        OR A
        RET Z
        LD A,(V_CLKRUN)
        OR A
        RET Z
        LD A,(V_RUN)
        OR A
        RET Z
        PUSH HL
        LD HL,(V_RCNT)                  ; time since the last F8
        LD A,(V_FINE)
        CP 2
        JR NZ,tm_nm
        LD A,H
        CP 8
        JR NC,tm_bad                    ; too slow, or the first F8
        PUSH DE
        LD DE,(V_NREAL)
        LD A,D
        OR E
        JR Z,tm_one
        ADD HL,DE                       ; average with the last one
        SRL H
        RR L
tm_one: POP DE
        JR tm_set
tm_bad: LD HL,0
tm_set: LD (V_NREAL),HL
tm_nm:  LD HL,0
        LD (V_RCNT),HL
        POP HL
        LD A,(V_FASTART)                ; after MIDI Start: this F8 is step 1
        OR A
        JR Z,tm_adv
        XOR A
        LD (V_FASTART),A
        CALL pat_start
        JP sched
tm_adv: LD A,(V_TPOS)
        NEG
        ADD A,32                        ; the rest of the tick
        CALL adv
        XOR A
        LD (V_TPOS),A
        JP sched

; PRT1 interrupt hook (replaces DEC (IX+0x57) / JR NZ,6D1C at A:6CC4)
arp_prt1:
        LD A,(V_OWN)
        OR A
        JR Z,ap_orig
        BIT 4,(IX+0x36)                 ; internal MIDI clock switched on meanwhile?
        JR NZ,ap_lost
        LD A,(V_FINE)
        DEC A
        JR NZ,ap_rt
        INC A                           ; Free: one subtick
        CALL adv
        JP FW_ISR_EXIT
ap_rt:  CALL rt_tick
        JP FW_ISR_EXIT
ap_lost:
        XOR A
        LD (V_OWN),A
        LD (V_FINE),A
ap_orig:
        DEC (IX+0x57)
        JP NZ,FW_ISR_EXIT
        CALL tick_int                   ; Free mode follows the internal clock
        JP FW_PRT1_CONT

; MIDI realtime hook (replaces CP 0xF8 / JR NZ,58C5 at A:588D). A = status.
arp_midi_rt:
        CP 0xF8
        JR NZ,am_other
        CALL tick_midi
        JP FW_RT_F8_CONT
am_other:
        PUSH AF
        CP 0xFC
        JR NZ,am_nfc
        XOR A
        LD (V_CLKRUN),A
        LD (S_HOLD),A                   ; clock stopped: let a held (tied) gate go
        LD (V_DUEE),A
        CALL g_sync
        OR A
        JR Z,am_out
        LD A,(V_FLAGS)
        SET 1,A
        LD (V_FLAGS),A
        SET 7,(IX-0x68)
        JR am_out
am_nfc: CP 0xFA
        JR NZ,am_nfa
        LD A,1                          ; start: the next F8 restarts the pattern
        LD (V_FASTART),A
        JR am_run
am_nfa: CP 0xFB
        JR NZ,am_out
am_run: LD A,1
        LD (V_CLKRUN),A
am_out: POP AF
        JP FW_RT_OTHER

; clock_config: which PRT1 mode the engine needs (bank D page 6: cc_main)
clock_config:
        PUSH HL
        LD HL,cc_main
        CALL call_d6
        POP HL
        RET

; ss_int: Speed while the internal MIDI clock runs = its BPM (RAM: FW_INTCLK_SET switches F000)
ss_int: SUB 20
        LD (INT_BPM),A
        IN0 A,(0x38)
        PUSH AF
        CALL FW_INTCLK_SET
        POP AF
        OUT0 (0x38),A
        RET

; bpm_word: DE = word at HL in the BPM table (C page 6), for code in the F000 window
bpm_word:
        IN0 A,(0x38)
        PUSH AF
        LD A,7
        OUT0 (0x38),A
        LD E,(HL)
        INC HL
        LD D,(HL)
        POP AF
        OUT0 (0x38),A
        RET


; seq_page: NZ if the Step Sequencer Edit page is on screen
seq_page:
        LD A,SEQ_ITEM
        BIT 1,(IX-0x57)                 ; Edit LED: 0 = Edit mode
        JR NZ,pa_no
        BIT 1,(IX-0x69)                 ; inside an item
        JR Z,pa_no
        PUSH HL
        LD HL,EDIT_INDEX
        CP (HL)
        POP HL
        JR NZ,pa_no
        OR 1
        RET
pa_no:  XOR A
        RET

; speed_get / speed_set: the internal clock's BPM when it is running, else ours

; =====================================================================
;  Step sequencer + MIDI note out -- RAM side (the rest is in bank D
;  page 6, seq.asm). The engine above plays both: arp On or sequencer Play.
; =====================================================================
; eng_on: A = nonzero while the engine plays (arp On or sequencer Play). Keeps BC,DE,HL.
eng_on: LD A,(S_ACT)
        PUSH HL
        LD HL,V_ON
        OR (HL)
        POP HL
        RET

; settings the engine reads: the sequencer's while it plays, else the arp's
g_rate: LD A,(S_ACT)
        OR A
        LD A,(V_RATE)
        RET Z
        LD A,(S_RATE)
        RET
g_speed:
        LD A,(S_ACT)
        OR A
        LD A,(V_SPEED)
        RET Z
        LD A,(S_SPEED)
        RET
g_sync: LD A,(S_ACT)
        OR A
        LD A,(V_SYNC)
        RET Z
        LD A,(S_SYNC)
        RET
g_latch:
        LD A,(S_ACT)
        OR A
        LD A,(V_LATCH)
        RET Z
        LD A,(S_LATCH)
        RET
g_swing:
        LD A,(S_ACT)
        OR A
        LD A,(V_SW)
        RET Z
        LD A,(S_SW)
        RET
g_gate: LD A,(S_ACT)
        OR A
        LD A,(V_GATE)
        RET Z
        LD A,(S_GATE)
        RET

; an_pre: sequencer recording (Rec, page on screen), then A/flags = eng_on
an_pre: CALL b_rec                      ; Rec / Edit with the page on screen
        JR Z,ap_e
        LD HL,seq_rec
        CALL call_d7
ap_e:   CALL eng_on
        OR A
        RET

; ds_hook: first instruction of do_step
ds_hook:
        LD A,(S_ACT)
        OR A
        LD A,(V_MODE)
        RET Z
        POP HL                          ; leave do_step: seq_step plays this step
        LD HL,seq_step
        JP call_d6

; play_m: arp note -> MIDI, then play it
play_m: LD (M_ARG),A
        LD A,(V_SILENT)                 ; zero-length step (swing 0 / 100 %)
        OR A
        RET NZ
        LD HL,mx_arp
        CALL call_d6
        LD A,(M_ARG)
        JP play

; p_vkey: HL -> VELO_TABLE entry for the note in C (the sequencer: its playing key)
p_vkey: LD HL,VELO_TABLE
        LD L,C
        LD A,(S_ACT)
        OR A
        RET Z
        LD A,(S_VKEY)
        LD L,A
        RET

; m_off: MIDI note-offs for the notes the arp/sequencer has on
m_off:  LD A,(M_CNT)
        OR A
        RET Z
        PUSH HL
        LD HL,mx_off
        CALL call_d6
        POP HL
        RET

; tx_keys (A:04BA): the MIDI-enables byte the keyboard's note-on transmit checks;
; note out reads as off while the arp or sequencer plays (they send their own notes)
tx_keys:
        CALL eng_on
        OR A
        LD A,(0x8382)
        RET Z
        AND 0xF7
        RET

; EDIT / MASTER buttons: TIE / REST while the sequencer page records
b_edit: CALL b_rec
        JP Z,0x2CAC
        LD HL,sq_tie
        JP call_d7
b_master:
        CALL b_rec
        JP Z,0x3250
        LD HL,sq_rest
        JP call_d7
; b_rec: NZ if the sequencer page is on screen in Rec (1) or Edit (3)
b_rec:  LD A,(S_MODE)
        AND 0xFD
        DEC A
        JP Z,seq_page
        XOR A
        RET

; call_d6 / call_d7: CALL (HL) with bank D page 6 / 7 in the F000 window
call_d6:
        PUSH IY
        IN0 A,(0x38)
        PUSH AF
        LD A,CBR_D6
        JP cd_go
call_d7:
        PUSH IY
        IN0 A,(0x38)
        PUSH AF
        LD A,CBR_D7
        JP cd_go

ram_end:
        ASSERT ram_end <= 0xA000

; ---- MIDI CC routing: entries in the firmware's CC handler table
        ORG CC_TABLE+2*89
        DW cc_89
        ORG CC_TABLE+2*90
        DW cc_90
        ORG CC_TABLE+2*91
        DW cc_91
        ORG CC_TABLE+2*92
        DW cc_92
        ORG CC_TABLE+2*93
        DW cc_93
        ORG CC_TABLE+2*94
        DW cc_94
        ORG CC_TABLE+2*95
        DW cc_95
        ORG CC_TABLE+2*96
        DW cc_96
        ORG CC_TABLE+2*97
        DW cc_97
        ORG CC_TABLE+2*98
        DW cc_98
        ORG CC_TABLE+2*99
        DW cc_99
        ORG CC_TABLE+2*100
        DW cc_100
        ORG CC_TABLE+2*101
        DW cc_101
        ORG CC_TABLE+2*102
        DW cc_102
        ORG CC_TABLE+2*103
        DW cc_103
        ORG CC_TABLE+2*104
        DW cc_104
        ORG CC_TABLE+2*105
        DW cc_105
        ORG CC_TABLE+2*106
        DW cc_106
        ORG CC_TABLE+2*107
        DW cc_107
        ORG CC_TABLE+2*108
        DW cc_108
        ORG CC_TABLE+2*109
        DW cc_109
        ORG CC_TABLE+2*110
        DW cc_110
        ORG CC_TABLE+2*111
        DW cc_111
        ORG CC_TABLE+2*112
        DW cc_112
        ORG CC_TABLE+2*113
        DW cc_113

; ---- their RAM (in the service block, copied at boot)
        ORG CC_PEND
        DS CC_N,0xFF
        DB 0                            ; CC_FLAG
cc_ram_end:
        ASSERT cc_ram_end <= 0x9798


; =====================================================================
;  EDIT hold = Latch on/off (arpeggiator, or the sequencer while it plays),
;  EDIT LED flashes while latched
;  RAM block 9600-97FF, copied from C:3D00 at boot.
;
;  Time base: every PRT1 interrupt adds its reload value (counts at 1.5 MHz)
;  to an accumulator, whoever is driving PRT1 (internal MIDI clock, the arp's
;  Free clock, or our own 10 ms service timer when nobody else is). V_T10
;  counts 10.24 ms units (15360 counts).
;  The EDIT LED is bit 1 of port 0x85 (shadow 0x8139, active low). 0x8139 is
;  never changed: we write a flashed copy to the port, so the Edit-mode flag
;  the firmware keeps in that bit is untouched.
; =====================================================================
V_TACC          EQU 0x99F0      ; 16-bit accumulator, units of 16 counts
V_T10           EQU 0x99F2      ; 10.24 ms counter (free running)
V_HSTATE        EQU 0x99F3      ; 0 EDIT up, 1 held (timing), 2 held (already fired)
V_HSTART        EQU 0x99F4
V_FLAST         EQU 0x99F5      ; T10 at last LED toggle
V_FLASH         EQU 0x99F6      ; 1 = LED shown inverted this half period
V_LEDOVR        EQU 0x99F7      ; 1 = we are driving port 0x85
HOLD_T10        EQU 195         ; 2.0 s
FLASH_T10       EQU 34          ; 0.35 s half period -> 0.7 s flash cycle
SVC_RELOAD      EQU 15360
FW_BUTTONS      EQU 0x8129      ; raw buttons, active low; bit1 = EDIT
FW_PORT85       EQU 0x8139      ; shadow of port 0x85

        ORG 0x9600
; PRT1 interrupt (entered from A:6CC4 with TIF1 already cleared; only AF free)
svc_prt1:
        PUSH HL
        PUSH DE
        IN0 L,(0x16)                    ; RLDR1 = counts per interrupt
        IN0 H,(0x17)
        SRL H
        RR L
        SRL H
        RR L
        SRL H
        RR L
        SRL H
        RR L
        LD DE,(V_TACC)
        ADD HL,DE
        LD DE,SVC_RELOAD/16
sv_lp:  OR A
        SBC HL,DE
        JR C,sv_dn
        LD A,(V_T10)
        INC A
        LD (V_T10),A
        JR sv_lp
sv_dn:  ADD HL,DE
        LD (V_TACC),HL
        POP DE
        POP HL
        LD A,(V_OWN)
        CP 2
        JP NZ,arp_prt1                  ; arp clock or the firmware's internal clock
        BIT 4,(IX+0x36)                 ; internal clock took PRT1 over?
        JP Z,FW_ISR_EXIT                ; no: service tick only
        XOR A
        LD (V_OWN),A
        JP arp_prt1

svc_start:
        DI
        IN0 A,(0x10)
        AND 0x7D                        ; TDE1 off while loading
        OUT0 (0x10),A
        LD A,SVC_RELOAD & 0xFF
        OUT0 (0x16),A
        LD A,SVC_RELOAD >> 8
        OUT0 (0x17),A
        IN0 A,(0x10)
        OR 0x22                         ; TIE1 + TDE1
        OUT0 (0x10),A
        LD A,2
        LD (V_OWN),A
        EI
        RET

svc_stop:
        DI
        IN0 A,(0x10)
        AND 0x7D
        OUT0 (0x10),A
        XOR A
        LD (V_OWN),A
        EI
        RET

; Main loop, every pass (hooked at A:537E, DE = LFO knob reading: keep it)
svc_poll:
        PUSH AF
        PUSH BC
        PUSH HL
        CALL cc_poll                    ; settings that came in over MIDI
        ; who needs the service timer: the arpeggiator, or any envelope setting
        LD HL,E_F                       ; envelope settings 99A8-99B5
        LD B,14
        XOR A
sp_e:   OR (HL)
        INC HL
        DJNZ sp_e
        LD HL,E_OWN
        OR (HL)
        LD HL,E_DOV
        OR (HL)
        LD C,A                          ; C = envelope engine needed
        LD A,(V_ON)
        LD HL,S_ACT
        OR (HL)
        OR C
        JR NZ,sp_need
        LD A,(V_OWN)                    ; nobody: free PRT1
        CP 2
        CALL Z,svc_stop
        JR sp_env
sp_need:
        LD A,(V_OWN)
        OR A
        JR NZ,sp_env
        BIT 4,(IX+0x36)
        CALL Z,svc_start                ; nobody drives PRT1: run the service timer
sp_env: LD A,C
        OR A
        JR Z,sp_arp
        PUSH DE
        LD HL,env_poll
        CALL call_d
        POP DE
sp_arp: LD A,(V_ON)                     ; arpeggiator on or sequencer playing
        LD HL,S_ACT
        OR (HL)
        JR NZ,sp_hold
        XOR A                           ; neither: no EDIT hold, no flashing
        LD (V_HSTATE),A
        JR sp_ledoff
sp_hold:
        LD A,(FW_BUTTONS)
        BIT 1,A
        JR NZ,sp_up
        LD A,(V_HSTATE)
        OR A
        JR NZ,sp_held
        INC A
        LD (V_HSTATE),A
        LD A,(V_T10)
        LD (V_HSTART),A
        JR sp_led
sp_held:
        DEC A
        JR NZ,sp_led                    ; already toggled during this hold
        LD A,(V_T10)
        LD HL,V_HSTART
        SUB (HL)
        CP HOLD_T10
        JR C,sp_led
        LD A,2
        LD (V_HSTATE),A
        PUSH DE
        LD HL,hold_latch                ; bank D page 6
        CALL call_d6
        POP DE
        JR sp_led
sp_up:  XOR A
        LD (V_HSTATE),A
sp_led: LD A,(S_ACT)                    ; the latch of whichever is playing
        OR A
        LD A,(S_LATCH)
        JR NZ,sp_l2
        LD A,(V_LATCH)
sp_l2:  OR A
        JR Z,sp_ledoff
        LD A,(V_LEDOVR)
        OR A
        JR NZ,sp_fl
        INC A                           ; start flashing: LED inverted first
        LD (V_LEDOVR),A
        LD (V_FLASH),A
        LD A,(V_T10)
        LD (V_FLAST),A
sp_fl:  LD A,(V_T10)
        LD HL,V_FLAST
        SUB (HL)
        CP FLASH_T10
        JR C,sp_out
        LD A,(HL)
        ADD A,FLASH_T10
        LD (HL),A
        LD A,(V_FLASH)
        XOR 1
        LD (V_FLASH),A
sp_out: LD A,(V_FLASH)
        ADD A,A                         ; 0 or 2 = EDIT LED bit
        LD HL,FW_PORT85
        XOR (HL)
        OUT (0x85),A
        JR sp_x
sp_ledoff:
        LD A,(V_LEDOVR)
        OR A
        JR Z,sp_x
        XOR A
        LD (V_LEDOVR),A
        LD A,(FW_PORT85)                ; give the port back to the firmware
        OUT (0x85),A
sp_x:   LD (LFO_NEW),DE                 ; the LFO Rate store this hook replaced
        POP HL
        POP BC
        POP AF
        RET

svc_end:
        ASSERT svc_end <= CC_PEND           ; MIDI-control RAM follows
