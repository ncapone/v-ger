"""Report code/data/constants in the OS 4.0 sources that nothing reachable uses.
Roots: segments that start without a label (firmware hook sites), and labels the build script names.
A region (label .. next label) is live if referenced from a live region, or if the previous
region is live and falls through into it."""
import re, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, '..', 'patch')
files = ['arp.asm', 'env.asm', 'seq.asm', 'd7.asm', 'para.asm']
build = open(os.path.join(P, 'build.py')).read()
ident = re.compile(r'\b[A-Za-z_][A-Za-z0-9_]*\b')
regions = []          # dicts: name, refs, falls, file, line
equs = {}             # name -> refs
cur = None
asserted = set()
for f in files:
    for no, raw in enumerate(open(os.path.join(P, f)), 1):
        line = raw.split(';')[0].rstrip()
        if not line.strip():
            continue
        m = re.match(r'^([A-Za-z_]\w*)\s+EQU\s+(.*)$', line)
        if m:
            equs[m.group(1)] = set(re.findall(ident, re.sub(r'"[^"]*"', '', m.group(2))))
            continue
        m = re.match(r'^([A-Za-z_]\w*):\s*(.*)$', line)
        body = line
        if m:
            cur = dict(name=m.group(1), refs=set(), falls=True, file=f, line=no, data=False)
            regions.append(cur)
            body = m.group(2)
        s = body.strip()
        if not s:
            continue
        mn = s.split()[0].upper()
        if mn == 'ORG':
            asserted.update(re.findall(ident, s[3:]))   # placement expressions count as uses
            cur = dict(name=f'<ORG {s.split()[1]} {f}:{no}>', refs=set(), falls=True, file=f, line=no, root=True, data=False)
            regions.append(cur)
            continue
        if mn == 'ASSERT':                  # size checks keep their end labels
            asserted.update(re.findall(ident, s[6:]))
            continue
        if mn == 'PAGE':
            continue
        if cur is None:
            continue
        ops = s[len(mn):]
        ops = re.sub(r'"[^"]*"\^?', '', ops)
        cur['refs'] |= {x for x in re.findall(ident, ops)}
        cur['falls'] = not (mn in ('RET', 'RETI', 'RETN', 'HALT') and ops.strip() == ''
                            or mn in ('JP', 'JR') and ',' not in ops)
        if mn in ('DB', 'DW', 'DS'):
            cur['data'] = True
            cur['falls'] = False            # data never runs on into the next label
names = {r['name']: r for r in regions}
live = set()
work = [r['name'] for r in regions if r.get('root')]
work += [n for n in names if re.search(r"\b" + n + r"\b", build) or n in asserted]
live_equ = set()
def mark(n):
    if n in names and n not in live:
        live.add(n); work.append(n)
    elif n in equs and n not in live_equ:
        live_equ.add(n)
        for x in equs[n]: mark(x)
changed = True
for n in list(work):
    live.add(n)
while changed:
    changed = False
    while work:
        n = work.pop()
        for x in names[n]['refs']:
            mark(x)
    for i in range(1, len(regions)):
        a, b = regions[i - 1], regions[i]
        if a['name'] in live and a['falls'] and b['name'] not in live and a['file'] == b['file'] and not b.get('root'):
            live.add(b['name']); work.append(b['name']); changed = True
dead = [r for r in regions if r['name'] not in live]
for r in dead:
    print(f"dead {'data' if r['data'] else 'code'}: {r['name']}  ({r['file']}:{r['line']})")
for n in equs:
    if n not in live_equ and n not in asserted:
        print(f'unused constant: {n}')
if not dead and all(n in live_equ or n in asserted for n in equs):
    print('dead-code scan: nothing unused')
