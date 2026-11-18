"""The boot animation: the Python generator against the design's own JavaScript, and the timeline that plays it.

REFERENCE_SHA256 was made by running animD() from "Boot Screen v2.dc.html" in node and hashing each 1024-byte frame
(128 x 64, 1 bit per pixel, leftmost pixel in the top bit). The generator in tools/make_splash.py is a port of that
JavaScript, so every frame it draws has to hash the same.
"""
import hashlib
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import make_splash  # noqa: E402
from box import bootanim, pixfont  # noqa: E402

REFERENCE_SHA256 = {
    0: "2f84ea982610cd76e49ccef4b1264564b1427032b268e42404e6460696bd3289",
    50: "3f8da405d2e6296e3bfe0b58f77c514c6804c0d74767fdb605f113a47035c3e4",
    100: "a872b0b9d96796fc2a3fd515150f9d6f1f2137c1f0667059fb55e7eff6c7e2e1",
    150: "d6184c8436cf6548a6c3183a09a10a1e26e04e15ece317f45dbb565d0a1c2c84",
    200: "3d78dceab66099e54539c589765a23558c1fb099ae9d0ab6f2498fc06781ea5d",
    250: "d7d481f3d4ca9a5af34b07ad2a93b0bf7ac3da6029e57d45542de1609bd2e94a",
    300: "675ab6dfe8c1240dde46f21b8e577830ec4716fb12828bba887710820a631241",
    350: "88ae34de93df1b7504580f0b6d6a62db720650f6e0b1dd757d60662b2f28cd04",
    400: "b3888872b1cb374e05f7b2cc65b0b164031fdf66741f3c3b046aa02860151521",
    450: "59b2f4c5c7ecd0566edd13e58e636f865458d96471649825f15b86694cc389a6",
    500: "2920e22e0da9457fd4a3827414fadf9c117f8da09a5516a41ef0d4ced7d98b73",
    550: "2f8afccaf4262d82fdb072f7b717510f0e8aa2e786bb8d460920408841a486d7",
    600: "8d9cad3296320fd7f727be159a34cbe21987825c0adf75e62d832bf312a34c59",
    650: "e877272fee6485aeab9b905406f0bc56df0c97c3208b343839b2b115d7a79db9",
    700: "2fd9bd64bd0d9f14dbb8a1f0936055e2967c8922028aa20397307b68f88d0200",
    750: "87022fb10530db49b6a1d3c26ad00cea3994ba499f037717b8f7c8bdd32b64b3",
    800: "37d3455ba67938ed2bc23d0048403c8758d19c0190280d82c824df79f65e2c8d",
    850: "bd960679d0487ec37404cf3adbe16dc9d9d7d1a5763383c50e7db47a7a001f78",
    900: "a36e5f60b4c8417af804d3f45463ef962b53b005ef7b7579ae58958aad7ca2ed",
    950: "0d1402e7edd1b0b5c864ec2cc9830637c7084746b01d0e7ee3d0801d951b67c3",
    1000: "78ceab283eebbb0df7ba551c97dc90b5c1811df124712dc15ab795e91955c6b2",
    1050: "b1d349145c5cfe071ca1fb5dfa8dd542f2cb126d320408173d9856515720401e",
    1100: "d57d7cc8b0359da0dd5fdde0b5f3b3874da4dc812191048c3ab50649cec4f9b3",
    1150: "1a28c99024a9f892742e0ee5260ad6999c5094651d6fe8ca7acdf257542b5518",
    1200: "b9f64c4b6ff55f7367bfb7ac95d97f59243b8e8d72f211a6b7dbc5f148678bf0",
    1250: "bd4fa409889f5fa90857780717bc7840cc8d3e218045e459056c568c2f6e4091",
    1300: "4057154ed3e596638f6b36dbbae55608aab73add95f89fc925aeead8c8cf286b",
    1350: "a16e5d816f95c263cbc14cc796b9b1ac57d586574bced05e5e05d27595835c63",
    1400: "26f784a72b05c5cb6c5cc5270871ee8eef3cd8906c3ce20adaf7fd9f4fa8d9ea",
    1450: "59597314a3eeac786ea6bf8a2acd0f4a73f6e3acc3a326ccd50c848cbd727134",
}
RNG_SEED_1 = [6.295018829405308e-05, 0.015747428173199296, 0.6164041024167091, 0.07161863497458398, 0.5584883580449969]


