"""AI chats often write a hook with empty brackets, @box.on_pad(), the way other libraries write decorators. Those
hooks must still run. A hook that needs something in its brackets (every, on_swipe) and has none says what to write.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box import hooks  # noqa: E402

BRACKETS = """import box

heard = []


@box.on_start()
def go():
    heard.append("start")


@box.on_pad()
def hit(n):
    heard.append(("pad", n))


@box.on_release()
def up(n):
    heard.append(("release", n))


@box.on_key()
def key(name):
    heard.append(name)


@box.on_step()
def step(n):
    heard.append(("step", n))
"""


class EmptyBrackets(BoxCase):
    MY_BOX = BRACKETS

    def test_hooks_with_empty_brackets_still_run(self):
        self.pad(3)
        self.key("PLAY")
        self.box.run(0.3)
        heard = sys.modules["my_box"].heard
        self.assertIn("start", heard)
        self.assertIn(("pad", 3), heard)
        self.assertIn(("release", 3), heard)
        self.assertIn("PLAY", heard)
        self.assertIn(("step", 0), heard)
        self.assertEqual(self.box.link.messages("err"), [])

    def test_plain_hooks_still_return_the_function(self):
        def f(n):
            pass
        self.assertIs(hooks.on_pad(f), f)
        self.assertIs(hooks.on_shake()(f), f)


class NothingInTheBrackets(unittest.TestCase):
    def tearDown(self):
        hooks.reset()

    def test_every_with_no_time_says_how_to_write_it(self):
        with self.assertRaises(TypeError) as caught:
            @hooks.every
            def tick():
                pass
        self.assertIn("@box.every(0.5)", str(caught.exception))

    def test_on_swipe_with_no_direction_says_how_to_write_it(self):
        with self.assertRaises(TypeError) as caught:
            @hooks.on_swipe
            def swipe():
                pass
        self.assertIn('@box.on_swipe("up")', str(caught.exception))


if __name__ == "__main__":
    unittest.main()
