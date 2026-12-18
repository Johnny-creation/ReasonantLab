"""No downloads or external packs required for these manifest and ZIP checks."""
from collections import Counter
import csv
import io
import stat
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from scripts import assets


class CatalogTest(unittest.TestCase):
    def test_specs(self):
        rows = assets.catalog()
        self.assertEqual(Counter(r['input'] for r in rows.values()), {'tool': 50, 'air': 22})
        self.assertEqual(len(assets.inventory(rows)), 76)
        for r in rows.values():
            self.assertGreater(r['collision_prims'], 0)
            self.assertGreater(r['visible_meshes'], 0)
            self.assertTrue(r['historical']['reference_url'])
            self.assertRegex(r['solver_sha256'], '^[0-9a-f]{64}$')

    def test_packs(self):
        rows = assets.catalog()
        studio = assets.read(assets.CAT / 'studio.lock.json')
        web = assets.read(assets.CAT / 'web.lock.json')
        self.assertEqual(set(studio['motion']), set(rows) - {'classical_guitar'})
        for lock in (studio, web):
            self.assertEqual(lock['schema'], 1)
            for name, meta in lock['files'].items():
                assets.require_path(name)
                self.assertGreaterEqual(meta['bytes'], 0)
                self.assertRegex(meta['sha256'], '^[0-9a-f]{64}$')
        for paths in studio['motion'].values():
            self.assertTrue(paths and all(k.endswith('.npz') and k in studio['files'] for k in paths))
        for key, row in rows.items():
            self.assertIn(key + '/preview.bin', web['files'])
            self.assertIn(key + '/model.usdc', web['files'])
            self.assertEqual(key + '/arm.bin' in web['files'], row['input'] == 'tool')

    def test_audited_controls(self):
        rows = assets.catalog()
        with (assets.CAT / 'validation.csv').open(encoding='utf-8') as stream:
            data = list(csv.DictReader(stream))
        self.assertEqual([r['id'] for r in data], list(rows))
        for r in data:
            for mode in ('selected', 'interactive'):
                expected = 'free_contact' if r['id'] == 'classical_guitar' else mode
                self.assertEqual(r[mode + '_driver'], expected)
                self.assertGreater(float(r[mode + '_peak']), 1.e-8)
                self.assertLessEqual(float(r[mode + '_idle_peak']), 1.e-10)
                self.assertGreater(int(r[mode + '_samples']), 0)
                self.assertNotEqual(r[mode + '_idle_sha256'], r[mode + '_wav_sha256'])

    def test_reject_unsafe_archive(self):
        for name in ('', '/absolute', 'a//b', 'a/./b', '../escape', 'x\\y', 'C:/bad'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                assets.require_path(name)
        for symlink in (False, True):
            buf = io.BytesIO()
            item = ZipInfo('ok')
            if symlink:
                item.external_attr = stat.S_IFLNK << 16
            with ZipFile(buf, 'w') as z:
                z.writestr(item, b'good')
            with ZipFile(buf) as z:
                with self.assertRaises(ValueError):
                    assets.header(z, {'ok': 3})
                if symlink:
                    with self.assertRaises(ValueError):
                        assets.header(z, {'ok': 4})
                else:
                    assets.header(z, {'ok': 4})
                    with self.assertRaises(ValueError):
                        assets.header(z, {'other': 4})

    def test_reject_tampered_asset_same_length(self):
        buf = io.BytesIO()
        with ZipFile(buf, 'w') as z:
            z.writestr('one.usdz', b'fake')
        rows = {'one': {'path': 'one.usdz', 'sha256': assets.sha(b'good'), 'bytes': 4}}
        with patch.object(assets, 'inventory', return_value={}), ZipFile(buf) as z:
            with self.assertRaisesRegex(ValueError, 'asset mismatch'):
                list(assets.selected(z, rows, ['one']))


if __name__ == '__main__':
    unittest.main()
