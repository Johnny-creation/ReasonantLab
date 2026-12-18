"""Build the README slideshow from the catalog. Requires Playwright, Chromium and FFmpeg."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGE = """<!doctype html><meta charset=utf-8>
<style>
*{box-sizing:border-box}
body{margin:0;background:#211e1c;color:#fff4e1;font:20px Arial,sans-serif;display:flex}
img{object-fit:contain;width:528px;height:380px;background:#303030}
main{width:432px;padding:50px 36px 42px;display:flex;flex-direction:column}
header{font-size:17px;letter-spacing:1.6px;color:#efbb83;text-transform:uppercase}
section{margin:auto 0}
strong{display:block;font: bold 46px Georgia,serif;white-space:nowrap;letter-spacing:-.7px}
aside{margin-top:12px;font-size:26px;letter-spacing:2px;color:#f2ddc0}
footer{display:flex;align-items:center;gap:20px}
span{white-space:nowrap;font:18px monospace;color:#d3c2ae}
div{flex:1;height:3px;background:#514943}
i{display:block;height:100%;background:#f1bd87}
</style>
<img><main><header></header><section><strong></strong><aside></aside></section>
<footer><span></span><div><i></i></div></footer></main>
<script src="gallery-data.js"></script>
<script>
async function slide(n) {
  const $ = selector => document.querySelector(selector);
  const item = instrumentGallery[n];
  $('img').src = item.id + '/front.png';
  await $('img').decode();
  $('header').textContent = item.family[1];
  $('strong').textContent = item.name[1];
  $('aside').textContent = item.name[0];
  $('span').textContent = String(n+1).padStart(2,'0') + ' / ' + instrumentGallery.length;
  $('i').style.width = 100 * (n + 1) / instrumentGallery.length + '%';
  for(let size=46;size>22;size--) {
    $('strong').style.fontSize = size+'px';
    if ($('strong').scrollWidth <= $('strong').clientWidth) break;
  }
  if ($('main').scrollHeight > 380) throw Error(item.id);
}
</script>"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--ffmpeg', default='ffmpeg')
    cli.add_argument('--browser', help='Optional local Chromium executable')
    args = cli.parse_args()
    dest = ROOT/'docs/media'
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        folder = Path(tmp)
        browser = playwright.chromium.launch(executable_path=args.browser)
        page = browser.new_page(viewport={'width': 960, 'height': 380})
        page.goto((ROOT/'catalog/gallery.html').as_uri())
        page.set_content(PAGE)
        count = page.evaluate('instrumentGallery.length')
        for i in range(count):
            page.evaluate('slide', i)
            page.screenshot(path=folder/f'{i:03}.png')
        browser.close()
        filters = ('split[x][y];[x]palettegen=stats_mode=single:reserve_transparent=0[p];'
                   '[y][p]paletteuse=new=1:dither=none')
        subprocess.run([args.ffmpeg, '-v', 'error', '-framerate', '2/5',
                        '-i', str(folder/'%03d.png'), '-vf', filters,
                        '-loop', '0', '-final_delay', '250', str(folder/'slides.gif')], check=True)
        shutil.copyfile(folder/'slides.gif', dest/'instruments.gif')
        shutil.copyfile(folder/'000.png', dest/'instruments.png')


if __name__ == '__main__':
    main()
