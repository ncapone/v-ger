"""Small two-pass Z80/Z180 assembler for the Voyager patch.

Syntax: one instruction per line, `label:` prefixes, `;` comments.
Directives: ORG expr, EQU (name EQU expr), DB, DW, DS n[,fill], ASSERT expr,
PAGE tag|NONE (tags the segments that follow; build.py places them).
Strings in DB use "..." ; a trailing `^` after a string sets bit 7 of its last char.
Expressions are Python expressions over labels (and $ = current address).
"""
import re

R8 = {'B': 0, 'C': 1, 'D': 2, 'E': 3, 'H': 4, 'L': 5, '(HL)': 6, 'A': 7}
RP = {'BC': 0, 'DE': 1, 'HL': 2, 'SP': 3}
RP2 = {'BC': 0, 'DE': 1, 'HL': 2, 'AF': 3}
CC = {'NZ': 0, 'Z': 1, 'NC': 2, 'C': 3, 'PO': 4, 'PE': 5, 'P': 6, 'M': 7}
ALU = {'ADD': 0, 'ADC': 1, 'SUB': 2, 'SBC': 3, 'AND': 4, 'XOR': 5, 'OR': 6, 'CP': 7}
ROT = {'RLC': 0, 'RRC': 1, 'RL': 2, 'RR': 3, 'SLA': 4, 'SRA': 5, 'SRL': 7}
SIMPLE = {
    'NOP': [0x00], 'HALT': [0x76], 'DI': [0xF3], 'EI': [0xFB], 'EXX': [0xD9],
    'RLCA': [0x07], 'RRCA': [0x0F], 'RLA': [0x17], 'RRA': [0x1F], 'CPL': [0x2F],
    'SCF': [0x37], 'CCF': [0x3F], 'RET': [0xC9], 'NEG': [0xED, 0x44],
    'RETI': [0xED, 0x4D], 'LDIR': [0xED, 0xB0], 'LDDR': [0xED, 0xB8],
    'LDI': [0xED, 0xA0], 'LDD': [0xED, 0xA8], 'OTIM': [0xED, 0x83],
}


class AsmError(Exception):
    pass


def split_ops(s):
    out, depth, cur, q = [], 0, '', False
    for ch in s:
        if ch == '"':
            q = not q
        if not q and ch == '(':
            depth += 1
        if not q and ch == ')':
            depth -= 1
        if ch == ',' and depth == 0 and not q:
            out.append(cur.strip()); cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


