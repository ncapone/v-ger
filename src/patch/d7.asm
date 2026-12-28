; =====================================================================
;  Bank D page 7, runs at F000 with CBR 16 (call_d7 from RAM / page 6):
;  sequencer recording and its status row, the step editor (Mode = Edit),
;  and the arpeggiator patterns Converge, Diverge, Repeat and Bounce.
; =====================================================================
        PAGE D7
        ORG 0xF000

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
        CALL put_step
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
        CALL q_sort
        LD A,(S_PTIE)
put_step:                               ; Edit: into the selected step instead
        PUSH AF
        LD A,(S_MODE)
        CP 3
        JR Z,pst_ed
        POP AF
        JP rec_step
pst_ed: POP AF
        JP ed_put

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
        CALL q_ptr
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
        CALL q_ptr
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
        LD (S_PLEN),A                   ; Length: all of the new sequence
        DEC A
        LD (S_REF),A
        RET

; REST (MASTER while recording; Edit: the selected step becomes a rest)
sq_rest:
        LD A,(S_MODE)
        CP 3
        JP Z,ed_rest
        CALL sq_fresh
        LD A,(S_LEN)
        CP 16
        RET NC
        CALL q_ptr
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

; TIE (EDIT while recording: the next step is tied to the note before it;
; Edit: the selected step's tie is switched)
sq_tie: LD A,(S_MODE)
        CP 3
        JP Z,ed_tie
        LD A,(S_FRESH)
        OR A
        RET NZ
        LD A,(S_LEN)
        OR A
        RET Z
        DEC A
        CALL q_ptr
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


s_steps:     DB "Steps "^
s_rec:       DB "REC "^
s_of:        DB " / "^
s_rest:      DB " REST"^
s_tie:       DB " TIE"^

; q_ptr: HL -> step A
q_ptr:  ADD A,A
        ADD A,A
        LD HL,SQ_STEPS
        ADD A,L
        LD L,A
        RET

; q_sort: sort B (1-3) bytes at HL ascending. Keeps HL, B.
q_sort: LD A,B
        CP 2
        RET C
        CALL q_s2
        LD A,B
        CP 3
        RET C
        INC HL
        CALL q_s2
        DEC HL
q_s2:   LD A,(HL)
        INC HL
        CP (HL)
        JR C,q_sok
        LD C,(HL)
        LD (HL),A
        DEC HL
        LD (HL),C
        RET
q_sok:  DEC HL
        RET

; =====================================================================
;  Step editor (sequencer Mode = Edit, sequencer stopped).
;  Fields: 0 Mode (handled on page 6), 1 Step, 2 Ratchet. Keys write the
;  selected step and move on; MASTER = rest; EDIT = tie on / off.
;  Screen: row 1 Mode, rows 2-5 the 16 steps (4 x 4), row 6 Step, row 7 Ratchet.
; =====================================================================
ed_cursor:
        LD A,(IX+0x34)
        INC A
        CP 3
        JR C,ecr_s
        XOR A
ecr_s:  LD (IX+0x34),A
        JP ed_draw

; ed_change: M_ARG = +1 / 0xFF on field 1 (Step) or 2 (Ratchet)
ed_change:
        LD A,(M_ARG)
        LD B,A
        LD A,(IX+0x34)
        DEC A
        JR NZ,ech_r
        CALL ed_sel                     ; --- Step
        ADD A,B
        BIT 7,A
        JR NZ,ech_x
        LD C,A
        CALL ed_max
        CP C
        JR C,ech_x
        LD A,C
        LD (S_ESTEP),A
        JR ech_x
ech_r:  CALL ed_note                    ; --- Ratchet 1..4 (a step with notes)
        JR Z,ech_x
        LD A,(HL)
        LD C,A
        AND 0x0C
        RRCA
        RRCA
        ADD A,B
        CP 4
        JR NC,ech_x                     ; (0xFF below 1)
        RLCA
        RLCA
        LD D,A
        LD A,C
        AND 0xF3
        OR D
        LD (HL),A
ech_x:  CALL FW_DISPTIMEOUT
        JP ed_draw

; ed_max: A = the last step that can be picked: the empty slot after the
; sequence (S_LEN), at most 15
ed_max: LD A,(S_LEN)
        CP 16
        RET C
        LD A,15
        RET
; ed_sel: A = selected step, kept in range. Keeps BC.
ed_sel: PUSH HL
        LD A,(S_ESTEP)
        LD H,A
        CALL ed_max
        CP H
        JR C,es_set
        LD A,H
es_set: LD (S_ESTEP),A
        POP HL
        RET
; ed_note: HL -> flags of the selected step; Z if it is a rest or past the end
ed_note:
        CALL ed_sel
        LD C,A
        LD A,(S_LEN)
        CP C
        JR Z,en_no
        LD A,C
        CALL q_ptr
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        AND 3
        RET
en_no:  XOR A
        RET
; ed_adv: select the next step (auto-advance after a key / REST)
ed_adv: LD A,(S_ESTEP)
        INC A
        LD C,A
        CALL ed_max
        CP C
        RET C
        LD A,C
        LD (S_ESTEP),A
        RET

; ed_put: HL -> B notes (1-3, ascending) for the selected step (from seq_rec).
; Inside the sequence the notes are replaced (tie and ratchet kept); on the
; empty slot after it the step is added.
ed_put: PUSH HL
        CALL ed_sel
        LD C,A                          ; C = step
        LD A,(S_LEN)
        CP C
        JR NZ,ep_rep
        INC A                           ; the empty slot: one more step
        LD (S_LEN),A
        XOR A
        JR ep_f
ep_rep: LD A,C
        CALL q_ptr
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        LD D,A
        AND 3
        JR Z,ep_f                       ; was a rest: nothing to keep (A = 0)
        LD A,D
        AND 0x8C                        ; keep the tie and the ratchet
ep_f:   OR B
        PUSH AF                         ; new flags
        LD A,C
        CALL q_ptr
        EX DE,HL                        ; DE -> step
        POP AF
        POP HL                          ; HL -> notes
        PUSH AF
        LD A,(S_REF)                    ; the first note ever: the note that lands
        INC A                           ; on the playing key
        JR NZ,ep_rf
        LD A,(HL)
        LD (S_REF),A
ep_rf:  LD BC,3
        LDIR
        POP AF
        LD (DE),A
        CALL ed_adv
        JP ed_draw

; ed_rest: MASTER: the selected step becomes a rest (on the empty slot: one is added)
ed_rest:
        CALL ed_sel
        LD C,A
        LD A,(S_LEN)
        CP C
        JR NZ,erh_in
        INC A
        LD (S_LEN),A
erh_in: LD A,C
        CALL q_ptr
        LD B,4
erh_cl: LD (HL),0
        INC HL
        DJNZ erh_cl
        CALL ed_adv
        CALL FW_DISPTIMEOUT
        JP ed_draw

; ed_tie: EDIT: tie the selected step to the one before it, or untie it
; (both must have notes)
ed_tie: CALL ed_note
        RET Z
        LD A,C
        OR A
        RET Z                           ; the first step has nothing before it
        PUSH HL
        DEC A
        CALL q_ptr
        INC HL
        INC HL
        INC HL
        LD A,(HL)
        POP HL
        AND 3
        RET Z                           ; after a rest there is nothing to tie
        LD A,(HL)
        XOR 0x80
        LD (HL),A
        CALL FW_DISPTIMEOUT
        JP ed_draw

; ---- drawing
ed_draw:
        LD HL,s_ed_title
        LD BC,0x0080
        RST FW_PRINTSTR
        LD HL,s_ed_mode
        LD BC,0x0102
        RST FW_PRINTSTR                 ; (leaves B = 0, C past the text)
        LD BC,0x014A
        LD A,(IX+0x34)
        OR A
        JR NZ,edr_m
        SET 7,C
edr_m:  LD HL,s_ed_edit
        RST FW_PRINTSTR
        CALL ed_sel
        LD E,0                          ; E = first step of the row
        LD B,2
edr_row:
        PUSH BC
        PUSH DE
        LD HL,S_TXT
        LD D,4
edr_c:  LD A,E
        PUSH DE
        EX DE,HL
        CALL ed_cell                    ; 5 characters at DE
        EX DE,HL
        POP DE
        INC E
        DEC D
        JR NZ,edr_c
        DEC HL
        SET 7,(HL)
        POP DE
        POP BC
        PUSH BC
        PUSH DE
        LD HL,S_TXT
        LD C,2
        RST FW_PRINTSTR
        POP DE
        POP BC
        LD A,(S_ESTEP)                  ; the selected step in this row: inverse
        SUB E
        CP 4
        JR NC,edr_nx
        PUSH BC
        PUSH DE
        LD D,A                          ; column
        ADD A,A                         ; x = 2 + 30 * column
        ADD A,A
        ADD A,A
        ADD A,A
        ADD A,A
        SUB D
        SUB D
        ADD A,2
        OR 0x80
        LD C,A
        PUSH BC
        LD A,(S_ESTEP)
        LD DE,S_TXT
        CALL ed_cell
        DEC DE
        LD A,(DE)
        OR 0x80
        LD (DE),A
        POP BC
        LD HL,S_TXT
        RST FW_PRINTSTR
        POP DE
        POP BC
edr_nx: LD A,E
        ADD A,4
        LD E,A
        INC B
        LD A,B
        CP 6
        JR NZ,edr_row
        ; row 6: Step nn / nn
        LD HL,s_ed_step
        LD BC,0x0602
        RST FW_PRINTSTR
        LD DE,S_TXT
        LD A,(S_ESTEP)
        INC A
        CALL sq_num
        LD HL,s_of
        CALL sq_cpy
        LD A,(S_LEN)
        CALL sq_num
        DEC DE
        LD A,(DE)
        OR 0x80
        LD (DE),A
        LD BC,0x064A
        LD A,(IX+0x34)
        DEC A
        JR NZ,edr_s
        SET 7,C
edr_s:  LD HL,S_TXT
        RST FW_PRINTSTR
        ; row 7: Ratchet n
        LD HL,s_ed_rat
        LD BC,0x0702
        RST FW_PRINTSTR
        CALL ed_note
        LD A,0x2D                       ; "-": a rest or the empty slot
        JR Z,edr_r
        LD A,(HL)
        AND 0x0C
        RRCA
        RRCA
        ADD A,0x31
edr_r:  LD HL,S_TXT
        LD (HL),A
        INC HL
        LD B,6
edr_rp: LD (HL),0x20
        INC HL
        DJNZ edr_rp
        DEC HL
        SET 7,(HL)
        LD BC,0x074A
        LD A,(IX+0x34)
        CP 2
        JR NZ,edr_t
        SET 7,C
edr_t:  LD HL,S_TXT
        RST FW_PRINTSTR
        RET

; ed_cell: A = step -> 5 characters at DE (DE moves on): note name and octave
; (3), "~" tied / "+" chord / " " (1), ratchet strikes 2-4 or " " (1).
; A rest is "---", past the end "  .  ". Uses BC, HL.
ed_cell:
        LD C,A
        LD A,(S_LEN)
        CP C
        JR Z,ec_emp
        JR C,ec_emp
        LD A,C
        CALL q_ptr
        INC HL
        INC HL
        INC HL
        LD B,(HL)                       ; B = flags
        DEC HL
        DEC HL
        DEC HL
        LD A,B
        AND 3
        JR NZ,ec_note
        LD HL,s_ed_rest
        JR ec_str
ec_emp: LD HL,s_ed_empty
ec_str: LD BC,5
        LDIR
        RET
ec_note:
        LD A,(HL)                       ; the lowest note
        LD C,0xFF                       ; C = octave + 1, A = note in the octave
ec_oc:  INC C
        SUB 12
        JR NC,ec_oc
        ADD A,12
        ADD A,A
        LD HL,s_ed_names
        ADD A,L
        LD L,A
        JR NC,ec_n1
        INC H
ec_n1:  LD A,(HL)
        LD (DE),A
        INC DE
        INC HL
        LD A,(HL)
        CP 0x20
        JR Z,ec_n2
        LD (DE),A
        INC DE
ec_n2:  LD A,C                          ; octave (MIDI 60 = C4; -1 shows as "-")
        ADD A,0x2F
        CP 0x2F
        JR NZ,ec_n3
        LD A,0x2D
ec_n3:  LD (DE),A
        INC DE
        LD A,(HL)                       ; a 2-letter name used 3 places, else pad
        CP 0x20
        JR NZ,ec_n4
        LD (DE),A
        INC DE
ec_n4:  LD A,0x20
        BIT 7,B
        JR Z,ec_t1
        LD A,0x7E                       ; ~ tied
        JR ec_t2
ec_t1:  LD A,B
        AND 3
        DEC A
        LD A,0x20
        JR Z,ec_t2
        LD A,0x2B                       ; + chord
ec_t2:  LD (DE),A
        INC DE
        LD A,B
        AND 0x0C
        LD A,0x20
        JR Z,ec_r
        LD A,B
        AND 0x0C
        RRCA
        RRCA
        ADD A,0x31
ec_r:   LD (DE),A
        INC DE
        RET

s_ed_title:  DB " EDIT Step Sequencer "^
s_ed_mode:   DB "Mode        "^
s_ed_edit:   DB "Edit    "^
s_ed_step:   DB "Step        "^
s_ed_rat:    DB "Ratchet     "^
s_ed_rest:   DB "---  "
s_ed_empty:  DB "  .  "
s_ed_names:  DB "C C#D D#E F F#G G#A A#B "

; =====================================================================
;  Arpeggiator patterns 5-8 (from do_step): note -> M_ARG
;    Converge  outside notes moving in: lowest, highest, 2nd lowest, ...
;    Diverge   the same backwards: from the middle out
;    Repeat    Up with every note played twice
;    Bounce    Up within each octave, the octaves up and back down
;  Over the held notes (ascending) times the octaves, like Up.
; =====================================================================
arp_pat:
        LD A,(V_CNT)
        LD D,A                          ; D = notes (do_step checked > 0)
        LD A,(V_OCT)
        INC A
        LD B,A
        XOR A
ap_ml:  ADD A,D
        DJNZ ap_ml
        LD E,A                          ; E = notes x octaves
        LD A,(V_MODE)
        CP 7
        JR Z,ap_rep
        JR NC,ap_bnc
        LD C,E                          ; Converge / Diverge: period E
        CALL ap_next
        LD B,A
        LD A,(V_MODE)
        CP 6
        LD A,B
        JR NZ,ap_cv
        LD A,E                          ; Diverge: Converge read backwards
        DEC A
        SUB B
ap_cv:  LD B,A                          ; i even: i / 2, odd: E - 1 - i / 2
        SRL A
        BIT 0,B
        JR Z,ap_k
        LD B,A
        LD A,E
        DEC A
        SUB B
ap_k:   LD B,0                          ; k -> note k mod n, octave k / n
ap_dv:  CP D
        JR C,ap_note
        SUB D
        INC B
        JR ap_dv
ap_note:                                ; A = note index, B = octave
        LD HL,V_SORTED
        ADD A,L
        LD L,A
        LD A,(HL)
        INC B
        JR ap_oc
ap_12:  ADD A,12
ap_oc:  DJNZ ap_12
        LD (M_ARG),A                    ; (do_step folds notes above 127 down)
        RET
ap_rep: LD A,E                          ; Repeat: period 2E, k = i / 2
        ADD A,A
        LD C,A
        CALL ap_next
        SRL A
        JR ap_k
ap_bnc: LD A,(V_OCT)                    ; Bounce: octave blocks 0..O-1..1
        ADD A,A
        JR NZ,ab_1
        INC A                           ; one octave
ab_1:   LD B,A
        XOR A
ab_ml:  ADD A,D
        DJNZ ab_ml
        LD C,A                          ; period = notes x blocks
        CALL ap_next
        LD B,0
ab_dv:  CP D
        JR C,ab_dd
        SUB D
        INC B
        JR ab_dv
ab_dd:  LD C,A                          ; C = note index, B = block
        LD A,(V_OCT)
        CP B
        JR NC,ab_up
        ADD A,A                         ; on the way down: 2O-2 - block
        SUB B
        LD B,A
ab_up:  LD A,C
        JR ap_note
; ap_next: C = period -> A = V_STEP moved on (0 at the start)
ap_next:
        LD A,(V_STEP)
        INC A
        CALL mod_c
        LD (V_STEP),A
        RET

d7_end:
        ASSERT d7_end <= 0x10000
        PAGE NONE
