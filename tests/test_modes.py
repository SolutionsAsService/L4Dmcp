import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from l4dmcp import l4d, nav


class Modes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.game = Path(self.tmp.name)
        (self.game / "left4dead2").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_install_addon(self):
        vpk = self.game / "mode.vpk"
        vpk.write_bytes(b"x")
        out = l4d.install_addon(str(vpk), str(self.game))
        self.assertTrue(out["ok"] and (self.game / "left4dead2/addons/mode.vpk").is_file())
        self.assertFalse(l4d.install_addon(str(self.game / "no.vpk"), str(self.game))["ok"])

    def test_run_map_passes_the_mode_and_never_starts_a_second_copy(self):
        with mock.patch.object(nav, "game_running", return_value=True), mock.patch.object(l4d.subprocess, "Popen") as popen:
            self.assertFalse(l4d.run_map("c1m2_streets", game_dir=str(self.game))["ok"])
            popen.assert_not_called()
        with mock.patch.object(nav, "game_running", return_value=False), mock.patch.object(l4d.time, "sleep"), \
                mock.patch.object(l4d.subprocess, "Popen") as popen:
            popen.return_value.poll.return_value = 0
            l4d.run_map("c1m2_streets", game_dir=str(self.game), mode="shadwlaststand")
            self.assertEqual(popen.call_args[0][0][-3:], ["+map", "c1m2_streets", "shadwlaststand"])
            popen.reset_mock()
            self.assertFalse(l4d.run_map("c1m2 ; quit", game_dir=str(self.game))["ok"])
            popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
