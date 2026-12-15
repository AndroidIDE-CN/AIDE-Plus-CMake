import json
import unittest

from packager.index import check
from packager.upstream import ROOT


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.index = json.loads((ROOT/'index.json').read_bytes())
        self.package = self.index['packages'][0]

    def test_catalog(self):
        check(self.index)
        for field, value in [('format', True), ('format', 2), ('repository', 'other'), ('packages', {})]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(dict(self.index, **{field: value}))

    def test_invalid_fields(self):
        invalid = dict(id=['cmake-A', 'cmake-0.0.1'], kind=['sdk', 'ndk'], version=['4.0', '4.0.0-rc1'],
                       label=[''], source=[' '], archiveRoot=['other'], sha256=['A'*64, '0'*63],
                       minApi=[25, 29, 26.0], companions=[None, ['platform-tools-1.2.3']], ninja=[''],
                       prerelease=[0], url=['https://github.com/other/releases/download/1/a.tar.xz'],
                       size=[False, 0, 16*2**30+1], expandedSize=[0, 16*2**30+1],
                       upstream=[dict(self.package['upstream'], url='http://example.org/')],
                       build=[dict(self.package['build'], **{f: ''}) for f in ('date', 'packager')])
        for name in ('directoryName', 'nestedZip', 'repairTextLinks', 'ollvm'):
            invalid[name] = [False]
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    check(dict(self.index, packages=[dict(self.package, **{field: value})]))

    def test_uniqueness_and_size_limits(self):
        check(dict(self.index, packages=[dict(self.package, size=1, expandedSize=16*2**30)]))
        with self.assertRaises(ValueError):
            check(dict(self.index, packages=[self.package, self.package]))
