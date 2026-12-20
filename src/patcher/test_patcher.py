"""Drive Voyager_OS_4.0_patcher.html in headless Chromium: both save paths must give the build's files."""
import asyncio, base64, io, os, zipfile
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(HERE, '..')
PAGE = 'file://' + os.path.join(HERE, 'Voyager_OS_4.0_patcher.html')
ORIG = [os.path.join(W, 'orig', f'bank_{b}_360.syx') for b in 'ABCD']
NAMES = {'A': '1_bank_A_OS4.0.syx', 'C': '2_bank_C_OS4.0.syx', 'D': '3_bank_D_OS4.0.syx'}
fails = []


def check(name, got, exp):
    ok = got == exp
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  got {got!r} exp {exp!r}'))
    if not ok:
        fails.append(name)


def built(b):
    return open(os.path.join(W, 'build', f'bank_{b}_os40.syx'), 'rb').read()


async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch()
        # standalone file: three download links
        pg = await br.new_page(accept_downloads=True)
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(PAGE)
        await pg.set_input_files('#files', ORIG)
        await pg.wait_for_timeout(400)
        check('bank B skipped', await pg.text_content('#msg'), 'bank_B_360.syx: bank B is not needed, skipped.')
        await pg.click('#go')
        await pg.wait_for_timeout(300)
        for a in await pg.query_selector_all('#links a'):
            async with pg.expect_download() as di:
                await a.click()
            d = await di.value
            b = d.suggested_filename.split('_')[2]
            check(f'{d.suggested_filename} = build', open(await d.path(), 'rb').read(), built(b))
        await pg.set_viewport_size({'width': 400, 'height': 900})
        check('no sideways scroll at 400px', await pg.evaluate('document.documentElement.scrollWidth'), 400)
        await pg.set_input_files('#files', [os.path.join(W, 'build', 'bank_A_os40.syx')])
        await pg.wait_for_timeout(300)
        check('already-4.0 file refused', 'already OS 4.0' in await pg.text_content('#msg'), True)
        check('no script errors', errs, [])
        # inside Claude: one zip through the downloads capability (mocked)
        pg = await br.new_page()
        await pg.add_init_script("""window.__saved=null;window.claude={use:async n=>n==='downloads'?{save:async r=>{
            const u=new Uint8Array(await r.data.arrayBuffer());let s='';for(const x of u)s+=String.fromCharCode(x);
            window.__saved={name:r.filename,b64:btoa(s)};return{status:'saved'}}}:null};""")
        await pg.goto(PAGE)
        await pg.set_input_files('#files', ORIG[0:1] + ORIG[2:])
        await pg.wait_for_timeout(400)
        await pg.click('#go')
        await pg.wait_for_timeout(300)
        await pg.click('#save')
        await pg.wait_for_timeout(300)
        s = await pg.evaluate('window.__saved')
        z = zipfile.ZipFile(io.BytesIO(base64.b64decode(s['b64'])))
        check('zip name and contents', (s['name'], sorted(z.namelist()), z.testzip()),
              ('Voyager_OS_4.0.zip', sorted(list(NAMES.values()) + ['INSTALL.txt']), None))
        for b, n in NAMES.items():
            check(f'zip {n} = build', z.read(n), built(b))
        await br.close()

asyncio.run(main())
print(f'\n{len(fails)} failures')
