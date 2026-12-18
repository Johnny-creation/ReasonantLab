"""Keep the project overview, packaged run and listening example on the same take."""
import json
from pathlib import Path
import re
import numpy as np
from scipy.io import wavfile
from tasks.octet.verifier import audit_index

ROOT=Path(__file__).resolve().parents[1]
def report(key):
    return json.loads((ROOT/'reports'/(key+'.json')).read_text())


def test_concert_sources():
    assert audit_index()['shots']==33
    mix=report('mix')
    movie=report('delivery')
    assert movie['wav_sha256']==mix['sha256']
    assert movie['frames']==movie['duration_s']*movie['fps']==9312
    stems=mix['stems']
    for seat in ('piano','marimba'):
        readback=stems[seat]['readback_sha256']
        assert report(seat+'.verified')['source_hash']==readback
        assert report(seat+'.free_air')['sha256']==readback
        assert report(seat+'.free_air')['rms']==0
        assert report(seat+'.episodes')['audio_sha']==report('resonance')[seat]['audio_sha256']==stems[seat]['audio_sha256']
    assert report('posture')['source_sha256']==stems['marimba']['readback_sha256']
    for seat in ('violin','viola','cello'):
        proof=report(seat+'.release48')
        assert proof['layer']==report('assembly')[seat]['layer_sha256']
        assert proof['audio']==stems[seat]['audio_sha256']
        assert proof['readback']==stems[seat]['readback_sha256']
    for seat in ('harp','bass','guitar'):
        motion=report(seat+'.rtx48wire')
        assert motion['layer']==report('assembly')[seat]['layer_sha256']
        assert motion['src']==stems[seat]['readback_sha256']==report('plucked')[seat]['source_sha256']


def test_readme_files():
    for f in ('README.md','README.zh-CN.md','docs/performance.md','docs/octet.md'):
        page=ROOT/f
        paths=re.findall(r'(?:\]\(|(?:href|src|srcset)=")([^)"]+)',page.read_text())
        assert paths
        for url in paths:
            path=url.split('#',1)[0]
            if path and not path.startswith('https://'):
                target=(page.parent/path).resolve()
                assert target.is_relative_to(ROOT) and target.exists(), (page.name,path)

    pairs = report("parameter-demos")["pairs"]
    assert len(pairs) == 6
    for pair in pairs:
        for side in ("a", "b"):
            rate, y = wavfile.read(ROOT / pair[side]["wav"])
            assert rate == 48000 and len(y) == 2 * rate and np.max(abs(y)) > 0


def test_galleries():
    index = json.loads((ROOT / "catalog/instruments.json").read_text())["instruments"]
    assert len(index) == 72
    groups = list((ROOT / "catalog/families").glob("*.md"))
    assert len(groups) == 7
    family_links = " ".join(f.read_text() for f in groups)
    for row in index:
        key = row["id"]
        card = ROOT / "catalog" / key
        assert ("../" + key + "/README.md") in family_links
        for filename in ("README.md", "front.png", "side.png", "asset.json"):
            assert (card / filename).stat().st_size > 0
    for lang in ("README.md", "README.zh-CN.md"):
        page = (ROOT / lang).read_text()
        assert len(re.findall(r'docs/media/octet/[^"]+\.gif', page)) == 8
        assert page.count("docs/media/instruments.gif") == 1 and ".mp4" not in page
        assert 'href="catalog/README.md"' in page
        if lang == "README.md":
            assert 'href="README.zh-CN.md">中文' in page and '## Instrument library' in page
        else:
            assert 'href="README.md">English' in page and '## 乐器图鉴' in page
        assert all(("catalog/families/" + f.name) in page for f in groups)


def test_instrument_navigation():
    catalog = ROOT / 'catalog'
    manifest = (catalog / 'gallery-data.js').read_text().split('window.instrumentGallery = ')[1]
    items = json.loads(manifest.rstrip(';\n'))
    index = json.loads((catalog / 'instruments.json').read_text())['instruments']
    arms = json.loads((catalog / 'web.lock.json').read_text())['files']
    assert len(items) == len(index)
    assert {item['id'] for item in items} == {item['id'] for item in index}
    assert sum(item['arm'] for item in items) == 50
    for i, item in enumerate(items):
        key = item['id']
        assert item['arm'] == (key + '/arm.bin' in arms)
        folder = catalog / key
        assert set(item['images']) == {file.name for file in folder.glob('*.png')}
        page = (folder / 'README.md').read_text()
        for neighbor in (items[i - 1], items[(i + 1) % len(items)]):
            assert f"../{neighbor['id']}/README.md" in page
