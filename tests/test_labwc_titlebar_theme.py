import re
from pathlib import Path
import unittest
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
THEME = ROOT / "system/shell/labwc/Petal/openbox-3"
BUTTONS = ("close", "iconify", "max", "max_toggled")


def mask(name):
    # XBM rows are byte-aligned; the leftmost pixel is the low bit.
    contents = (THEME / f"{name}.xbm").read_text()
    pattern = (rf"#define {name}_width (\d+)\s+#define {name}_height (\d+)\s+"
               rf"static unsigned char {name}_bits\[\] = \{{(.*?)\}};\s*")
    match = re.fullmatch(pattern, contents, re.DOTALL)
    if not match:
        raise ValueError(f"invalid XBM mask: {name}")
    width, height = map(int, match.groups()[:2])
    data = bytes(int(word.strip(), 16) for word in match[3].split(","))
    stride = (width + 7) // 8
    if len(data) != stride * height:
        raise ValueError(f"incomplete XBM mask: {name}")
    return {(x, y) for y in range(height) for x in range(width)
            if data[y * stride + x // 8] & (1 << (x % 8))}


def contrast(first, second):
    def luminance(color):
        channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                  for v in channels]
        return sum(weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear))
    a, b = sorted((luminance(first), luminance(second)))
    return (b + 0.05) / (a + 0.05)


class TitlebarThemeTests(unittest.TestCase):
    def test_new_windows_use_explicit_center_placement(self):
        root = ElementTree.parse(ROOT / "system/shell/labwc/rc.xml").getroot()
        self.assertEqual([node.text.strip() for node in root.findall("./placement/policy")], ["center"])

    def test_glyphs_are_four_distinct_visible_masks(self):
        shapes = {name: mask(name) for name in BUTTONS}
        self.assertEqual(len({frozenset(glyph) for glyph in shapes.values()}), 4)
        for name, glyph in shapes.items():
            with self.subTest(name=name):
                self.assertTrue(glyph)
                self.assertTrue(all(0 < x < 15 and 0 < y < 15 for x, y in glyph))
        self.assertEqual(len({y for x, y in shapes["iconify"]}), 2)
        self.assertIn((7, 7), shapes["close"])
        self.assertNotIn((7, 7), shapes["max"])
        self.assertNotIn((7, 7), shapes["max_toggled"])

    def test_masks_are_legible_in_both_window_states(self):
        colors = dict(line.split(": ", 1) for line in (THEME / "themerc").read_text().splitlines())
        for state in ("active", "inactive"):
            with self.subTest(state=state):
                foreground = colors[f"window.{state}.button.unpressed.image.color"]
                for background in (colors[f"window.{state}.title.bg.color"],
                                   colors["window.button.hover.bg.color"]):
                    self.assertGreaterEqual(contrast(foreground, background), 4.5)

    def test_package_installs_each_mask_next_to_the_inspected_theme(self):
        package = (ROOT / "distribution/packages/blossom-shell/PKGBUILD").read_text()
        names = re.search(r"for button in ([a-z_ ]+); do\s+(.*?)\s+done", package, re.DOTALL)
        self.assertIsNotNone(names)
        self.assertEqual(set(names[1].split()), set(BUTTONS))
        self.assertIn('"$repo_root/system/shell/labwc/Petal/openbox-3/$button.xbm"', names[2])
        self.assertIn('"$pkgdir/usr/share/themes/Petal/openbox-3/$button.xbm"', names[2])
