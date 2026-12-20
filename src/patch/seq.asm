; =====================================================================
;  Step Sequencer + MIDI note out
;  Bank D page 6, runs at F000 with CBR 15 (Edit dispatcher for items 24/25,
;  call_d6 from RAM / bank D page 5 for everything else).
;
;  Also holds the Arpeggiator page (draw + handlers), moved here from the
;  bank A free space and the RAM engine to make room.
;
;  Sequencer: up to 16 steps, each 1-3 notes (3 = paraphonic chord), a rest,
;  or a note tied to the step before it. Played by the arp engine (clock,
;  rate, gate) with its own Rate / Speed / Tempo Sync / Latch. The newest
;  held key transposes: the first recorded note lands on it. Not saved:
;  cleared at power-on.
;
;  MIDI: notes the arp or sequencer plays go out on the Voyager's MIDI out
;  channel (8148) when MIDI Enables > note out is on; the keyboard's own
;  note-ons are held back meanwhile (A:04BA).
; =====================================================================
FW_MIDI_STAT    EQU 0x868E      ; send a MIDI status byte (A)   (RAM, as the keyboard transmit uses it)
FW_MIDI_DATA    EQU 0x86D8      ; send a MIDI data byte (A)
MIDI_EN         EQU 0x8382      ; MIDI Enables: bit 3 = note out
MIDI_CH         EQU 0x8148      ; MIDI out channel (0-15)