def pixel(frame_bytes, x, y):
    return (frame_bytes[y * 16 + x // 8] >> (7 - x % 8)) & 1


class GeneratorTests(unittest.TestCase):
    def test_random_numbers_match_the_javascript(self):
        r = make_splash.rng(1)
        self.assertEqual([r() for _ in range(5)], RNG_SEED_1)

    def test_every_frame_matches_the_design(self):
        for t, want in REFERENCE_SHA256.items():
            got = hashlib.sha256(make_splash.draw_frame(t).to_bytes()).hexdigest()
            self.assertEqual(got, want, "frame at %d ms differs from the design" % t)

    def test_javascript_rounding_rounds_halves_up(self):
        self.assertEqual(make_splash.js_round(-2.5), -2)
        self.assertEqual(make_splash.js_round(2.5), 3)
        self.assertEqual(make_splash.js_round(0.49), 0)

    def test_spot_checks_read_as_the_boot_screen(self):
        white = make_splash.draw_frame(820).to_bytes()          # the one white frame
        self.assertEqual(pixel(white, 0, 0), 1)
        self.assertEqual(pixel(white, 127, 63), 1)
        self.assertEqual(pixel(white, 13, 5), 0)                # the top-left corner of the first 3 is cut out
        rule = make_splash.draw_frame(1100).to_bytes()          # the steps have squashed into the rule at y = 51
        self.assertTrue(all(pixel(rule, x, 51) for x in range(1, 127)))
        steps = make_splash.draw_frame(300).to_bytes()          # 6 steps have been and gone, the 7th is solid
        self.assertEqual(pixel(steps, 1 + 6 * 8 + 2, 58), 1)
        self.assertEqual(pixel(steps, 1 + 6 * 8, 56), 1)

    def test_the_tagline_dithers_in(self):
        def lit_in_tagline(t):
            data = make_splash.draw_frame(t).to_bytes()
            return sum(pixel(data, x, y) for x in range(42, 42 + 44) for y in range(56, 61))

        self.assertEqual(lit_in_tagline(1200), 0)
        self.assertLess(lit_in_tagline(1300), lit_in_tagline(1450))
        self.assertGreater(lit_in_tagline(1450), 40)

    def test_file_layout(self):
        data = make_splash.build()
        self.assertEqual(data[:4], b"313S")
        count = data[4] | (data[5] << 8)
        self.assertEqual(count, 30)
        self.assertEqual(data[6] | (data[7] << 8), 50)
        self.assertEqual(len(data), 8 + 1024 * count)

    def test_the_committed_file_is_up_to_date(self):
        with open(make_splash.OUT, "rb") as f:
            self.assertEqual(f.read(), make_splash.build(), "run python3 firmware/tools/make_splash.py")


class PixelFontTests(unittest.TestCase):
    def test_every_glyph_is_3_by_5(self):
        for ch, glyph in pixfont.F35.items():
            self.assertEqual(len(glyph), 5, ch)
            for row in glyph:
                self.assertEqual(len(row), 3, ch)
                self.assertTrue(set(row) <= {"#", "."}, ch)

    def test_letters_digits_and_the_signs_the_screens_need_exist(self):
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 +-%>:<./!?#=":
            self.assertIn(ch, pixfont.F35, ch)

    def test_letters_are_distinct(self):
        letters = [pixfont.F35[c] for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
        self.assertEqual(len(set(letters)), 26)

    def test_lower_case_and_unknown_characters(self):
        self.assertEqual(pixfont.glyph35("a"), pixfont.F35["A"])
        self.assertEqual(pixfont.glyph35("\u00e9"), pixfont.F35[" "])

    def test_width(self):
        self.assertEqual(pixfont.text35_width(""), 0)
        self.assertEqual(pixfont.text35_width("A"), 3)
        self.assertEqual(pixfont.text35_width("MAKE A BEAT"), 43)

    def test_draw_respects_the_mask(self):
        lit = []
        pixfont.draw35("T", 10, 20, lambda x, y: lit.append((x, y)))
        self.assertIn((10, 20), lit)
        self.assertEqual(len(lit), 7)                            # T: 3 across the top and 4 down the stem
        hidden = []
        pixfont.draw35("T", 10, 20, lambda x, y: hidden.append((x, y)), mask=lambda x, y: y > 20)
        self.assertEqual(len(hidden), 4)


class TimelineTests(unittest.TestCase):
    def test_frames_follow_the_clock(self):
        self.assertEqual(bootanim.frame_at(0), 0)
        self.assertEqual(bootanim.frame_at(49), 0)
        self.assertEqual(bootanim.frame_at(50), 1)
        self.assertEqual(bootanim.frame_at(800), 16)             # the white frame
        self.assertEqual(bootanim.frame_at(1450), 29)

    def test_past_the_end_it_holds_the_last_frame(self):
        self.assertEqual(bootanim.frame_at(1500), 29)
        self.assertEqual(bootanim.frame_at(60000), 29)

    def test_a_late_frame_is_skipped_not_shown_late(self):
        self.assertEqual(bootanim.frame_at(333), 6)
        self.assertEqual(bootanim.frame_at(410), 8)

    def test_negative_time_is_the_first_frame(self):
        self.assertEqual(bootanim.frame_at(-5), 0)

    def test_done_after_the_hold(self):
        self.assertFalse(bootanim.done(1999))
        self.assertTrue(bootanim.done(2000))
        self.assertEqual(bootanim.TOTAL_MS, 2000)

    def test_header_parse(self):
        self.assertEqual(bootanim.parse_header(make_splash.build()[:8]), (30, 50))
        self.assertIsNone(bootanim.parse_header(b"nope1234"))
        self.assertIsNone(bootanim.parse_header(b"313S"))
        self.assertIsNone(bootanim.parse_header(b"313S\x00\x00\x32\x00"))

    def test_frame_offsets_land_inside_the_file(self):
        data = make_splash.build()
        self.assertEqual(bootanim.frame_offset(0), 8)
        self.assertEqual(bootanim.frame_offset(29) + bootanim.FRAME_BYTES, len(data))


if __name__ == "__main__":
    unittest.main()
