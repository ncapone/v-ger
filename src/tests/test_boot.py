"""Run the boot bank's own power-on validation code against the built images.

Bank B runs from logical 0000; each OUT (8D),A toggles the 0000-7FFF window
between bank B and the OS bank (A). This rig models that toggle.
"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
from z180emu import CPU  # noqa
import voyager_syx as vs  # noqa

W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')


class BootCPU(CPU):
    def __init__(self, B, A, C, D):
        super().__init__(B, C, D)
        self.B_img, self.OS_img, self.os_mapped = bytearray(B), bytearray(A), False

    def port_out(self, p, v):
        if p == 0x8D:
            self.os_mapped = not self.os_mapped
            self.A_img = self.OS_img if self.os_mapped else self.B_img
        super().port_out(p, v)


def load(path):
    return bytearray(vs.decode(open(path, 'rb').read())[1])


def boot_checks(A, B, C, D):
    res = {}
    cpu = BootCPU(B, A, C, D)
    cpu.ix = 0x8190
    cpu.call(0x0D22)                         # OS (bank A) checksum vs A:00D0
    res['A'] = not (cpu.rd(0x8126) & 0x80)
    cpu.ram[0x0146 + 0x100 - 0x100] = 0      # placeholder
    for bank, sel in (('C', 0), ('D', 1)):
        cpu = BootCPU(B, A, C, D)
        cpu.ix = 0x8190
        cpu.wr(0x8146, {'C': 2, 'D': 3}[bank])   # which entry of the table to compare
        cpu.wr(0x815A, 0x01 if sel else 0x00)    # (IX-0x4a) bit0 selects CBR 9.. (D) or 1.. (C)
        cpu.call(0x0A81)
        res[bank] = not (cpu.rd(0x8126) & 0x80)
    return res


if __name__ == '__main__':
    orig = {b: load(f'{W}/orig/bank_{b}_360.syx') for b in 'ABCD'}
    new = dict(orig)
    BD = os.environ.get('OS40_BUILD', f'{W}/build')
    new['A'] = load(f'{BD}/bank_A_os40.syx')
    new['C'] = load(f'{BD}/bank_C_os40.syx')
    new['D'] = load(f'{BD}/bank_D_os40.syx')
    dnew = new['D'] != orig['D']
    fails = 0
    for name, imgs, exp in (
            ('original A+C', orig, dict(A=True, C=True, D=True)),
            ('new A+C+D', new, dict(A=True, C=True, D=True)),
            ('new A with old C (half-done update)', dict(orig, A=new['A']), dict(A=True, C=False, D=not dnew)),
            ('old A with new C', dict(orig, C=new['C']), dict(A=True, C=False, D=True)),
            ('new A+C, old D (D not sent yet)', dict(new, D=orig['D']), dict(A=True, C=True, D=not dnew)),
            ('old A, new D', dict(orig, D=new['D']), dict(A=True, C=True, D=not dnew))):
        r = boot_checks(imgs['A'], imgs['B'], imgs['C'], imgs['D'])
        ok = r == exp
        fails += not ok
        print(('PASS ' if ok else 'FAIL ') + f'{name}: boot bank says {r}')
    # .syx round trip: header checksum matches content
    for b in ('ACD' if dnew else 'AC'):
        bank, img, stored, calc = vs.decode(open(f'{BD}/bank_{b}_os40.syx', 'rb').read())
        ok = stored == calc and bank == b and len(img) == 0x8000
        fails += not ok
        print(('PASS ' if ok else 'FAIL ') + f'bank_{b}_os40.syx decodes, SysEx checksum {stored:06X} ok')
    print(f'{fails} failures')
    sys.exit(1 if fails else 0)
