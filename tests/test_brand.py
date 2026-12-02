import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import install


class Brand(unittest.TestCase):
    def test_bundled_logo(self):
        self.assertEqual(install.brand_asset(), (install.ROOT/'assets/sendspan.svg').read_bytes())

    def test_original_white_glyph_and_gradient(self):
        root = ET.fromstring(install.brand_asset())
        ns = {'s': 'http://www.w3.org/2000/svg'}
        self.assertEqual(root.get('viewBox'), '0 0 128 128')
        self.assertEqual([x.get('stop-color') for x in root.findall('.//s:stop', ns)],
                         ['#24558a', '#18756e'])
        tile = root.find('s:rect', ns)
        self.assertEqual(tile.get('fill'), 'url(#brand)')
        glyph = root.find('s:g', ns)
        self.assertEqual(glyph.get('stroke'), '#ffffff')
        self.assertEqual(len(glyph.findall('s:rect', ns)), 2)
        self.assertEqual(len(glyph.findall('s:path', ns)), 2)

    def test_no_theme_lookup(self):
        with patch.object(install.Path, 'glob', side_effect=AssertionError('theme lookup')):
            self.assertIn(b'stroke="#ffffff"', install.brand_asset())
