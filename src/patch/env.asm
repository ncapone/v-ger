; =====================================================================
;  Envelopes: Filter Envelope and Volume Envelope Edit
;  pages, each with Delay, Hold, Vel Amt, KB Track, Reset, Loop; KNOB SHIFT
;  (hold CURSOR and turn an envelope knob: Attack = Delay, Decay = Hold,
;  Sustain = Vel Amt, Release = KB Track).
;
;  Gates: port 0x83 bit 4 = filter envelope gate, bit 5 = volume envelope
;  gate. In the value the firmware builds before its CPL a gate bit is 0 when
;  the gate is ON (handler "Gate is ON" ORs nothing, "Gate is OFF!" ORs the
;  bits in). E_OUT keeps our
;  gates as 1 = on and is inverted when mixed in. All 14 port-0x83 writes go
;  through e_p83, which records the firmware's gates (E_FW83, rising edges
;  in E_EDGE) and substitutes our gate for each envelope we own.
;
;  Voltages: e_look replaces up to 8 DAC values while a flag in E_DOV is
;  set (table e_tab / values E_VAL): filter env amount (Vel Amt), filter
;  decay/release (KB Track, Reset), filter sustain (Hold), volume decay /
;  sustain / release, master volume (volume Vel Amt, through A:56FE).
;
;  Stage times of the analog envelopes are estimated from the knob values
;  (0 = 1 ms ... FFFF = 10 s, exponential): 411 DAC units per semitone of
;  KB Track at 1:1 halves the time per octave on that curve.
;
;  Code: hooks in RAM (9790-98xx, copied at boot with the service block),
;  everything else in bank D page 5 (D:5000-5FFF, blank in Moog's image),
;  run in the F000 window with CBR = 14.
; =====================================================================
ENV_ITEM        EQU 26          ; Filter Envelope; Volume Envelope = 27
CBR_D5          EQU 14          ; bank D page 5 in the F000 window

E_F             EQU 0x99A8      ; filter settings: Delay, Hold, Vel, KB, Reset, Loop
E_V             EQU 0x99B0      ; volume settings, same order
R_DLY           EQU 0
R_HLD           EQU 1
R_VEL           EQU 2
R_KBT           EQU 3
R_RST           EQU 4
R_LP            EQU 5
RST_TICKS       EQU 2           ; Reset: pre-attack wait, in 10.24 ms ticks (10-20 ms)
E_FW83          EQU 0x99B7
E_FWOK          EQU 0x99B8
E_EDGE          EQU 0x99B9
E_OWN           EQU 0x99BA
E_OUT           EQU 0x99BB
E_DOV           EQU 0x99BC      ; override flags, bit n = e_tab entry n
E_LT10          EQU 0x99BD
E_DT            EQU 0x99BE
E_BUF           EQU 0x99C1      ; 99C1-99C8
KS_ID           EQU 0x99C9
E_ST            EQU 0           ; per-envelope state (IY): 0 idle, 1 delay, 2 on, 3 loop release
E_REM           EQU 1
E_HREM          EQU 3
E_HON           EQU 5
E_FST           EQU 0x99D0
E_VST           EQU 0x99D8
E_VAL           EQU 0x99E0      ; 8 override values (words), 99E0-99EF
KS_BASE         EQU 0x9980      ; knob shift: reading when CURSOR went down (8)
KS_ACT          EQU 0x9988      ; knob shift: knob has moved since (8)
E_TIMES         EQU 65

; e_tab entries
X_FAMT          EQU 0           ; 8044 filter env amount   (D 0x10, B 1)
X_FDEC          EQU 1           ; 804C filter decay        (0x10, 5)
X_FSUS          EQU 2           ; 804E filter sustain      (0x10, 6)
X_FREL          EQU 3           ; 8050 filter release      (0x10, 7)
X_VDEC          EQU 4           ; 8054 volume decay        (0x20, 1)
X_VSUS          EQU 5           ; 8056 volume sustain      (0x20, 2)
X_VREL          EQU 6           ; 8058 volume release      (0x20, 3)
X_MVOL          EQU 7           ; 805A master volume       (0x20, 4, routine 56FE)

P_FAMT          EQU 0x8044
P_FATK          EQU 0x804A
P_FDEC          EQU 0x804C
P_FSUS          EQU 0x804E
P_FREL          EQU 0x8050
P_VATK          EQU 0x8052
P_VDEC          EQU 0x8054
P_VSUS          EQU 0x8056
P_VREL          EQU 0x8058
P_MVOL          EQU 0x805A
NOTE2           EQU 0x805D      ; current note * 2 (pitch parameter, high byte)
VELO            EQU 0x8001      ; current velocity (velocity parameter, high byte)
FW_BUTTONS2     EQU 0x8129
FW_DAC_CONT     EQU 0x55E8

; ---------------------------------------------------------------------
;  Bank A patch sites
; ---------------------------------------------------------------------
        ORG 0x15A5
        JP e_p83
        ORG 0x1659
        JP e_p83
        ORG 0x166D
        JP e_p83
        ORG 0x169C
        JP e_p83
        ORG 0x16A8
        JP e_p83
        ORG 0x16D7
        JP e_p83
        ORG 0x16EC
        JP e_p83
        ORG 0x1712
        JP e_p83
        ORG 0x1730
        JP e_p83
        ORG 0x174D
        JP e_p83
        ORG 0x1775
        JP e_p83
        ORG 0x17A5
        JP e_p83
        ORG 0x17D5
        JP e_p83
        ORG 0x17DB
        JP e_p83

        ORG 0x55E5
        JP dac_hook                     ; was XOR A / OUT (0x86),A
        ORG 0x56FE
        JP e_dac56                      ; was XOR A / OUT (0x86),A

        ; knob readings for the pot blocks: LD (nnnn),DE -> CALL ks_n / NOP
        ORG 0x549D
        CALL ks_0                       ; filter Attack  (8D4B)
        NOP
        ORG 0x54AB
        CALL ks_1                       ; filter Decay   (8D8A)
        NOP
        ORG 0x54BA
        CALL ks_2                       ; filter Sustain (8DC9)
        NOP
        ORG 0x54C8
        CALL ks_3                       ; filter Release (8E08)
        NOP
        ORG 0x54D6
        CALL ks_4                       ; volume Attack  (8E47)
        NOP
        ORG 0x54E4
        CALL ks_5                       ; volume Decay   (8E86)
        NOP
        ORG 0x54F2
        CALL ks_6                       ; volume Sustain (8EC5)
        NOP
        ORG 0x5500
        CALL ks_7                       ; volume Release (8F04)
        NOP

; =====================================================================
;  RAM part: may run inside interrupts (e_p83) or the voltage loop
; =====================================================================
        ORG 0x9798
e_p83:  PUSH BC
        LD B,A
        LD A,B
        CPL
        LD C,A
        LD A,(E_FW83)
        AND C                           ; was 1 (off), now 0 (on)
        AND 0x30
        LD C,A
        LD A,(E_EDGE)
        OR C
        LD (E_EDGE),A
        LD A,B
        LD (E_FW83),A
        LD A,1
        LD (E_FWOK),A
        CALL e_mix
        POP BC
        CPL
        OUT (0x83),A
        RET

e_mix:  LD A,(E_OWN)
        LD C,A
        CPL
        LD B,A
        LD A,(E_FW83)
        AND B
        LD B,A
        LD A,(E_OUT)
        CPL                             ; our gate on -> bit 0
        AND C
        OR B
        RET

e_write:
        LD A,(E_FWOK)
        OR A
        RET Z
        DI
        CALL e_mix
        CPL
        OUT (0x83),A
        EI
        RET

dac_hook:
        JP w_hook                       ; wave lock, then the paraphonic hook (bank A)
e_dac:  CALL e_look
        XOR A
        OUT (0x86),A
        JP FW_DAC_CONT
e_dac56:
        CALL e_look
        XOR A
        OUT (0x86),A
        JP 0x5701

; e_look: D = group, B = position, HL = value -> HL replaced if overridden
e_look: LD A,(E_DOV)
        OR A
        RET Z
        PUSH BC
        PUSH DE
        PUSH HL
        LD E,A
        LD C,B
        LD HL,e_tab
        LD B,8
el_lp:  LD A,(HL)
        INC HL
        CP D
        JR NZ,el_nx
        LD A,(HL)
        CP C
        JR Z,el_hit
el_nx:  INC HL
        RRC E
        DJNZ el_lp
el_no:  POP HL
        POP DE
        POP BC
        RET
el_hit: BIT 0,E
        JR Z,el_no
        LD A,8
        SUB B
        ADD A,A
        ADD A,E_VAL & 0xFF
        LD L,A
        LD H,E_VAL >> 8
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        POP DE                          ; drop the old value
        POP DE
        POP BC
        RET
e_tab:  DB 0x10,1, 0x10,5, 0x10,6, 0x10,7, 0x20,1, 0x20,2, 0x20,3, 0x20,4

; call_d: CALL (HL) with bank D page 5 in the F000 window
call_d: PUSH IY
        IN0 A,(0x38)
        PUSH AF
        LD A,CBR_D5
cd_go:  OUT0 (0x38),A
        CALL cd_jp
        POP AF
        OUT0 (0x38),A
        POP IY
        RET
cd_jp:  JP (HL)

; knob-reading stubs (voltage loop; keep B = channel counter)
ks_0:   LD A,0
        JR ks_ram
ks_1:   LD A,1
        JR ks_ram
ks_2:   LD A,2
        JR ks_ram
ks_3:   LD A,3
        JR ks_ram
ks_4:   LD A,4
        JR ks_ram
ks_5:   LD A,5
        JR ks_ram
ks_6:   LD A,6
        JR ks_ram
ks_7:   LD A,7
        JR ks_ram
ks_ram: LD (KS_ID),A
        PUSH BC
        PUSH HL
        LD HL,ks_main
        CALL call_d
        POP HL
        POP BC
        RET
e_ram_end:
        ASSERT e_ram_end <= 0x9880

; =====================================================================
;  Bank D page 5 (runs at F000, CBR 14)
; =====================================================================
        ORG 0xF000
; ---------------------------------------------------------------------
; env_poll: once per main-loop pass (from svc_poll)
; ---------------------------------------------------------------------
env_poll:
        PUSH DE
        LD A,(V_T10)
        LD HL,E_LT10
        LD B,(HL)
        LD (HL),A
        SUB B
        LD (E_DT),A
        ; gate ownership: Delay, Hold, Reset or Loop set
        LD HL,E_F
        CALL ep_gate
        LD C,0
        JR Z,ep_o1
        LD C,0x10
ep_o1:  LD HL,E_V
        CALL ep_gate
        JR Z,ep_o2
        LD A,C
        OR 0x20
        LD C,A
ep_o2:  LD A,(E_OWN)
        CP C
        JR Z,ep_run
        LD A,C
        LD (E_OWN),A
        LD A,(E_OUT)                    ; drop our gate for an envelope we no longer own,
        AND C                           ; so a stale 'on' cannot come back when we own
        LD (E_OUT),A                    ; it again with no key held
        LD A,C
        AND 0x10
        LD IY,E_FST
        CALL Z,e_rst_state
        LD A,(E_OWN)
        AND 0x20
        LD IY,E_VST
        CALL Z,e_rst_state
        CALL e_write
ep_run: LD A,(E_OWN)
        AND 0x10
        CALL NZ,ef_poll
        LD A,(E_OWN)
        AND 0x20
        CALL NZ,ev_poll
        CALL env_eff
        POP DE
        RET

; ep_gate: HL -> settings; NZ if Delay/Hold/Reset/Loop set
ep_gate:
        LD A,(HL)
        INC HL
        OR (HL)
        INC HL
        INC HL
        INC HL
        OR (HL)
        INC HL
        OR (HL)
        RET

e_rst_state:
        LD (IY+E_ST),0
        LD (IY+E_HON),0
        RET

; ---------------------------------------------------------------------
; env_eff: work out the override values and flags for this pass
; ---------------------------------------------------------------------
env_eff:
        LD E,0                          ; flags
        ; filter env amount: velocity
        LD A,(E_F+R_VEL)
        OR A
        JR Z,ee_1
        LD HL,(P_FAMT)
        CALL e_velscale
        LD (E_VAL+2*X_FAMT),HL
        SET X_FAMT,E
ee_1:   ; filter decay / release: keyboard tracking
        LD A,(E_F+R_KBT)
        OR A
        JR Z,ee_2
        LD HL,(P_FDEC)
        CALL e_kbt
        LD (E_VAL+2*X_FDEC),HL
        LD A,(E_F+R_KBT)
        LD HL,(P_FREL)
        CALL e_kbt
        LD (E_VAL+2*X_FREL),HL
        SET X_FDEC,E
        SET X_FREL,E
ee_2:   ; filter hold
        LD A,(E_FST+E_HON)
        OR A
        JR Z,ee_3
        LD HL,0xFFFF
        LD (E_VAL+2*X_FSUS),HL
        SET X_FSUS,E
ee_3:   ; volume decay / release
        LD A,(E_V+R_KBT)
        OR A
        JR Z,ee_4
        LD HL,(P_VDEC)
        CALL e_kbt
        LD (E_VAL+2*X_VDEC),HL
        LD A,(E_V+R_KBT)
        LD HL,(P_VREL)
        CALL e_kbt
        LD (E_VAL+2*X_VREL),HL
        SET X_VDEC,E
        SET X_VREL,E
ee_4:   LD A,(E_VST+E_HON)
        OR A
        JR Z,ee_5
        LD HL,0xFFFF
        LD (E_VAL+2*X_VSUS),HL
        SET X_VSUS,E
ee_5:   LD A,(E_V+R_VEL)
        OR A
        JR Z,ee_6
        LD HL,(P_MVOL)
        CALL e_velscale
        LD (E_VAL+2*X_MVOL),HL
        SET X_MVOL,E
ee_6:   ; Reset: release at its shortest during the pre-attack wait (and Delay)
        LD A,(E_F+R_RST)
        OR A
        JR Z,ee_7
        LD A,(E_FST+E_ST)
        DEC A
        JR NZ,ee_7
        LD HL,0
        LD (E_VAL+2*X_FREL),HL
        SET X_FREL,E
ee_7:   LD A,(E_V+R_RST)
        OR A
        JR Z,ee_8
        LD A,(E_VST+E_ST)
        DEC A
        JR NZ,ee_8
        LD HL,0
        LD (E_VAL+2*X_VREL),HL
        SET X_VREL,E
ee_8:   LD A,E
        LD (E_DOV),A
        RET

; e_velscale: A = Vel Amt 1..100, HL = value -> HL = value * gain / 256
;   reduction = (127 - velocity) * amt * 5 / 256 (0..248): velocity 127 = full
e_velscale:
        PUSH DE
        PUSH BC
        LD C,A
        LD A,(VELO)
        SRL A                           ; 8001 holds velocity x 2 (VELO_TABLE format)
        CPL
        ADD A,128                       ; 127 - velocity
        LD B,A
        MLT BC                          ; 0..12700
        PUSH HL
        LD H,B
        LD L,C
        SRL H
        RR L
        SRL H
        RR L                            ; /4
        LD D,H
        LD E,L
        ADD HL,HL
        ADD HL,HL
        ADD HL,DE                       ; *5
        LD A,L
        RLCA
        RLCA
        AND 3
        LD B,A
        LD A,H
        ADD A,A
        ADD A,A
        OR B                            ; A = HL >> 6 = reduction
        POP HL
        OR A
        JR Z,evs_x
        NEG
        LD C,A                          ; gain = 256 - reduction
        LD D,H
        LD E,C
        MLT DE
        LD B,L
        MLT BC
        LD L,B
        LD H,0
        ADD HL,DE
evs_x:  POP BC
        POP DE
        RET

; e_kbt: A = KB Track 1..100 (2.00:1 at 100), HL = time value
;   -> HL = value - (note - 60) * KBT * 8.25 (411 units/semitone at 1:1), clamped
e_kbt:  PUSH BC
        PUSH DE
        PUSH HL
        LD C,A
        LD B,33
        MLT BC
        SRL B
        RR C
        SRL B
        RR C                            ; BC = m (0..825)
        LD A,(NOTE2)
        SRL A
        SUB 60
        LD E,0
        JR NC,ekb_1
        NEG
        LD E,1
ekb_1:  CP 49
        JR C,ekb_2
        LD A,48
ekb_2:  LD D,A                          ; |s|
        LD H,A
        LD L,C
        MLT HL                          ; |s| * m_lo
        LD C,D
        MLT BC                          ; |s| * m_hi (fits C)
        LD A,H
        ADD A,C
        LD H,A                          ; HL = offset
        EX DE,HL                        ; DE = offset, L = sign
        LD A,L
        POP HL
        OR A
        JR NZ,ekb_lo
        SBC HL,DE                       ; higher notes: shorter (carry clear)
        JR NC,ekb_x
        LD HL,0
        JR ekb_x
ekb_lo: ADD HL,DE
        JR NC,ekb_x
        LD HL,0xFFFF
ekb_x:  POP DE
        POP BC
        RET

; ---------------------------------------------------------------------
; per-envelope state machine: IY = state, C = gate bit, IX untouched
; ---------------------------------------------------------------------
ef_poll:
        LD IY,E_FST
        LD C,0x10
        JR e_poll
ev_poll:
        LD IY,E_VST
        LD C,0x20
e_poll: DI
        LD A,(E_EDGE)
        LD B,A
        LD A,C
        CPL
        AND B
        LD (E_EDGE),A
        EI
        LD A,B
        AND C
        LD B,A                          ; B = gate-on edge
        LD A,(E_FWOK)
        OR A
        JR Z,epl_lo                     ; no firmware gate write seen yet
        LD A,(E_FW83)
        AND C
        JR Z,epl_hi                     ; bit 0 = firmware gate on
epl_lo:
        LD A,(IY+E_ST)
        OR A
        RET Z
        LD (IY+E_ST),0
        LD (IY+E_HON),0
        JP e_gate_off
epl_hi: LD A,B
        OR A
        JR NZ,e_cycle
        LD A,(IY+E_ST)
        OR A
        JR Z,e_cycle
        CP 1
        JR Z,epl_dly
        CP 2
        JR Z,epl_on
        CALL e_tick                     ; 3: loop, release
        RET NC
        JR e_cycle
epl_dly:
        CALL e_tick
        RET NC
        JR e_attack
epl_on: LD A,(IY+E_HON)
        OR A
        JR Z,epl_on2
        CALL e_htick
        JR NC,epl_on2
        LD (IY+E_HON),0
epl_on2:
        LD A,R_LP
        CALL e_set
        RET Z
        CALL e_tick
        RET NC
        LD (IY+E_HON),0
        CALL e_gate_off
        LD (IY+E_ST),3
        LD A,X_FREL
        CALL e_param
        CALL e_est
        JP e_setrem

e_cycle:
        LD A,R_DLY
        CALL e_set
        JR NZ,ec_dly
        LD A,R_RST                      ; Reset alone: 10-20 ms with the gate down and
        CALL e_set                      ; Release forced to minimum (env_eff), so the
        JR Z,e_attack                   ; voltage loop refreshes it a few times
        LD HL,RST_TICKS
        JR ec_set
ec_dly: CALL e_idx_ticks
ec_set: CALL e_setrem
        LD (IY+E_ST),1
        LD (IY+E_HON),0
        JP e_gate_off

e_attack:
        CALL e_gate_off                 ; fresh rising edge
        CALL e_gate_on
        LD (IY+E_ST),2
        LD A,R_HLD
        CALL e_set
        JR Z,ea_nh
        CALL e_idx_ticks
        PUSH HL
        CALL e_atk
        CALL e_est
        POP DE
        ADD HL,DE
        LD (IY+E_HREM),L
        LD (IY+E_HREM+1),H
        LD (IY+E_HON),1
ea_nh:  LD A,R_LP
        CALL e_set
        JR NZ,ea_loop
        LD HL,0
        JP e_setrem
ea_loop:                                ; gate on for attack + hold + decay
        CALL e_atk
        CALL e_est
        PUSH HL
        LD A,X_FDEC
        CALL e_param
        CALL e_est
        POP DE
        ADD HL,DE
        PUSH HL
        LD A,R_HLD
        CALL e_set
        CALL e_idx_ticks
        POP DE
        ADD HL,DE
        JP e_setrem

e_setrem:
        LD (IY+E_REM),L
        LD (IY+E_REM+1),H
        RET

e_tick: LD L,(IY+E_REM)
        LD H,(IY+E_REM+1)
        LD A,(E_DT)
        LD E,A
        LD D,0
        OR A
        SBC HL,DE
        JR C,et_end
        JR Z,et_end
        CALL e_setrem
        OR A
        RET
et_end: LD HL,0
        CALL e_setrem
        SCF
        RET
e_htick:
        LD L,(IY+E_HREM)
        LD H,(IY+E_HREM+1)
        LD A,(E_DT)
        LD E,A
        LD D,0
        OR A
        SBC HL,DE
        JR C,eh_end
        JR Z,eh_end
        LD (IY+E_HREM),L
        LD (IY+E_HREM+1),H
        OR A
        RET
eh_end: SCF
        RET

e_gate_on:
        LD A,(E_OUT)
        OR C
        JR eg_w
e_gate_off:
        LD A,C
        CPL
        LD B,A
        LD A,(E_OUT)
        AND B
eg_w:   LD (E_OUT),A
        PUSH BC
        CALL e_write
        POP BC
        RET

; e_set: A = row -> A = this envelope's setting, Z if 0 (keeps C)
e_set:  LD HL,E_F
        BIT 4,C
        JR NZ,es_f
        LD HL,E_V
es_f:   ADD A,L
        LD L,A
        LD A,(HL)
        OR A
        RET

; e_atk: HL = this envelope's attack value
e_atk:  LD HL,(P_FATK)
        BIT 4,C
        RET NZ
        LD HL,(P_VATK)
        RET

; e_param: A = X_FDEC or X_FREL -> HL = this envelope's decay / release
;   as it is sent (with KB Track); the volume envelope uses index + 3
e_param:
        PUSH BC
        BIT 4,C
        JR NZ,epa_f
        ADD A,3
epa_f:  LD E,A                          ; index
        CALL e_flagmask
        LD D,A
        LD A,(E_DOV)
        AND D
        LD A,E
        JR Z,epa_raw0
        ADD A,A
        ADD A,E_VAL & 0xFF
        LD L,A
        LD H,E_VAL >> 8
        JR epa_rd
epa_raw0:
        ADD A,A
        LD HL,p_tab
        ADD A,L
        LD L,A
        JR NC,epa_1
        INC H
epa_1:  LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A                          ; HL -> parameter word
epa_rd: LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        POP BC
        RET
p_tab:  DW P_FAMT,P_FDEC,P_FSUS,P_FREL,P_VDEC,P_VSUS,P_VREL,P_MVOL

; e_flagmask: A = index 0..7 -> A = 1 << index
e_flagmask:
        LD B,A
        INC B
        LD A,0x80
efm:    RLCA
        DJNZ efm
        RET

; e_idx_ticks: A = time index -> HL = ticks (10.24 ms)
e_idx_ticks:
        PUSH BC
        CALL e_idx_ms
        SRL H
        RR L
        SRL H
        RR L
        LD D,H
        LD E,L
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        PUSH HL
        ADD HL,HL
        POP BC
        ADD HL,BC
        ADD HL,DE
        LD B,6
eit_s:  SRL H
        RR L
        DJNZ eit_s
        POP BC
        RET

; e_idx_ms: A = time index -> HL = ms (10 ms steps to 100, 50 ms to 1 s, 250 ms to 10 s)
e_idx_ms:
        CP 11
        JR NC,eim_2
        LD E,A
        LD D,10
        MLT DE
        EX DE,HL
        RET
eim_2:  CP 29
        JR NC,eim_3
        SUB 10
        LD E,A
        LD D,50
        MLT DE
        LD HL,100
        ADD HL,DE
        RET
eim_3:  SUB 28
        LD E,A
        LD D,125
        MLT DE
        EX DE,HL
        ADD HL,HL
        LD DE,1000
        ADD HL,DE
        RET

; e_est: HL = time value -> HL = estimated stage ticks (1 ms .. 10 s)
e_est:  PUSH BC
        LD A,H
        RRCA
        RRCA
        RRCA
        AND 0x1F
        PUSH AF
        LD A,H
        AND 7
        LD D,A
        LD A,L
        SRL D
        RRA
        SRL D
        RRA
        SRL D
        RRA
        LD E,A
        POP AF
        ADD A,A
        LD HL,t_est
        ADD A,L
        LD L,A
        JR NC,ees_1
        INC H
ees_1:  LD C,(HL)
        INC HL
        LD B,(HL)
        INC HL
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
        OR A
        SBC HL,BC
        LD H,L
        LD L,E
        MLT HL
        LD L,H
        LD H,0
        ADD HL,BC
        POP BC
        RET
t_est:  DW 1,1,1,1,1,1,1,1,1,1,2,3,3,5,6,8
        DW 11,15,21,28,37,50,67,91,122,164,221,298,401,539,726,977
        DW 977

; =====================================================================
;  Edit pages: Filter Envelope (item 25), Volume Envelope (item 26)
;  rows 0..5: Delay, Hold, Vel Amt, KB Track, Reset, Loop; field = IX+0x34
; =====================================================================
env_enter:
        SET 0,(IX+0x2e)
        LD (IX+0x34),0
        JP env_draw
env_exit:
        JP FW_EDITLIST
env_cursor:
        LD A,(IX+0x34)
        INC A
        CP 6
        JR C,ecu_ok
        XOR A
ecu_ok: LD (IX+0x34),A
        JP env_draw
env_minus:
        LD B,0xFF
        JR env_change
env_plus:
        LD B,1
env_change:
        LD A,(IX+0x34)
        LD E,A
        CALL env_ptr                    ; HL -> setting of row E
        CALL env_max                    ; A = top value of row E
        LD C,A
        LD A,(HL)
        ADD A,B
        CP C
        JR Z,ecg_ok
        JR NC,ecg_dn                    ; below 0 (wraps high) or past the top
ecg_ok: LD (HL),A
ecg_dn: CALL FW_DISPTIMEOUT
        JP env_draw

; env_ptr: E = row -> HL -> setting for the envelope on screen (item 25/26)
env_ptr:
        LD A,(EDIT_INDEX)
        CP ENV_ITEM
        LD HL,E_F
        JR Z,ept_f
        LD HL,E_V
ept_f:  LD A,L
        ADD A,E
        LD L,A
        RET
; env_max: E = row -> A = largest value
env_max:
        LD A,E
        CP 2
        LD A,E_TIMES-1
        RET C
        LD A,E
        CP 4
        LD A,100
        RET C
        LD A,1
        RET

env_draw:
        LD A,(EDIT_INDEX)
        CP ENV_ITEM
        LD HL,s_ftitle
        JR Z,edw_t
        LD HL,s_vtitle
edw_t:  LD BC,0x0080
        RST FW_PRINTSTR
        LD HL,s_elabels
        LD B,1
edl_lp: PUSH BC
        LD C,2
        RST FW_PRINTSTR
        POP BC
        INC B
        LD A,B
        CP 7
        JR NZ,edl_lp
        LD E,0
edv_lp: PUSH DE
        CALL env_value
        POP DE
        INC E
        LD A,E
        CP 6
        JR NZ,edv_lp
        RET

; env_value: draw row E of the envelope on screen
env_value:
        PUSH IY
        LD A,E
        INC A
        LD B,A
        LD C,72
        LD A,(IX+0x34)
        CP E
        JR NZ,evv_n
        SET 7,C
evv_n:  PUSH BC
        CALL env_ptr
        LD D,(HL)
        LD A,E
        CP 2
        JR C,evv_t
        JR Z,evv_pc
        CP 3
        JR Z,evv_kb
        LD HL,s_eoff
        LD A,D
        OR A
        JR Z,evv_p
        LD HL,s_eon
        JR evv_p
evv_pc: LD A,D
        CALL env_pct
        JR evv_p
evv_kb: LD A,D
        CALL env_ratio
        JR evv_p
evv_t:  LD A,D
        OR A
        JR NZ,evv_t2
        LD A,E
        CP R_HLD
        LD HL,s_eoff                    ; Hold 0 = Off
        JR Z,evv_p
        XOR A
evv_t2: CALL env_fmt
evv_p:  POP BC
        RST FW_PRINTSTR
        POP IY
        RET

; env_pct: A = 0..100 -> "NNN%"
env_pct:
        LD IY,E_BUF
        LD L,A
        LD H,0
        CALL ef_dec
        LD (IY+0),0x25
        INC IY
        JP ef_pad
; env_ratio: A = 0..100 -> "N.NN:1" (A/50)
env_ratio:
        LD IY,E_BUF
        LD B,0x30
er_1:   CP 50
        JR C,er_2
        SUB 50
        INC B
        JR er_1
er_2:   ADD A,A
        LD (IY+0),B
        LD (IY+1),0x2E
        INC IY
        INC IY
        CALL ef_2dig
        LD (IY+0),0x3A
        LD (IY+1),0x31
        INC IY
        INC IY
        JP ef_pad
; ef_2dig: A = 0..99 -> two digits at IY
ef_2dig:
        LD B,0x30
e2_l:   SUB 10
        JR C,e2_d
        INC B
        JR e2_l
e2_d:   ADD A,10+0x30
        LD (IY+0),B
        LD (IY+1),A
        INC IY
        INC IY
        RET

; env_fmt: A = time index -> HL = "NNNms" / "N.NNs" padded to 8
env_fmt:
        CALL e_idx_ms
        LD IY,E_BUF
        LD DE,1000
        OR A
        SBC HL,DE
        JR NC,ef_sec
        ADD HL,DE
        CALL ef_dec
        LD (IY+0),0x6D
        LD (IY+1),0x73
        INC IY
        INC IY
        JP ef_pad
ef_sec: LD B,1
ef_s1:  OR A
        SBC HL,DE
        JR C,ef_s2
        INC B
        JR ef_s1
ef_s2:  ADD HL,DE
        PUSH HL
        LD L,B
        LD H,0
        CALL ef_dec
        LD (IY+0),0x2E
        INC IY
        POP HL
        LD C,10
        CALL e_div
        CALL ef_2dig
        LD (IY+0),0x73
        INC IY
ef_pad: PUSH IY
        POP HL
        LD DE,E_BUF+7
        OR A
        SBC HL,DE
        JR NC,ef_end
        LD (IY+0),0x20
        INC IY
        JP ef_pad
ef_end: LD (IY+0),0xA0
        LD HL,E_BUF
        RET

ef_dec: LD B,0
        LD DE,1000
        CALL efd_d
        LD DE,100
        CALL efd_d
        LD DE,10
        CALL efd_d
        LD A,L
        ADD A,0x30
        LD (IY+0),A
        INC IY
        RET
efd_d:  LD A,0x2F
efd_l:  INC A
        OR A
        SBC HL,DE
        JR NC,efd_l
        ADD HL,DE
        CP 0x30
        JR NZ,efd_w
        INC B
        DEC B
        RET Z
efd_w:  LD (IY+0),A
        INC IY
        LD B,1
        RET

; env_page: Z clear (NZ) if a Filter/Volume Envelope page is on screen
env_page:
        BIT 1,(IX-0x57)
        JR NZ,epg_no
        BIT 1,(IX-0x69)
        JR Z,epg_no
        LD A,(EDIT_INDEX)
        SUB ENV_ITEM
        CP 2
        JR NC,epg_no
        OR 0x80                         ; NZ
        RET
epg_no: XOR A
        RET

; ---------------------------------------------------------------------
; ks_main: knob readings (voltage loop). KS_ID 0..7 envelope knobs.
; DE = reading. Must leave B (the loop's channel counter) alone: ks_ram saves it.
; ---------------------------------------------------------------------
ks_main:
        LD A,(KS_ID)
        LD C,A
        LD B,0
        LD HL,ks_new
        ADD HL,BC
        ADD HL,BC
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A                          ; HL = pot block NEW operand
        LD (HL),E                       ; the original store
        INC HL
        LD (HL),D
        DEC HL
        LD A,(FW_BUTTONS2)
        BIT 4,A                         ; CURSOR: 0 = held
        JR Z,ks_held
        LD HL,KS_BASE                   ; not held: remember where the knob is
        ADD HL,BC
        LD (HL),D
        LD HL,KS_ACT
        ADD HL,BC
        LD (HL),0
        RET
ks_held:
        ; the pot block must see no movement: LAST and SENT = NEW
        PUSH HL
        INC HL
        INC HL
        INC HL
        LD (HL),E
        INC HL
        LD (HL),D
        POP HL
        PUSH DE
        LD DE,0x1A
        ADD HL,DE
        POP DE
        LD (HL),E
        INC HL
        LD (HL),D
        LD HL,KS_ACT
        ADD HL,BC
        LD A,(HL)
        OR A
        JR NZ,ks_go
        PUSH HL
        LD HL,KS_BASE
        ADD HL,BC
        LD A,D
        SUB (HL)
        POP HL
        JR NC,ks_pos
        NEG
ks_pos: CP 4
        RET C                           ; not moved yet
        LD (HL),1
ks_go:  ; setting = reading * (top+1) / 256, envelope = id/4, row = id%4
        LD A,C
        AND 3
        LD E,A                          ; row
        LD HL,E_F
        BIT 2,C
        JR Z,ks_f
        LD HL,E_V
ks_f:   ADD A,L
        LD L,A
        PUSH HL
        CALL env_max
        INC A
        LD E,A
        MLT DE                          ; D (reading) * (top+1)
        POP HL
        LD A,D
        LD (HL),A
        ; on screen? redraw that row
        CALL env_page
        RET Z
        LD A,(EDIT_INDEX)
        SUB ENV_ITEM
        RLCA
        RLCA                            ; envelope * 4
        LD B,A
        LD A,C
        AND 4
        CP B
        RET NZ
        LD A,C
        AND 3
        LD E,A
        JP env_value
ks_new: DW 0x8D4B,0x8D8A,0x8DC9,0x8E08,0x8E47,0x8E86,0x8EC5,0x8F04


s_ftitle:  DB " EDIT Filter Env     "^
s_vtitle:  DB " EDIT Volume Env     "^
s_elabels: DB "Delay"^
           DB "Hold"^
           DB "Vel Amt"^
           DB "KB Track"^
           DB "Reset"^
           DB "Loop"^
s_eoff:    DB "Off     "^
s_eon:     DB "On      "^
; e_div: A = HL / C (quotient in HL, its low byte in A), C >= 1
e_div:
        PUSH BC
        LD B,16
        XOR A
eqd_lp: ADD HL,HL
        RLA
        JR C,eqd_sub
        CP C
        JR C,eqd_skp
eqd_sub: SUB C
        INC L
eqd_skp: DJNZ eqd_lp
        LD A,L
        POP BC
        RET

env_end:
        ASSERT env_end <= 0x10000
