"""Build Voyager_OS_4.0_patcher.html: the changed-byte runs of each bank (stock 3.6 -> build/),
CRC checks for input and output, core.js and template.html, in one self-contained page.
Usage: make_patcher.py  (after patch/build.py has written ../build)"""
import base64, json, os, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(HERE, '..')
sys.path.insert(0, os.path.join(W, 'tools'))
import voyager_syx as vs  # noqa: E402


def image(path):
    _, im, stored, calc = vs.decode(open(path, 'rb').read())
    assert stored == calc, path
    return im


data = {}
for bank in 'ACD':
    o = image(os.path.join(W, 'orig', f'bank_{bank}_360.syx'))
    n = image(os.path.join(W, 'build', f'bank_{bank}_os40.syx'))
    runs, i = [], 0
    while i < len(o):
        if o[i] == n[i]:
            i += 1
            continue
        j = i       # one run; gaps of fewer than 4 equal bytes are folded in
        while j < len(o) and (o[j] != n[j] or any(o[k] != n[k] for k in range(j + 1, min(j + 4, len(o))))):
            j += 1
        runs.append((i, n[i:j]))
        i = j
    blob = bytearray(len(runs).to_bytes(2, 'big'))
    t = bytearray(o)
    for off, chunk in runs:
        blob += off.to_bytes(2, 'big') + len(chunk).to_bytes(2, 'big') + chunk
        t[off:off + len(chunk)] = chunk
    assert bytes(t) == n
    data[bank] = dict(orig_crc=zlib.crc32(o), new_crc=zlib.crc32(n), patch=base64.b64encode(bytes(blob)).decode())
    print(f'bank {bank}: {len(runs)} runs, {sum(a != b for a, b in zip(o, n))} bytes changed')
data['B'] = dict(orig_crc=zlib.crc32(image(os.path.join(W, 'orig', 'bank_B_360.syx'))))

page = open(os.path.join(HERE, 'template.html')).read()
page = page.replace('__DATA__', json.dumps(data).replace('<', '\\u003c'))
page = page.replace('__CORE__', open(os.path.join(HERE, 'core.js')).read())
open(os.path.join(HERE, 'Voyager_OS_4.0_patcher.html'), 'w').write(page)
print('wrote Voyager_OS_4.0_patcher.html')