; runtime flags inside the block cleared at boot (9900-99FF)
S_ACT           EQU 0x99F8      ; 1 = sequencer Play owns the engine
S_MODE          EQU 0x99F9      ; 0 Off, 1 Rec, 2 Play
S_HOLD          EQU 0x99FA      ; 1 = keep this step's gate up (next step tied)
S_INIT          EQU 0x99FB      ; 0 until the sequencer data below is set up
M_CNT           EQU 0x99FC      ; MIDI notes on (sent by arp / sequencer)
M_LIST          EQU 0x99FD      ; ... up to 3
M_OLD           EQU 0x991A      ; scratch: notes on before a tied step (3)
M_OCNT          EQU 0x991D
; sequencer data 9180-91FF (free RAM after the firmware's RAM code; set up on first use)
SQ_STEPS        EQU 0x9180      ; 16 x (note1, note2, note3, flags: bits 0-1 notes (0 = rest), bit 7 tie)
S_RATE          EQU 0x91C0      ; same order as V_RATE..V_LATCH
S_SPEED         EQU 0x91C1
S_SYNC          EQU 0x91C2
S_LASTRATE      EQU 0x91C3
S_LATCH         EQU 0x91C4
S_LEN           EQU 0x91C5      ; steps recorded
S_FRESH         EQU 0x91C6      ; 1 = Rec chosen, the next key / REST starts a new sequence
S_PTIE          EQU 0x91C7      ; TIE pressed: the next step is tied
S_CHN           EQU 0x91C8      ; paraphonic chord being recorded: notes so far
S_CHORD         EQU 0x91C9      ; ... (3)
S_VKEY          EQU 0x91CC      ; key that plays the sequence (velocity)
S_REF           EQU 0x91CD      ; first recorded note (0xFF = none yet)
S_RSTAT         EQU 0x91CE      ; bottom row of the page: 0 -, 1 REST, 2 TIE
M_ARG           EQU 0x91CF      ; argument passed through call_d6
S_PREV          EQU 0x91D0      ; 16-byte key bitmap seen last time (Rec)
S_T             EQU 0x91E0      ; notes of the step being played (3)
S_FLG           EQU 0x91E3
S_TXT           EQU 0x91E4      ; status text (20 chars, last with bit 7)
S_NEWL          EQU 0x91F8      ; new keys in this scan (4)
S_NEWC          EQU 0x91FC
S_OTH           EQU 0x91FD      ; keys held that are not new
S_HELD          EQU 0x91FE      ; any key held
S_SW            EQU 0x91FF      ; sequencer Swing 0..100 % (50 = straight)
S_GATE          EQU 0x99CD      ; sequencer Gate: 0 = Off, 1..100 %
CC_DIRTY        EQU 0x99CF      ; cc_run: something changed (redraw)

        PAGE D6
        ORG 0xF000
; =====================================================================
;  Edit page: Arpeggiator
; =====================================================================
m_enter:
        SET 0,(IX+0x2e)
        LD (IX+0x34),0
        JP draw_all

m_exit: JP FW_EDITLIST

m_cursor:
        LD A,(IX+0x34)
mc_nx:  INC A
        CP 8                            ; 8 fields; the page scrolls (7 rows)
        JR C,mc_set
        XOR A
mc_set: LD (IX+0x34),A
        JP draw_all

m_minus:
        LD B,0xFF
        JR m_change
m_plus: LD B,1
m_change:
        LD A,(IX+0x34)
        CP 6
        JP Z,ch_swing
        CP 7
        JP Z,ch_gate
        OR A
        JP Z,ch_on
        DEC A
        JP Z,ch_mode
        DEC A
        JP Z,ch_oct
        DEC A
        JP Z,ch_rate                    ; Rate: division when synced, else BPM
        DEC A
        JP NZ,ch_latch
        ; --- Tempo Sync
        LD A,B
        INC A                           ; 0 for -1, 2 for +1
        JP Z,cs_off
        LD A,(V_SYNC)
        OR A
        JP NZ,ch_done
        LD A,1
        LD (V_SYNC),A
        LD A,(V_LASTRATE)
        LD (V_RATE),A
        JP ch_clock
cs_off: LD A,(V_SYNC)
        OR A
        JP Z,ch_done
        XOR A
        LD (V_SYNC),A
        LD A,(V_RATE)
        CP 7
        JR NC,cs_keep
        LD (V_LASTRATE),A
cs_keep:
        LD A,7
        LD (V_RATE),A
ch_clock:
        CALL clock_config
        JP ch_done
ch_on:  LD A,B
        INC A
        JP Z,co_off
        LD A,(S_MODE)                   ; arp On ends sequencer Rec / Play
        OR A
        LD A,0
        CALL NZ,sq_setmode
        LD A,1
        JR co_set
co_off: XOR A
co_set: LD HL,V_ON
        CP (HL)
        JP Z,ch_done
        LD (HL),A
        CALL scan_reset
        SET 7,(IX-0x68)                 ; let the note routine take over
        OR A
        JP NZ,ch_done
        LD A,(V_RUN)                    ; switched off while running
        OR A
        CALL NZ,arp_stop
        JP ch_done
ch_mode:
        LD HL,V_MODE
        LD C,4
        JR ch_clamp
ch_oct: LD HL,V_OCT
        LD C,2
        JR ch_clamp
ch_rate:
        LD A,(V_SYNC)
        OR A
        JR Z,ch_speed                   ; not synced: the row is the Speed in BPM
        LD HL,V_RATE
        LD C,6
        CALL clamp_add
        LD A,(HL)
        LD (V_LASTRATE),A
        JP ch_done
ch_speed:
        CALL speed_get
        ADD A,B
        CP 20
        JP C,ch_done
        CP 241
        JP NC,ch_done
        CALL speed_set
        JP ch_done
ch_clamp:
        CALL clamp_add
ch_done:
        CALL FW_DISPTIMEOUT
        JP draw_all

; --- Latch: -1 = Off, +1 = On
ch_latch:
        LD A,B
        INC A
        JR Z,cl_set                     ; A = 0 for -1
        LD A,1
cl_set: LD HL,V_LATCH
        CP (HL)
        JP Z,ch_done
        LD (HL),A
        CALL scan_reset                 ; rebuild the pattern from the keys held now
        SET 7,(IX-0x68)
        JP ch_done

; --- Gate Off, 1..100 %
ch_gate:
        LD HL,V_GATE
        LD C,100
        CALL clamp_add
        CALL clock_config               ; new gate-off points
        JP ch_done
; --- Swing 0..100 %
ch_swing:
        LD HL,V_SW
        LD C,100
        CALL clamp_add
        CALL clock_config               ; new step lengths; MIDI sync may need the timer
        JP ch_done

; clamp_add: (HL) += B (B = +1 or 0xFF), limited to 0..C
clamp_add:
        LD A,(HL)
        ADD A,B
        BIT 7,A
        RET NZ                          ; below 0
        CP C
        JR Z,ca_ok
        RET NC                          ; above max
ca_ok:  LD (HL),A
        RET

; ---------------------------------------------------------------------
; Drawing. Row 0 title; rows 1..7 show 7 of the 8 fields, scrolled so the
; cursor is visible. Labels x=2 (12 wide), values x=80.
; ---------------------------------------------------------------------
; a_top: A = first field shown (the 7 rows end at the cursor once it is past row 7)
a_top:  LD A,(IX+0x34)
        SUB 6
        RET NC
        XOR A
        RET

draw_all:
        LD HL,s_title
        LD BC,0x0080
        RST FW_PRINTSTR
        CALL a_top
        LD E,A                          ; E = field, B = row
        LD B,1
dl_lp:  PUSH BC
        PUSH DE
        LD A,E
        LD HL,s_labels
        LD D,A
        OR A
        JR Z,dl_go
dl_adv: LD A,L
        ADD A,12
        LD L,A
        JR NC,dl_nc
        INC H
dl_nc:  DEC D
        JR NZ,dl_adv
dl_go:  LD C,2
        RST FW_PRINTSTR
        POP DE
        POP BC
        PUSH BC
        PUSH DE
        CALL draw_value
        POP DE
        POP BC
        INC E
        INC B
        LD A,B
        CP 8
        JR NZ,dl_lp
        RET

; draw_value: E = field 0..7, B = row
draw_value:
        LD C,80
        LD A,(IX+0x34)
        CP E
        JR NZ,dvv_n
        SET 7,C                         ; highlight the selected field
dvv_n:  LD A,E
        OR A
        JR NZ,dv1
        LD A,(V_ON)
        LD HL,s_offon
        JR dv_str
dv1:    DEC A
        JR NZ,dv2
        LD A,(V_MODE)
        LD HL,s_modes
        JR dv_str
dv2:    DEC A
        JR NZ,dv3
        LD A,(V_OCT)
        LD HL,s_octs
        JR dv_str
dv3:    DEC A
        JR NZ,dv5
        LD A,(V_SYNC)                   ; Rate: synced -> 1/1..1/64, else Speed in BPM
        OR A
        JR Z,dv3n
        LD A,(V_RATE)
        LD HL,s_rates
        JR dv_str
dv3n:   PUSH BC
        CALL speed_get
        POP BC
        JP bpm_print
dv5:    LD A,E                          ; 4 Tempo Sync, 5 Latch, 6 Swing, 7 Gate
        CP 5
        LD A,(V_SYNC)
        JR C,dv5s
        LD A,(V_LATCH)
        JR Z,dv5s
        LD A,E
        CP 7
        LD A,(V_SW)
        JP C,sw_print
        LD A,(V_GATE)
        JP gt_print
dv5s:   LD HL,s_offon
; dv_str: print 7-char entry A of table HL
dv_str: LD D,A
        OR A
        JR Z,ds_go
        LD A,L
ds_adv: ADD A,7
        JR NC,ds_nc
        INC H
ds_nc:  DEC D
        JR NZ,ds_adv
        LD L,A
ds_go:  RST FW_PRINTSTR
        RET


; ---- Arpeggiator page strings (also used by the sequencer page)
s_title:  DB " EDIT Arpeggiator    "^
s_labels: DB "Arpeggiator "^             ; 12 wide: the rows scroll
          DB "Mode        "^
          DB "Octave      "^
          DB "Rate        "^
          DB "Tempo Sync  "^
          DB "Latch       "^
          DB "Swing       "^
          DB "Gate        "^
s_offon:  DB "Off    "^
          DB "On     "^
s_modes:  DB "Up     "^
          DB "Down   "^
          DB "Up&Down"^
          DB "Random "^
          DB "Assign "^
s_octs:   DB "1      "^
          DB "2      "^
          DB "3      "^
s_rates:  DB "1/1    "^
          DB "1/2    "^
          DB "1/4    "^
          DB "1/8    "^
          DB "1/16   "^
          DB "1/32   "^
          DB "1/64   "^
          DB "Free   "^
s_bpm:    DB "BPM"^

; =====================================================================
;  Edit page: Step Sequencer
;  Rows: 0 title, 1 Mode, 2 Rate, 3 Speed, 4 Tempo Sync, 5 Latch, 7 status
; =====================================================================
sq_enter:
        CALL sq_init
        SET 0,(IX+0x2e)
        LD (IX+0x34),0
        JP sq_draw_all

sq_exit:
        JP FW_EDITLIST

sq_cursor:
        CALL sq_init
        LD A,(IX+0x34)
scu_nx: INC A
        CP 6
        JR C,scu_set
        XOR A
scu_set:
        LD (IX+0x34),A
        JP sq_draw_all

sq_minus:
        LD B,0xFF
        JR sq_change
sq_plus:
        LD B,1
sq_change:
        CALL sq_init
        LD A,(IX+0x34)
        OR A
        JR Z,sc_mode
        DEC A
        JR Z,sc_rate                    ; Rate: division when synced, else BPM
        DEC A
        JR Z,sc_sync
        DEC A
        JR Z,sc_latch
        DEC A
        JR Z,sc_swing
        LD HL,S_GATE                    ; --- Gate Off, 1..100 %
        LD C,100
        CALL clamp_add
        CALL clock_config
        JP sc_done
sc_latch:
        ; --- Latch: -1 = Off, +1 = On
        LD A,B
        INC A
        JR Z,scl_set
        LD A,1
scl_set:
        LD HL,S_LATCH
        CP (HL)
        JP Z,sc_done
        LD (HL),A
        LD A,(S_ACT)
        OR A
        JP Z,sc_done
        CALL scan_reset                 ; rebuild from the keys held now
        SET 7,(IX-0x68)
        JP sc_done
sc_swing:
        LD HL,S_SW
        LD C,100
        CALL clamp_add
        CALL clock_config
        JP sc_done
sc_mode:
        LD A,(S_MODE)
        ADD A,B
        CP 3
        JR NC,sc_done                   ; Off .. Play
        CALL sq_setmode
        JP sc_done
sc_rate:
        LD A,(S_SYNC)
        OR A
        JR Z,sc_speed                   ; not synced: the row is the Speed in BPM
        LD HL,S_RATE
        LD C,5                          ; 1/1 .. 1/32
        CALL clamp_add
        LD A,(HL)
        LD (S_LASTRATE),A
        JP sc_done
sc_speed:
        CALL sq_speed_get
        ADD A,B
        CP 20
        JP C,sc_done
        CP 241
        JP NC,sc_done
        CALL sq_speed_set
        JP sc_done
sc_sync:
        LD A,B
        INC A
        JR Z,scs_off
        LD A,(S_SYNC)
        OR A
        JP NZ,sc_done
        LD A,1
        LD (S_SYNC),A
        LD A,(S_LASTRATE)
        LD (S_RATE),A
        JR sc_clk
scs_off:
        LD A,(S_SYNC)
        OR A
        JP Z,sc_done
        XOR A
        LD (S_SYNC),A
        LD A,(S_RATE)
        CP 7
        JR NC,scs_k
        LD (S_LASTRATE),A
scs_k:  LD A,7
        LD (S_RATE),A
sc_clk: CALL clock_config
sc_done:
        CALL FW_DISPTIMEOUT
        JP sq_draw_all

; sq_init: first use since power-on: empty sequence, default settings
sq_init:
        LD A,(S_INIT)
        OR A
        RET NZ
        PUSH BC
        PUSH HL
        LD HL,SQ_STEPS
        LD B,0x80
si_lp:  LD (HL),0
        INC HL
        DJNZ si_lp
        LD A,120
        LD (S_SPEED),A
        LD A,7
        LD (S_RATE),A                   ; Free
        LD A,3
        LD (S_LASTRATE),A               ; 1/8
        LD A,50
        LD (S_SW),A                     ; Swing: straight
        LD (S_GATE),A                   ; Gate: half a step
        LD A,0xFF
        LD (S_REF),A
        LD A,1
        LD (S_INIT),A
        POP HL
        POP BC
        RET

; sq_setmode: A = new mode (0 Off, 1 Rec, 2 Play)
sq_setmode:
        LD HL,S_MODE
        CP (HL)
        RET Z
        LD B,(HL)                       ; old
        LD (HL),A
        LD C,A                          ; new
        LD A,B
        CP 2
        JR NZ,sm_1
        XOR A                           ; leaving Play
        LD (S_ACT),A
        PUSH BC
        CALL sm_stop
        POP BC
sm_1:   LD A,C
        OR A
        RET Z
        LD A,(V_ON)                     ; Rec / Play: the arpeggiator goes off
        OR A
        JR Z,sm_2
        XOR A
        LD (V_ON),A
        PUSH BC
        CALL sm_stop
        POP BC
sm_2:   LD A,C
        CP 2
        JR Z,sm_play
        LD A,1                          ; Rec: the next key / REST starts over
        LD (S_FRESH),A
        XOR A
        LD (S_PTIE),A
        LD (S_CHN),A
        LD (S_RSTAT),A
        LD HL,KEYS_LOCAL                ; keys already down are not recorded
        LD DE,S_PREV
        LD B,16
sm_k:   LD A,(HL)
        SET 5,L
        OR (HL)
        RES 5,L
        LD (DE),A
        INC HL
        INC DE
        DJNZ sm_k
        RET
sm_play:
        LD A,1
        LD (S_ACT),A
        XOR A
        LD (S_HOLD),A
        LD (V_RUN),A
        CALL scan_reset
        SET 7,(IX-0x68)                 ; the note routine starts it if keys are held
        RET
sm_stop:
        LD A,(V_RUN)
        OR A
        JP NZ,arp_stop
        JP clock_config

; ---- Speed (the internal MIDI clock's BPM while it runs, like the arp)
sq_speed_get:
        BIT 4,(IX+0x36)
        JR NZ,sg_i
        LD A,(S_SPEED)
        LD (M_ARG),A
        RET
sg_i:   LD A,(INT_BPM)
        ADD A,20
        LD (M_ARG),A
        RET
sq_speed_set:                           ; A = BPM 20..240
        BIT 4,(IX+0x36)
        JP NZ,speed_set                 ; internal clock: shared with the arp
        LD (S_SPEED),A
        LD A,(S_ACT)
        OR A
        RET Z
        LD A,(V_OWN)
        DEC A
        RET NZ
        JP prt1_program


; ---------------------------------------------------------------------
; Sequencer page drawing
; ---------------------------------------------------------------------
sq_draw_all:
        LD HL,s_sq_title
        LD BC,0x0080
        RST FW_PRINTSTR
        LD A,(IX+0x34)                  ; rows 1-6 show 6 of the 7 fields
        SUB 5
        JR NC,sqa_t
        XOR A
sqa_t:  LD E,A                          ; E = field, B = row
        LD B,1
sql_lp: PUSH BC
        PUSH DE
        LD HL,s_sq_labels
        LD D,E
        INC D
sql_ad: DEC D
        JR Z,sql_go
        LD A,L
        ADD A,12
        LD L,A
        JR NC,sql_ad
        INC H
        JR sql_ad
sql_go: LD C,2
        RST FW_PRINTSTR
        POP DE
        POP BC
        PUSH BC
        PUSH DE
        CALL sq_draw_value
        POP DE
        POP BC
        INC E
        INC B
        LD A,B
        CP 7
        JR NZ,sql_lp
        JP sq_status

; sq_draw_value: E = field 0..5, B = row
sq_draw_value:
        LD C,80
        LD A,(IX+0x34)
        CP E
        JR NZ,sqd_n
        SET 7,C
sqd_n:  LD A,E
        OR A
        JR NZ,sqd1
        LD A,(S_MODE)
        LD HL,s_sq_modes
        JP dv_str
sqd1:   DEC A
        JR NZ,sqd3
        LD A,(S_SYNC)                   ; Rate: synced -> 1/1..1/32, else Speed in BPM
        OR A
        JR Z,sqd1n
        LD A,(S_RATE)
        LD HL,s_rates
        JP dv_str
sqd1n:  PUSH BC
        CALL sq_speed_get
        POP BC
        JP bpm_print
sqd3:   LD A,E                          ; 2 Tempo Sync, 3 Latch, 4 Swing, 5 Gate
        CP 3
        LD A,(S_SYNC)
        JR C,sqd3s
        LD A,(S_LATCH)
        JR Z,sqd3s
        LD A,E
        CP 5
        LD A,(S_SW)
        JP C,sw_print
        LD A,(S_GATE)
        JP gt_print
sqd3s:  LD HL,s_offon
        JP dv_str

; sq_status: row 7.  Rec: "REC nn / nn" + " REST" / " TIE";  else "Steps nn"
sq_status:
        CALL seq_page
        RET Z
        LD HL,S_TXT
        LD B,20
sst_cl: LD (HL),0x20
        INC HL
        DJNZ sst_cl
        LD DE,S_TXT
        LD A,(S_MODE)
        DEC A
        JR Z,sst_rec
        LD HL,s_steps
        CALL sq_cpy
        LD A,(S_LEN)
        CALL sq_num
        JR sst_out
sst_rec:
        LD HL,s_rec
        CALL sq_cpy
        LD A,(S_FRESH)
        OR A
        LD A,(S_LEN)
        JR Z,sst_n1
        LD A,0xFF                       ; nothing recorded yet: "--"
sst_n1: PUSH AF
        CALL sq_num
        LD HL,s_of
        CALL sq_cpy
        POP AF
        CALL sq_num
        LD A,(S_FRESH)
        OR A
        JR NZ,sst_out
        LD A,(S_PTIE)
        OR A
        LD HL,s_tie
        JR NZ,sst_tag
        LD A,(S_RSTAT)
        OR A
        JR Z,sst_out
        DEC A
        LD HL,s_rest
        JR Z,sst_tag
        LD HL,s_tie
sst_tag:
        CALL sq_cpy
sst_out:
        LD HL,S_TXT+19
        SET 7,(HL)
        LD HL,S_TXT
        LD BC,0x0702
        RST FW_PRINTSTR
        RET

; sq_cpy: copy the bit-7-terminated string at HL to DE (without the bit)
sq_cpy: LD A,(HL)
        AND 0x7F
        LD (DE),A
        INC DE
        BIT 7,(HL)
        INC HL
        JR Z,sq_cpy
        RET
; sq_num: two digits of A (0-99) at DE; 0xFF = "--"
sq_num: CP 0xFF
        JR NZ,sqn_d
        LD A,0x2D
        LD (DE),A
        INC DE
        LD (DE),A
        INC DE
        RET
sqn_d:  LD C,0x2F
sqn_t:  INC C
        SUB 10
        JR NC,sqn_t
        ADD A,0x3A
        EX DE,HL
        LD (HL),C
        INC HL
        LD (HL),A
        INC HL
        EX DE,HL
        RET

; ---------------------------------------------------------------------
; Recording (from an_pre: Rec, page on screen, every note-routine pass)
; ---------------------------------------------------------------------
seq_rec:
        CALL sq_init
        XOR A
        LD (S_NEWC),A
        LD (S_OTH),A
        LD (S_HELD),A
        LD HL,KEYS_LOCAL
        LD DE,S_PREV
        LD C,0                          ; note number of bit 0
sr_byte:
        LD A,(HL)
        SET 5,L
        OR (HL)                         ; + MIDI-held notes
        RES 5,L
        PUSH HL
        LD H,A                          ; H = cur
        LD A,(DE)
        CPL
        AND H
        LD L,A                          ; L = new
        LD A,H
        LD (DE),A
        OR A
        JR Z,sr_nh
        LD A,1
        LD (S_HELD),A
sr_nh:  LD A,L
        CPL
        AND H
        JR Z,sr_no
        LD A,1
        LD (S_OTH),A                    ; a key held that is not new
sr_no:  LD A,L
        OR A
        JR Z,sr_nx
        LD B,8
sr_bit: SRL L
        JR NC,sr_b0
        LD A,(S_NEWC)                   ; collect (up to 4 per scan)
        CP 4
        JR NC,sr_b0
        PUSH HL
        LD HL,S_NEWL
        ADD A,L
        LD L,A
        LD (HL),C
        LD HL,S_NEWC
        INC (HL)
        POP HL
sr_b0:  INC C
        DJNZ sr_bit
        LD A,C
        SUB 8
        LD C,A
sr_nx:  POP HL
        LD A,C
        ADD A,8
        LD C,A
        INC HL
        INC DE
        BIT 7,C
        JR Z,sr_byte
        ; --- new keys
        LD A,(S_NEWC)
        OR A
        JR Z,sr_rel
        LD B,A
        LD HL,S_NEWL
sr_new: PUSH BC
        PUSH HL
        LD A,(HL)
        BIT 2,(IX+2)
        JR NZ,sr_para
        LD (S_T),A                      ; mono: one step per key
        LD HL,S_T
        LD B,1
        LD A,(S_OTH)                    ; legato (previous key still down) = tie
        LD C,A
        LD A,(S_PTIE)
        OR C
        CALL rec_step
        LD A,1
        LD (S_OTH),A                    ; the next new key in this scan is legato too
        JR sr_nn
sr_para:
        LD C,A                          ; chord: add, more than 3 -> oldest two + newest
        LD A,(S_CHN)
        CP 3
        JR C,sr_pa
        LD A,2
        JR sr_ps
sr_pa:  INC A
        LD (S_CHN),A
        DEC A
sr_ps:  LD HL,S_CHORD
        ADD A,L
        LD L,A
        LD (HL),C
sr_nn:  POP HL
        POP BC
        INC HL
        DJNZ sr_new
sr_rel: ; paraphonic: the chord is recorded when every key is up
        BIT 2,(IX+2)
        RET Z
        LD A,(S_HELD)
        OR A
        RET NZ
        LD A,(S_CHN)
        OR A
        RET Z
        LD B,A
        XOR A
        LD (S_CHN),A
        LD HL,S_CHORD
        CALL sq_sort
        LD A,(S_PTIE)
        JP rec_step

; rec_step: HL -> B notes (1-3, ascending), A = tie wanted
rec_step:
        LD (S_FLG),A
        CALL sq_fresh
        LD A,(S_LEN)
        CP 16
        RET NC                          ; full
        OR A
        JR Z,rs_nt                      ; the first step can't be tied
        PUSH HL
        DEC A
        CALL sq_ptr
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        POP HL
        AND 3
        JR NZ,rs_t                      ; previous step a rest: no tie
rs_nt:  XOR A
        LD (S_FLG),A
rs_t:   LD A,(S_REF)
        INC A
        JR NZ,rs_r
        LD A,(HL)
        LD (S_REF),A                    ; the note that lands on the playing key
rs_r:   LD C,B                          ; C = notes
        PUSH HL
        LD A,(S_LEN)
        CALL sq_ptr
        EX DE,HL                        ; DE -> step
        POP HL
        PUSH BC
        LD BC,3                         ; (unused slots are never read)
        LDIR
        POP BC
        LD A,(S_FLG)
        OR A
        LD A,C                          ; flags: note count + tie
        JR Z,rs_f
        OR 0x80
rs_f:   LD (DE),A
        LD HL,S_LEN
        INC (HL)
        LD A,(S_FLG)
        OR A
        JR Z,rs_s
        LD A,2
rs_s:   LD (S_RSTAT),A
        XOR A
        LD (S_PTIE),A
        JP sq_status

; sq_fresh: the first key / REST after choosing Rec clears the sequence
sq_fresh:
        LD A,(S_FRESH)
        OR A
        RET Z
        XOR A
        LD (S_FRESH),A
        LD (S_LEN),A
        DEC A
        LD (S_REF),A
        RET

; REST (MASTER while recording)
sq_rest:
        CALL sq_init
        CALL sq_fresh
        LD A,(S_LEN)
        CP 16
        RET NC
        CALL sq_ptr
        LD B,4
srs_cl: LD (HL),0
        INC HL
        DJNZ srs_cl
        LD HL,S_LEN
        INC (HL)
        XOR A
        LD (S_PTIE),A
        INC A
        LD (S_RSTAT),A
        JP sq_status

; TIE (EDIT while recording): the next step is tied to the note before it
sq_tie: CALL sq_init
        LD A,(S_FRESH)
        OR A
        RET NZ
        LD A,(S_LEN)
        OR A
        RET Z
        DEC A
        CALL sq_ptr
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        AND 3
        RET Z                           ; after a rest there is nothing to tie
        LD A,(S_PTIE)
        XOR 1
        LD (S_PTIE),A
        XOR A
        LD (S_RSTAT),A
        JP sq_status

; sq_ptr: HL -> step A
sq_ptr: ADD A,A
        ADD A,A
        LD HL,SQ_STEPS
        ADD A,L
        LD L,A
        RET

; sq_sort: sort B (1-3) bytes at HL ascending. Keeps HL, B.
sq_sort:
        LD A,B
        CP 2
        RET C
        CALL sort_2
        LD A,B
        CP 3
        RET C
        INC HL
        CALL sort_2
        DEC HL
sort_2: LD A,(HL)
        INC HL
        CP (HL)
        JR C,so_ok
        LD C,(HL)
        LD (HL),A
        DEC HL
        LD (HL),C
        RET
so_ok:  DEC HL
        RET

; ---------------------------------------------------------------------
; Playback: one step (from do_step via ds_hook, main loop)
; ---------------------------------------------------------------------
seq_step:
        XOR A
        LD (S_HOLD),A
        LD A,(S_LEN)
        OR A
        RET Z                           ; nothing recorded
        LD B,A
        LD A,(V_STEP)
        INC A
        CP B
        JR C,ss_pos
        XOR A
ss_pos: LD (V_STEP),A
        LD C,A
        LD A,(V_SILENT)                 ; zero-length step (swing 0 / 100 %)
        OR A
        RET NZ
        LD A,C
        LD C,A
        INC A                           ; the step after this one
        CP B
        JR C,ss_nx
        XOR A
ss_nx:  CALL sq_ptr
        INC HL
        INC HL
        INC HL
        LD D,(HL)                       ; its flags
        LD A,C
        CALL sq_ptr
        PUSH HL
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        POP HL
        LD (S_FLG),A
        AND 3
        JP Z,gate_off                   ; rest (and MIDI note-offs)
        LD B,A                          ; B = notes
        BIT 7,D
        JR Z,ss_h0
        LD A,1
        LD (S_HOLD),A                   ; next step tied: no gate-off this step
ss_h0:  ; the newest held key transposes: first recorded note -> that key
        LD A,(V_OCNT)
        OR A
        LD A,(S_REF)
        JR Z,ss_key
        LD A,(V_OCNT)
        DEC A
        PUSH HL
        LD HL,V_ORDER
        ADD A,L
        LD L,A
        LD A,(HL)
        POP HL
ss_key: LD (S_VKEY),A
        PUSH HL
        LD HL,S_REF
        SUB (HL)
        POP HL
        LD C,A                          ; C = transposition (signed)
        LD DE,S_T
        PUSH BC
ss_tr:  LD A,(HL)
        ADD A,C
        BIT 7,C
        JR NZ,ss_neg
ss_hi:  CP 128
        JR C,ss_ok
        SUB 12
        JR ss_hi
ss_neg: BIT 7,A
        JR Z,ss_ok
        ADD A,12
        JR ss_neg
ss_ok:  LD (DE),A
        INC HL
        INC DE
        DJNZ ss_tr
        POP BC
        LD HL,S_T
        CALL sq_sort
        PUSH BC
        CALL mx_step                    ; MIDI
        POP BC
        BIT 2,(IX+2)
        JR NZ,ss_para
        LD A,(S_T)                      ; mono: the lowest note
        JP play
ss_para:                                ; paraphonic: chord (one note = all oscillators)
        LD HL,S_T
        LD DE,P_N
        LD C,B
        PUSH BC
        LD B,0
        LDIR
        POP BC
        LD A,B
        JP pn_have


; ---------------------------------------------------------------------
; MIDI out
; ---------------------------------------------------------------------
; mx_step: S_T = B notes of this step, S_FLG bit 7 = tied.
; Not tied: all off, then on. Tied: new notes on first, then the old ones off
; (legato; a note held across the tie is not re-sent).
mx_step:
        CALL g_gate
        OR A
        JP Z,mx_off                     ; Gate Off: no notes
        LD HL,M_LIST
        LD DE,M_OLD
        LD A,(M_CNT)
        LD (M_OCNT),A
        PUSH BC
        LD BC,3
        LDIR
        POP BC
        XOR A                           ; notes still on (a tie, or Gate 100 %) are kept,
        LD (M_CNT),A                    ; new ones go out first, then the old ones off
        LD A,(S_VKEY)
        LD L,A
        CALL mx_vel
        LD E,A                          ; E = velocity
        LD HL,S_T
ms_on:  LD A,(HL)
        LD C,A
        PUSH HL
        PUSH BC
        LD HL,M_LIST                    ; already in this step's list?
        LD A,(M_CNT)
        LD B,A
        LD A,C
        CALL in_list
        JR Z,ms_nx
        LD HL,M_OLD                     ; on since before the tie?
        LD A,(M_OCNT)
        LD B,A
        LD A,C
        CALL in_list
        JR NZ,ms_send
        CALL mx_keep
        JR ms_nx
ms_send:
        CALL mx_on
ms_nx:  POP BC
        POP HL
        INC HL
        DJNZ ms_on
        ; old notes not in this step: off
        LD A,(M_OCNT)
        OR A
        RET Z
        LD B,A
        LD HL,M_OLD
ms_off: LD A,(HL)
        PUSH HL
        PUSH BC
        LD C,A
        LD HL,M_LIST
        LD A,(M_CNT)
        LD B,A
        LD A,C
        CALL in_list
        LD A,C
        CALL NZ,mx_offn
        POP BC
        POP HL
        INC HL
        DJNZ ms_off
        RET

; in_list: Z if A is among the B bytes at HL (B may be 0)
in_list:
        INC B
        DEC B
        JR Z,il_no
il_lp:  CP (HL)
        RET Z
        INC HL
        DJNZ il_lp
il_no:  OR 1                            ; NZ
        RET

; mx_vel: A = MIDI velocity for VELO_TABLE entry L (table / 2, at least 1)
mx_vel: LD H,VELO_TABLE >> 8
        LD A,(HL)
        RRCA
        AND 0x7F
        RET NZ
        INC A
        RET

; mx_keep: C = note still on from before the tie: keep it in M_LIST
mx_keep:
        LD A,(M_CNT)
        CP 3
        RET NC
        LD HL,M_LIST
        ADD A,L
        LD L,A
        LD (HL),C
        LD HL,M_CNT
        INC (HL)
        RET

; mx_on: C = note, E = velocity: note-on (when note out is enabled), into M_LIST
mx_on:  LD A,(MIDI_EN)
        BIT 3,A
        RET Z
        LD A,(M_CNT)
        CP 3
        RET NC
        CALL mx_keep
        LD A,(MIDI_CH)
        AND 0x0F
        OR 0x90
        CALL FW_MIDI_STAT
        LD A,C
        CALL FW_MIDI_DATA
        LD A,E
        JP FW_MIDI_DATA

; mx_offn: A = note: note-off
mx_offn:
        PUSH AF
        LD A,(MIDI_CH)
        AND 0x0F
        OR 0x80
        CALL FW_MIDI_STAT
        POP AF
        CALL FW_MIDI_DATA
        LD A,0x40
        JP FW_MIDI_DATA

; mx_off: note-offs for everything in M_LIST (from m_off / gate_off)
mx_off: PUSH BC
        PUSH HL
        LD A,(M_CNT)
        OR A
        JR Z,mo_x
        LD B,A
        LD HL,M_LIST
mo_lp:  LD A,(HL)
        CALL mx_offn
        INC HL
        DJNZ mo_lp
mo_x:   XOR A
        LD (M_CNT),A
        POP HL
        POP BC
        RET

; mx_arp: arp step, M_ARG = note (from play_m): previous note off, this one on
mx_arp: LD A,(M_ARG)                   ; one note, through mx_step (legato at Gate 100 %)
        LD (S_T),A
        LD (S_VKEY),A                   ; (read only while the sequencer plays)
        LD B,1
        JP mx_step

; ---------------------------------------------------------------------
; len_calc: step lengths for the engine's rate and swing (from len_upd, main
; loop). A pair of steps is 96 << k subticks (k = 6 - rate; Free: k = 2).
; On-beat = round(pair * swing / 100) = round(24 * swing << k / 25).
; ---------------------------------------------------------------------
len_calc:
        PUSH BC
        PUSH DE
        PUSH HL
        CALL g_rate
        LD (V_LKEYR),A
        LD B,2                          ; Free = 1/16 of Speed
        CP 7
        JR Z,lc_k
        NEG
        ADD A,6
        LD B,A                          ; k = 6 - rate
lc_k:   CALL g_swing
        LD (V_LKEYS),A
        LD L,A                          ; HL = 24 * swing
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD D,H
        LD E,L
        ADD HL,HL
        ADD HL,DE
        LD C,0xFF                       ; q = HL / 25, remainder in L
lc_q:   INC C
        LD DE,25
        OR A
        SBC HL,DE
        JR NC,lc_q
        ADD HL,DE                       ; L = remainder 0..24
        LD E,C
        LD D,0                          ; DE = q
        LD H,0
        LD A,B
        OR A
        JR Z,lc_s0
lc_sh:  SLA E                           ; q << k, remainder << k
        RL D
        ADD HL,HL
        DJNZ lc_sh
lc_s0:  PUSH DE
        LD DE,12                        ; + round(remainder << k / 25)
        ADD HL,DE
        LD C,0xFF
lc_r:   INC C
        LD DE,25
        OR A
        SBC HL,DE
        JR NC,lc_r
        POP HL
        LD B,0
        ADD HL,BC                       ; HL = on-beat length
        CALL g_rate
        LD DE,96                        ; pair = 96 << k
        CP 7
        LD B,2
        JR Z,lc_p
        NEG
        ADD A,6
        LD B,A
lc_p:   INC B
        DEC B
        JR Z,lc_p0
lc_pl:  SLA E
        RL D
        DJNZ lc_pl
lc_p0:  EX DE,HL
        OR A
        SBC HL,DE                       ; off-beat = pair - on-beat
        PUSH HL                         ; off-beat length
        PUSH DE                         ; on-beat length
        CALL g_gate
        LD (V_LKEYG),A
        CALL gate_pt                    ; HL = on-beat gate-off point (DE = on-beat)
        LD B,H
        LD C,L
        POP DE
        EX (SP),HL                      ; HL = off-beat length, stack: (junk)
        EX DE,HL                        ; DE = off-beat, HL = on-beat
        EX (SP),HL                      ; stack: on-beat
        PUSH DE                         ; stack: on-beat, off-beat
        CALL g_gate                     ; (gate_pt used A)
        CALL gate_pt                    ; HL = off-beat gate-off point
        POP DE                          ; off-beat length
        EX (SP),HL                      ; HL = on-beat length, stack: off-beat point
        DI
        LD (V_LON),HL
        LD (V_LOFF),DE
        LD (V_GON),BC
        POP HL
        LD (V_GOFFB),HL
        EI
        POP HL
        POP DE
        POP BC
        RET

; gate_pt: HL = gate-off point for a step of DE subticks at Gate A %:
; DE * A / 100, at least 1; 0xFFFF (never) for Gate 100 %, Gate Off or a
; zero-length step. Keeps BC, DE.
gate_pt:
        LD HL,0xFFFF
        OR A
        RET Z                           ; Gate Off: the gate never opens anyway
        CP 100
        RET NC                          ; legato
        INC D
        DEC D
        JR NZ,gp_go
        INC E
        DEC E
        RET Z                           ; zero-length step
gp_go:  PUSH BC
        LD B,A                          ; C:HL = DE * A
        LD C,0
        LD HL,0
gp_m:   ADD HL,DE
        JR NC,gp_mc
        INC C
gp_mc:  DJNZ gp_m
        LD B,24                         ; / 100: quotient into HL, remainder in A
        XOR A
gp_d:   ADD HL,HL
        RL C
        RLA
        CP 100
        JR C,gp_dn
        SUB 100
        INC L
gp_dn:  DJNZ gp_d
        LD A,H
        OR L
        JR NZ,gp_x
        INC L                           ; at least 1 subtick
gp_x:   POP BC
        RET

; bpm_print: A = BPM at B,C: "120 BPM", the field cleared first
bpm_print:
        PUSH AF
        PUSH BC
        LD HL,s_blank7
        RST FW_PRINTSTR
        POP BC
        POP AF
        PUSH BC
        CALL FW_PRINTNUM
        POP BC
        LD A,C
        ADD A,24
        LD C,A
        LD HL,s_bpm
        RST FW_PRINTSTR
        RET
s_blank7:    DB "       "^

; gt_print: A = gate 0..100: "Off" or "50%" (7 wide) at B,C
gt_print:
        OR A
        JP NZ,sw_print
        LD HL,s_offon                   ; "Off    "
        JP dv_str

; sw_print: A = 0..100: "50%" (7 wide) at B,C
sw_print:
        PUSH BC
        LD DE,S_TXT
        LD B,0                          ; no digit written yet
        LD C,100
        CALL sw_dig
        LD C,10
        CALL sw_dig
        ADD A,0x30
        LD (DE),A
        INC DE
        LD A,0x25                       ; %
        LD (DE),A
        INC DE
swp_pad:
        LD A,E
        CP (S_TXT+7) & 0xFF
        JR NC,swp_end
        LD A,0x20
        LD (DE),A
        INC DE
        JR swp_pad
swp_end:
        DEC DE
        LD A,(DE)
        OR 0x80
        LD (DE),A
        POP BC
        LD HL,S_TXT
        RST FW_PRINTSTR
        RET
; sw_dig: A = value, C = 100 or 10: write that digit unless it is a leading 0
sw_dig: LD H,0x30
swd_l:  CP C
        JR C,swd_e
        SUB C
        INC H
        JR swd_l
swd_e:  LD L,A
        LD A,H
        CP 0x30
        JR NZ,swd_w
        LD A,B
        OR A
        JR Z,swd_x
swd_w:  LD A,H
        LD (DE),A
        INC DE
        LD B,1
swd_x:  LD A,L
        RET

; =====================================================================
;  PRT1 setup and Speed (main loop / menus; moved out of the RAM engine)
; =====================================================================
RT_RELOAD       EQU 384                 ; 1.5 MHz / 384 = 3.9 kHz (a multiple of 16 for svc_prt1)
; ---------------------------------------------------------------------
; clock_config: which timer the engine needs (main loop / menu context).
;   Free, internal clock off:        own PRT1, 32 subticks per tick
;   MIDI sync, Swing not 50 % or Gate
;   not Off / 50 / 100 %:            own PRT1, 3.9 kHz measuring timer
;   otherwise:                       none (ticks come from the clocks)
; ---------------------------------------------------------------------
cc_main:
        CALL len_upd
        LD A,(V_RUN)
        OR A
        JR Z,cc_release
        CALL eng_on
        OR A
        JR Z,cc_release
        BIT 4,(IX+0x36)
        JR NZ,cc_release                ; internal MIDI clock owns PRT1
        CALL g_sync
        OR A
        LD A,1
        JR Z,cc_want
        CALL g_swing                    ; the timer is needed when an event can fall
        CP 50                           ; between F8s: Swing, or a Gate other than
        JR NZ,cc_t2                     ; Off / 50 % / 100 %
        CALL g_gate
        OR A
        JR Z,cc_release
        CP 50
        JR Z,cc_release
        CP 100
        JR Z,cc_release
cc_t2:  LD A,2
cc_want:
        LD HL,V_FINE
        CP (HL)
        JR NZ,cc_prog
        LD A,(V_OWN)
        DEC A
        RET Z                           ; already running that way
        LD A,(HL)
cc_prog:
        LD (HL),A
        CALL prt1_set
        LD A,1
        LD (V_OWN),A
        RET
cc_release:
        XOR A
        LD (V_DUEE),A
        LD A,(V_OWN)
        DEC A
        RET NZ                          ; not ours (2 = service timer)
        LD (V_OWN),A
        LD (V_FINE),A
        BIT 4,(IX+0x36)
        RET NZ                          ; the internal clock has PRT1 now: leave it running
        IN0 A,(0x10)
        AND 0x7D                        ; TDE1 off
        OUT0 (0x10),A
        RET

; prt1_program: Speed changed: reload PRT1 if it runs our Free clock
prt1_program:
        LD A,(V_OWN)
        DEC A
        RET NZ
        LD A,(V_FINE)
        DEC A
        RET NZ
        INC A
; prt1_set: A = 1: 32 subticks per tick at Speed; 2: 3.9 kHz (reload 384)
prt1_set:
        PUSH BC
        PUSH DE
        PUSH HL
        LD HL,RT_RELOAD
        DEC A
        JR NZ,ps_go
        CALL g_speed                    ; reload = BPM table entry x prescaler / 32
        SUB 20
        LD E,A
        LD D,0
        SLA E
        RL D
        LD HL,BPM_TABLE
        ADD HL,DE
        LD B,3                          ; prescaler 4: / 8
        CP 9
        JR C,ps_b
        INC B                           ; prescaler 2: / 16
        CP 0x26
        JR C,ps_b
        INC B                           ; / 32
ps_b:   CALL bpm_word
        EX DE,HL
        LD D,0
        LD E,1                          ; round: + half of the divisor
        LD A,B
ps_r:   SLA E
        RL D
        DEC A
        JR NZ,ps_r
        SRL D
        RR E
        ADD HL,DE
ps_sh:  SRL H
        RR L
        DJNZ ps_sh
ps_go:  DI
        IN0 A,(0x10)
        AND 0x7D
        OUT0 (0x10),A
        LD A,L
        OUT0 (0x16),A
        LD A,H
        OUT0 (0x17),A
        IN0 A,(0x10)
        OR 0x22                         ; TIE1 + TDE1
        OUT0 (0x10),A
        EI
        POP HL
        POP DE
        POP BC
        RET

speed_get:
        BIT 4,(IX+0x36)
        JR NZ,sg_int
        LD A,(V_SPEED)
        RET
sg_int: LD A,(INT_BPM)
        ADD A,20
        RET
speed_set:                              ; A = BPM 20..240
        BIT 4,(IX+0x36)
        JP NZ,ss_int                    ; internal clock: in RAM (the firmware switches F000)
        LD (V_SPEED),A
        LD A,(V_OWN)
        OR A
        RET Z
        JP prt1_program

; =====================================================================
;  MIDI control: apply the values recorded by the CC handlers
;  (main loop, from cc_poll). Switch settings split 0..127 into equal
;  bands; number settings scale 0..127 across their whole range.
; =====================================================================
cc_run: PUSH BC
        PUSH DE
        PUSH HL
        CALL sq_init                    ; sequencer settings exist before any are set
        XOR A
        LD (CC_DIRTY),A
        LD C,0                          ; C = setting
cr_lp:  LD HL,CC_PEND
        LD A,L
        ADD A,C
        LD L,A
        DI
        LD A,(HL)
        LD (HL),0xFF
        EI
        CP 0xFF
        JR Z,cr_nx
        LD B,A                          ; B = value 0..127
        PUSH BC
        LD A,C
        ADD A,A
        LD HL,cc_jump
        ADD A,L
        LD L,A
        JR NC,cr_nc
        INC H
cr_nc:  LD E,(HL)
        INC HL
        LD D,(HL)
        EX DE,HL
        LD A,B
        CALL cr_go
        POP BC
        LD A,1
        LD (CC_DIRTY),A
cr_nx:  INC C
        LD A,C
        CP CC_N
        JR C,cr_lp
        LD A,(CC_DIRTY)                 ; redraw the page if one of ours is on screen
        OR A
        CALL NZ,cr_redraw
        POP HL
        POP DE
        POP BC
        RET
cr_go:  JP (HL)

cr_redraw:
        BIT 1,(IX-0x57)                 ; Edit mode, inside an item
        RET NZ
        BIT 1,(IX-0x69)
        RET Z
        LD A,(EDIT_INDEX)
        CP ARP_ITEM
        JP Z,draw_all
        CP SEQ_ITEM
        JP Z,sq_draw_all
        LD HL,env_draw
        CP ENV_ITEM
        JP Z,call_d
        CP ENV_ITEM+1
        JP Z,call_d
        LD HL,pt_draw
        CP PT_ITEM
        JP Z,call_d
        RET

; band: A = value 0..127, C = choices -> A = 0..C-1
band:   LD D,A
        LD E,C
        MLT DE
        SLA E
        RL D
        LD A,D
        RET
; scale: A = value 0..127, C = top -> A = round(value * top / 127)
scale:  LD D,A
        LD E,C
        MLT DE
        LD HL,63
        ADD HL,DE
        LD C,127
        JP div_hl_c

; setting order = CC 89 upwards
cc_jump:
        DW ca_on, ca_mode, ca_oct, cb_rate, cb_sync, ca_latch, ca_swing, ca_gate    ; 89-96 (92, 93: arp + sequencer)
        DW cs_mode, cs_latch, cs_swing, cs_gate                                     ; 97-100
        DW cf_0, cf_1, cf_2, cf_3, cf_5, cf_4                                       ; 101-106 (Loop, then Reset)
        DW cv_0, cv_1, cv_2, cv_3, cv_5, cv_4                                       ; 107-112
        DW cc_beat                                                                  ; 113

; ---- Arpeggiator
ca_on:  LD C,2
        CALL band
        LD HL,V_ON
        CP (HL)
        RET Z
        OR A
        JR Z,cao_off
        LD A,(S_MODE)                   ; arp On ends sequencer Rec / Play
        OR A
        LD A,0
        CALL NZ,sq_setmode
        LD A,1
cao_off:
        LD (V_ON),A
        CALL scan_reset
        SET 7,(IX-0x68)
        OR A
        RET NZ
        LD A,(V_RUN)
        OR A
        RET Z
        JP arp_stop
ca_mode:
        LD C,5
        CALL band
        LD (V_MODE),A
        RET
ca_oct: LD C,3
        CALL band
        LD (V_OCT),A
        RET
ca_rate:                                ; like the Rate row: division if synced, else BPM
        LD B,A
        LD A,(V_SYNC)
        OR A
        LD A,B
        JR Z,ca_speed
        LD C,7                          ; 1/1 .. 1/64
        CALL band
        LD (V_LASTRATE),A
        LD (V_RATE),A
        RET
ca_speed:
        LD C,220
        CALL scale
        ADD A,20
        JP speed_set
ca_latch:
        LD C,2
        CALL band
        LD HL,V_LATCH
cl_any: CP (HL)
        RET Z
        LD (HL),A
        CALL scan_reset                 ; rebuild from the keys held now
        SET 7,(IX-0x68)
        RET
ca_swing:
        LD HL,V_SW
cc_pct: PUSH HL                         ; 0..100 %, then new step lengths / timer
        LD C,100
        CALL scale
        POP HL
        LD (HL),A
        JP clock_config
ca_gate:
        LD HL,V_GATE
        JR cc_pct

; ---- Step Sequencer
cs_mode:
        LD C,3
        CALL band
        JP sq_setmode
; CC 92: Rate of the arpeggiator and the sequencer (each: division if synced, else BPM)
cb_rate:
        PUSH AF
        CALL ca_rate
        POP AF
cs_rate:                                ; like the Rate row: division if synced, else BPM
        LD B,A
        LD A,(S_SYNC)
        OR A
        LD A,B
        JR Z,cs_speed
        LD C,7                          ; the arp's scale, so a value means the same division;
        CALL band                       ; the sequencer stops at 1/32
        CP 6
        JR C,csr_ok
        LD A,5
csr_ok: LD (S_LASTRATE),A
        LD (S_RATE),A
        RET
cs_speed:
        LD C,220
        CALL scale
        ADD A,20
        JP sq_speed_set
cs_latch:
        LD C,2
        CALL band
        LD HL,S_LATCH
        CP (HL)
        RET Z
        LD (HL),A
        LD A,(S_ACT)
        OR A
        RET Z
        CALL scan_reset
        SET 7,(IX-0x68)
        RET
cs_swing:
        LD HL,S_SW
        JR cc_pct
cs_gate:
        LD HL,S_GATE
        JR cc_pct

; ---- Filter / Volume Envelope: rows Delay, Hold (time table), Vel Amt, KB Track (%), Reset, Loop (Off/On)
cf_0:   LD HL,E_F+0
        JR ce_time
cf_1:   LD HL,E_F+1
        JR ce_time
cf_2:   LD HL,E_F+2
        JR ce_pct
cf_3:   LD HL,E_F+3
        JR ce_pct
cf_4:   LD HL,E_F+4
        JR ce_sw
cf_5:   LD HL,E_F+5
        JR ce_sw
cv_0:   LD HL,E_V+0
        JR ce_time
cv_1:   LD HL,E_V+1
        JR ce_time
cv_2:   LD HL,E_V+2
        JR ce_pct
cv_3:   LD HL,E_V+3
        JR ce_pct
cv_4:   LD HL,E_V+4
        JR ce_sw
cv_5:   LD HL,E_V+5
        JR ce_sw
ce_time:
        LD C,E_TIMES-1
        JR ce_sc
ce_pct: LD C,100
ce_sc:  PUSH HL
        CALL scale
        POP HL
        LD (HL),A
        RET
ce_sw:  LD C,2
        PUSH HL
        CALL band
        POP HL
        LD (HL),A
        RET

; ---- Tempo Sync, Beat Freq
cb_sync:                                ; CC 93: Tempo Sync of the arpeggiator and the sequencer
        PUSH AF
        CALL ca_sync
        POP AF
        JR cs_sync
ca_sync:                                ; Arpeggiator Tempo Sync
        LD C,2
        CALL band
        LD HL,V_SYNC
        LD DE,V_RATE                    ; (V_LASTRATE = V_RATE + 3)
        JR cc_sync
cs_sync:                                ; Sequencer Tempo Sync
        LD C,2
        CALL band
        LD HL,S_SYNC
        LD DE,S_RATE                    ; (S_LASTRATE = S_RATE + 3)
cc_sync:
        CP (HL)
        RET Z
        LD (HL),A
        OR A
        EX DE,HL                        ; HL -> rate, rate + 3 = last synced rate
        INC HL
        INC HL
        INC HL
        LD A,(HL)                       ; last synced rate
        DEC HL
        DEC HL
        DEC HL
        JR Z,ccs_off
        LD (HL),A                       ; sync on: back to the last synced rate
        JP clock_config
ccs_off:
        LD A,(HL)                       ; sync off: keep the synced rate, go Free
        CP 7
        JR NC,ccs_f
        INC HL
        INC HL
        INC HL
        LD (HL),A
        DEC HL
        DEC HL
        DEC HL
ccs_f:  LD (HL),7
        JP clock_config
cc_beat:
        LD C,70                         ; -3.5 .. +3.5 Hz (0.1 Hz steps)
        CALL scale
        SUB 35
        LD HL,B_OSC2
        LD B,A
        LD A,(C_OSC)
        OR A
        JR Z,ccb_o
        INC HL
ccb_o:  LD (HL),B
        RET

; ---- Sequencer page strings
s_sq_title:  DB " EDIT Step Sequencer "^
s_sq_labels: DB "Mode        "^             ; 12 wide
             DB "Rate        "^
             DB "Tempo Sync  "^
             DB "Latch       "^
             DB "Swing       "^
             DB "Gate        "^
s_sq_modes:  DB "Off    "^
             DB "Rec    "^
             DB "Play   "^
s_steps:     DB "Steps "^
s_rec:       DB "REC "^
s_of:        DB " / "^
s_rest:      DB " REST"^
s_tie:       DB " TIE"^

d6_end:
        ASSERT d6_end <= 0x10000
        PAGE NONE
