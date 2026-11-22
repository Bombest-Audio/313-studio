"""The engine sends its screen to the app (docs/live-link.md), so the app's picture of the box shows the real OLED."""
from boxcase import BoxCase
from box import engine


class ScreenMirrorTests(BoxCase):
    def screens(self):
        return [m["screen"] for m in self.box.link.messages("screen")]

    def watch(self, on=True):
        self.box.send(cmd="watch", on=on)

    def test_nothing_is_sent_while_the_app_does_not_watch(self):
        self.key("TEMPO")
        self.assertEqual(self.screens(), [])

    def test_the_screen_is_sent_as_soon_as_the_app_watches(self):
        self.watch()
        self.box.run(0.15)
        sent = self.screens()
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["view"], self.box.display.snapshot()["view"])
        self.assertIsNone(sent[0]["splash"])

    def test_a_still_screen_is_not_sent_again(self):
        self.watch()
        self.box.run(0.15)
        self.box.run(1.0)
        self.assertEqual(len(self.screens()), 1)

    def test_a_key_press_sends_the_new_screen(self):
        self.watch()
        self.box.run(0.3)
        self.down("TEMPO")
        self.box.run(0.3)
        self.assertEqual(self.screens()[-1]["view"], self.box.display.snapshot()["view"])
        self.assertNotEqual(self.screens()[-1]["view"], self.screens()[0]["view"])

    def test_sends_are_limited_while_the_beat_plays(self):
        self.watch()
        self.box.run(0.3)
        before = len(self.screens())
        self.key("PLAY")
        self.box.run(2.0)                        # 16 steps at 120 BPM, the playhead moves on each one
        sends = len(self.screens()) - before
        self.assertGreater(sends, 3)
        self.assertLessEqual(sends, int(2.1 * 1000 / engine.SCREEN_MIRROR_MS) + 1)

    def test_watching_again_sends_the_screen_again(self):
        self.watch()
        self.box.run(0.15)
        self.watch(False)
        self.box.run(0.15)
        self.watch()
        self.box.run(0.15)
        self.assertEqual(len(self.screens()), 2)

    def test_a_reconnect_without_a_screen_change_sends_the_screen_again(self):
        self.watch()
        self.box.run(0.3)
        self.watch()                             # the app reloaded: the box never saw it leave
        self.box.run(0.3)
        self.assertEqual(len(self.screens()), 2)

    def test_a_dead_screen_sends_nothing(self):
        self.box.display.ok = False
        self.watch()
        self.box.run(0.5)
        self.assertEqual(len(self.screens()), 0)