class Assembler:
    def __init__(self):
        self.syms = {}

    def ev(self, expr, pc, final):
        expr = expr.strip()
        env = dict(self.syms)
        env['_pc'] = pc
        e = expr.replace('$', '_pc')
        e = re.sub(r'\b0x([0-9A-Fa-f]+)\b', lambda m: str(int(m.group(1), 16)), e)
        e = re.sub(r'\b([0-9][0-9A-Fa-f]*)[hH]\b', lambda m: str(int(m.group(1), 16)), e)
        try:
            return int(eval(e, {'__builtins__': {}}, env))
        except NameError:
            if final:
                raise AsmError(f'undefined symbol in {expr!r}')
            return 0

    def idx(self, op):
        m = re.fullmatch(r'\((IX|IY)\s*([+-].*)?\)', op.replace(' ', ''), re.I)
        if not m:
            return None
        return m.group(1).upper(), (m.group(2) or '+0')

    def enc(self, mn, ops, pc, final):
        ev = lambda e: self.ev(e, pc, final)
        U = [o.upper().replace(' ', '') for o in ops]
        n = len(ops)

        def d8(e):
            v = ev(e)
            if final and not -128 <= v <= 127:
                raise AsmError(f'index offset out of range: {e}')
            return v & 0xFF

        def b8(e):
            v = ev(e)
            if final and not -128 <= v <= 255:
                raise AsmError(f'byte out of range: {e}={v}')
            return v & 0xFF

        def w16(e):
            v = ev(e) & 0xFFFF
            return [v & 0xFF, v >> 8]

        if mn in SIMPLE and n == 0:
            return SIMPLE[mn]
        if mn == 'EX':
            if U == ['DE', 'HL']: return [0xEB]
            if U == ["AF", "AF'"]: return [0x08]
            if U == ['(SP)', 'HL']: return [0xE3]
        if mn in ('PUSH', 'POP'):
            base = 0xC5 if mn == 'PUSH' else 0xC1
            if U[0] in RP2: return [base | RP2[U[0]] << 4]
            if U[0] == 'IX': return [0xDD, base | 0x20]
            if U[0] == 'IY': return [0xFD, base | 0x20]
        if mn == 'RST':
            return [0xC7 | ev(ops[0])]
        if mn == 'JP':
            if U == ['(HL)']: return [0xE9]
            if U == ['(IX)']: return [0xDD, 0xE9]
            if n == 2: return [0xC2 | CC[U[0]] << 3] + w16(ops[1])
            return [0xC3] + w16(ops[0])
        if mn == 'CALL':
            if n == 2: return [0xC4 | CC[U[0]] << 3] + w16(ops[1])
            return [0xCD] + w16(ops[0])
        if mn == 'RET' and n == 1:
            return [0xC0 | CC[U[0]] << 3]
        if mn in ('JR', 'DJNZ'):
            tgt = ops[-1]
            off = ev(tgt) - (pc + 2)
            if final and not -128 <= off <= 127:
                raise AsmError(f'JR out of range to {tgt}')
            if mn == 'DJNZ': return [0x10, off & 0xFF]
            if n == 1: return [0x18, off & 0xFF]
            return [{'NZ': 0x20, 'Z': 0x28, 'NC': 0x30, 'C': 0x38}[U[0]], off & 0xFF]
        if mn in ('IN', 'OUT'):
            if mn == 'IN' and U[0] == 'A' and U[1].startswith('('):
                return [0xDB, b8(ops[1].strip()[1:-1])]
            if mn == 'OUT' and U[1] == 'A':
                return [0xD3, b8(ops[0].strip()[1:-1])]
        if mn == 'IN0':
            return [0xED, R8[U[0]] << 3, b8(ops[1].strip()[1:-1])]
        if mn == 'OUT0':
            return [0xED, R8[U[1]] << 3 | 1, b8(ops[0].strip()[1:-1])]
        if mn == 'MLT':
            return [0xED, 0x4C | RP[U[0]] << 4]
        if mn in ('INC', 'DEC'):
            o = U[0]
            if o in R8: return [(0x04 if mn == 'INC' else 0x05) | R8[o] << 3]
            if o in RP: return [(0x03 if mn == 'INC' else 0x0B) | RP[o] << 4]
            if o in ('IX', 'IY'): return [0xDD if o == 'IX' else 0xFD, 0x23 if mn == 'INC' else 0x2B]
            x = self.idx(ops[0])
            if x: return [0xDD if x[0] == 'IX' else 0xFD, 0x34 if mn == 'INC' else 0x35, d8(x[1])]
        if mn in ALU:
            if n == 2 and U[0] == 'HL' and mn in ('ADD', 'ADC', 'SBC'):
                if mn == 'ADD': return [0x09 | RP[U[1]] << 4]
                return [0xED, (0x4A if mn == 'ADC' else 0x42) | RP[U[1]] << 4]
            if n == 2 and U[0] == 'IX' and mn == 'ADD':
                rp = {'BC': 0, 'DE': 1, 'IX': 2, 'SP': 3}[U[1]]
                return [0xDD, 0x09 | rp << 4]
            src = ops[-1] if not (n == 2 and U[0] == 'A') else ops[1]
            if n == 2 and U[0] != 'A':
                raise AsmError(f'bad ALU form {mn} {ops}')
            s = src.upper().replace(' ', '')
            if s in R8: return [0x80 | ALU[mn] << 3 | R8[s]]
            x = self.idx(src)
            if x: return [0xDD if x[0] == 'IX' else 0xFD, 0x86 | ALU[mn] << 3, d8(x[1])]
            return [0xC6 | ALU[mn] << 3, b8(src)]
        if mn in ROT or mn in ('BIT', 'SET', 'RES'):
            if mn in ROT:
                base, tgt = ROT[mn] << 3, ops[0]
            else:
                bit = ev(ops[0])
                base, tgt = {'BIT': 0x40, 'RES': 0x80, 'SET': 0xC0}[mn] | bit << 3, ops[1]
            t = tgt.upper().replace(' ', '')
            if t in R8: return [0xCB, base | R8[t]]
            x = self.idx(tgt)
            if x: return [0xDD if x[0] == 'IX' else 0xFD, 0xCB, d8(x[1]), base | 6]
        if mn == 'LD':
            a, b = U
            oa, ob = ops
            xa, xb = self.idx(oa), self.idx(ob)
            if a in R8 and b in R8 and not (a == '(HL)' and b == '(HL)'):
                return [0x40 | R8[a] << 3 | R8[b]]
            if a == 'A' and b in ('(BC)', '(DE)'): return [0x0A if b == '(BC)' else 0x1A]
            if b == 'A' and a in ('(BC)', '(DE)'): return [0x02 if a == '(BC)' else 0x12]
            if a == 'I' and b == 'A': return [0xED, 0x47]
            if a == 'SP' and b == 'HL': return [0xF9]
            if xa and b in R8 and b != '(HL)':
                return [0xDD if xa[0] == 'IX' else 0xFD, 0x70 | R8[b], d8(xa[1])]
            if xb and a in R8 and a != '(HL)':
                return [0xDD if xb[0] == 'IX' else 0xFD, 0x46 | R8[a] << 3, d8(xb[1])]
            if xa:
                return [0xDD if xa[0] == 'IX' else 0xFD, 0x36, d8(xa[1]), b8(ob)]
            if a in ('IX', 'IY'):
                pre = 0xDD if a == 'IX' else 0xFD
                if b.startswith('('): return [pre, 0x2A] + w16(ob.strip()[1:-1])
                return [pre, 0x21] + w16(ob)
            if b in ('IX', 'IY') and a.startswith('('):
                return [0xDD if b == 'IX' else 0xFD, 0x22] + w16(oa.strip()[1:-1])
            if a in RP:
                if b.startswith('('):
                    inner = ob.strip()[1:-1]
                    if a == 'HL': return [0x2A] + w16(inner)
                    return [0xED, 0x4B | RP[a] << 4] + w16(inner)
                return [0x01 | RP[a] << 4] + w16(ob)
            if a.startswith('(') and b in RP:
                inner = oa.strip()[1:-1]
                if b == 'HL': return [0x22] + w16(inner)
                return [0xED, 0x43 | RP[b] << 4] + w16(inner)
            if a == 'A' and b.startswith('(') and b not in R8:
                return [0x3A] + w16(ob.strip()[1:-1])
            if b == 'A' and a.startswith('(') and a not in R8:
                return [0x32] + w16(oa.strip()[1:-1])
            if a in R8:
                return [0x06 | R8[a] << 3, b8(ob)]
        raise AsmError(f'cannot encode: {mn} {", ".join(ops)}')

    def parse(self, src):
        lines = []
        for ln, raw in enumerate(src.splitlines(), 1):
            line = raw
            # strip comments outside strings
            out, q = '', False
            for ch in line:
                if ch == '"': q = not q
                if ch == ';' and not q: break
                out += ch
            line = out.rstrip()
            if not line.strip():
                continue
            label = None
            m = re.match(r'^\s*([A-Za-z_][\w.]*):(.*)$', line)
            if m:
                label, line = m.group(1), m.group(2)
            m = re.match(r'^\s*([A-Za-z_][\w.]*)\s+EQU\s+(.*)$', line, re.I)
            if m:
                lines.append((ln, raw, None, 'EQU', [m.group(1), m.group(2)]))
                continue
            parts = line.strip().split(None, 1)
            mn = parts[0].upper() if parts else None
            ops = split_ops(parts[1]) if len(parts) > 1 else []
            lines.append((ln, raw, label, mn, ops))
        return lines

    def data_bytes(self, mn, ops, pc, final):
        out = []
        if mn == 'DB':
            for o in ops:
                o = o.strip()
                hi = o.endswith('^')
                if hi: o = o[:-1].strip()
                if o.startswith('"'):
                    s = [ord(c) for c in o[1:-1]]
                    if hi: s[-1] |= 0x80
                    out += s
                else:
                    out.append(self.ev(o, pc, final) & 0xFF)
        elif mn == 'DW':
            for o in ops:
                v = self.ev(o, pc, final) & 0xFFFF
                out += [v & 0xFF, v >> 8]
        elif mn == 'DS':
            cnt = self.ev(ops[0], pc, final)
            fill = self.ev(ops[1], pc, final) if len(ops) > 1 else 0xFF
            out = [fill & 0xFF] * cnt
        return out

    def assemble(self, src):
        lines = self.parse(src)
        segs = []
        for final in (False, True):
            pc = 0
            segs = []
            listing = []
            tag = None
            for (ln, raw, label, mn, ops) in lines:
                try:
                    if mn == 'EQU':
                        self.syms[ops[0]] = self.ev(ops[1], pc, final)
                        continue
                    if label:
                        if not final and label in self.syms and self.syms[label] != pc and label in self._defined:
                            raise AsmError(f'duplicate label {label}')
                        self.syms[label] = pc
                        self._defined.add(label)
                    if mn is None:
                        continue
                    if mn == 'PAGE':          # tag the following segments (e.g. PAGE D6)
                        tag = ops[0].upper() if ops and ops[0].upper() != 'NONE' else None
                        continue
                    if mn == 'ORG':
                        pc = self.ev(ops[0], pc, True)
                        segs.append([pc, bytearray(), tag])
                        continue
                    if mn == 'ASSERT':
                        if final and not self.ev(ops[0], pc, True):
                            raise AsmError(f'assertion failed: {ops[0]}')
                        continue
                    if mn in ('DB', 'DW', 'DS'):
                        b = self.data_bytes(mn, ops, pc, final)
                        kind = 'data'
                    else:
                        b = self.enc(mn, ops, pc, final)
                        kind = 'code'
                    if not segs:
                        raise AsmError('no ORG')
                    segs[-1][1] += bytes(b)
                    if final:
                        listing.append((pc, bytes(b), kind, mn, ops, ln))
                    pc += len(b)
                except AsmError as e:
                    raise AsmError(f'line {ln}: {raw.strip()} -> {e}')
                except Exception as e:
                    raise AsmError(f'line {ln}: {raw.strip()} -> {type(e).__name__}: {e}')
        self.listing = listing
        self.tags = [t for _, _, t in segs]
        return [(a, bytes(b)) for a, b, _ in segs]

    _defined = set()


def assemble(src):
    a = Assembler()
    a._defined = set()
    segs = a.assemble(src)
    return a, segs
