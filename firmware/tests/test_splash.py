"""The boot animation: the Python generator against the design's own JavaScript, and the timeline that plays it.

REFERENCE_SHA256 hashes each 1024-byte frame (128 x 64, 1 bit per pixel, leftmost pixel in the top bit).
The hashes were re-baselined for the 313 mark on 2026-11-27. The original "Boot Screen v2" design source is not
in this repo; the generator and docs/design/box-screens/box-render.js now draw the same mark.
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
    800: "af0f355e670e3f6ab9c4586ac4a1b18b981f716d59a894521f6de89dbe3fdd8f",
    850: "57d0e17109a12e7710543e61bed40d48027e530d3db9e05519f9a46b3773dcd6",
    900: "d442fd8ae527081c3bfa53f1b515b31b14230f5ed9ff4a48619ae0cbade91afc",
    950: "15c1ac4a58d740474daac17f7d87c6756238ec418153da9b26b7acd18bc69085",
    1000: "69e6f37609a52942be76aef799bea78c75c3981575bee082736df43834b2358e",
    1050: "6c9e85e1a64b1d84d49d1cf72d360afb5645a5bd930dae7315e5aa0f45bc33e5",
    1100: "2bd8d015d8acd7b9331cf9424f44eb502b49fcd7da1e91927963249b7bc55f4e",
    1150: "09b6cc61737e1bfc2dddf0310c0250006149e78a93292270239a5191b87c72fc",
    1200: "f4ce63c3826f8198a203eee021d93c2a6caf19b6d8ee023069db2eb888b8cda9",
    1250: "3f8b039205afa90d0a616af822c1134c9bcff47e78ffebffb1a25ca037da0e13",
    1300: "ebaf4cc77400129252b1b114ebbdeeddd66b2d774ea65164f3d9a14769f60c86",
    1350: "93e0fafbcf139dc00a7c18703a354229c6afccb3f5c7c31023467b18ae4db4e7",
    1400: "d9c65cebdfd5c14479095d742f65e461f12d685f8f8a939659abd1beeb3b7baa",
    1450: "40a1ebff09f7cd4f3e6303464fd425ae45a90871c2bca7a6c2e9009a5d1fb426",
}
RNG_SEED_1 = [6.295018829405308e-05, 0.015747428173199296, 0.6164041024167091, 0.07161863497458398, 0.5584883580449969]


def pixel(frame_bytes, x, y):
    return (frame_bytes[y * 16 + x // 8] >> (7 - x % 8)) & 1


class GeneratorTests(unittest.TestCase):
    def test_random_numbers_match_the_javascript(self):
        r = make_splash.rng(1)
        self.assertEqual([r() for _ in range(5)], RNG_SEED_1)

    def test_every_frame_matches_the_mark_baseline(self):
        for t, want in REFERENCE_SHA256.items():
            got = hashlib.sha256(make_splash.draw_frame(t).to_bytes()).hexdigest()
            self.assertEqual(got, want, "frame at %d ms differs from the mark baseline" % t)

    def test_javascript_rounding_rounds_halves_up(self):
        self.assertEqual(make_splash.js_round(-2.5), -2)
        self.assertEqual(make_splash.js_round(2.5), 3)
        self.assertEqual(make_splash.js_round(0.49), 0)

    def test_spot_checks_read_as_the_boot_screen(self):
        white = make_splash.draw_frame(820).to_bytes()          # the one white frame
        self.assertEqual(pixel(white, 0, 0), 1)
        self.assertEqual(pixel(white, 127, 63), 1)
        self.assertEqual(pixel(white, 13, 5), 0)                # the top-left corner of the first 3 is cut out
        self.assertEqual(pixel(white, 4, 20), 0)                # the box edge is cut out too
        self.assertEqual(pixel(white, 12, 20), 1)               # one-pixel gap before the first digit
        settled = make_splash.draw_frame(1450).to_bytes()
        self.assertEqual(pixel(settled, 4, 20), 1)              # left box edge
        self.assertEqual(pixel(settled, 12, 20), 0)             # gap before the digit
        self.assertEqual(pixel(settled, 44, 12), 1)             # short top edge between digits
        self.assertEqual(pixel(settled, 43, 12), 0)             # gap beside that edge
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
