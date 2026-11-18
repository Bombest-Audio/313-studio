import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sim.repl_script import ScriptRunner


class ScriptRunnerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.runner = ScriptRunner(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_writes_a_file(self):
        self.runner.run('import os, binascii\n_f = open("/a.txt", "wb")')
        self.runner.run('_f.write(binascii.a2b_base64("aGk="))\n_f.close()')
        with open(os.path.join(self.folder.name, "a.txt"), "rb") as f:
            self.assertEqual(f.read(), b"hi")

    def test_refuses_code_it_does_not_know(self):
        _, error = self.runner.run('print(open("/etc/passwd").read())')
        self.assertIn("only runs the app's save scripts", error)

    def test_refuses_paths_that_climb_out_of_the_disk(self):
        _, error = self.runner.run('_f = open("/../x.txt", "wb")')
        self.assertIn("outside the box disk", error)

    def test_refuses_a_symlink_that_points_outside(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        os.symlink(outside.name, os.path.join(self.folder.name, "link"))
        _, error = self.runner.run('_f = open("/link/x.txt", "wb")')
        self.assertIn("outside the box disk", error)
        self.assertEqual(os.listdir(outside.name), [])

    def test_a_wrong_size_stops_the_script(self):
        self.runner.run('_f = open("/a.txt", "wb")\n_f.close()')
        _, error = self.runner.run('_n = os.stat("/a.txt")[6]\nassert _n == 5, "size mismatch %d" % _n')
        self.assertIn("size mismatch 0", error)


if __name__ == "__main__":
    unittest.main()
