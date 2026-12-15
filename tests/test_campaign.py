import tempfile
import unittest
from pathlib import Path

from l4dmcp import campaign, doom2vmf


class CampaignTests(unittest.TestCase):
    def test_ramp_climbs_and_ends_hard(self):
        first, last = campaign.ramp(1, 5), campaign.ramp(5, 5)
        for k in ("common", "mega", "maxsp", "dom"):
            self.assertLess(first[k], last[k])
        self.assertLess(last["resp"], first["resp"])  # specials come back faster
        self.assertEqual((first["tank"], last["tank"]), (0, 1))

    def test_ramp_script_copies_into_the_directors_table(self):
        txt = campaign.ramp_script("ep1", 3, 5)
        self.assertIn("DirectorScript.DirectorOptions[k] <- v", txt)
        self.assertIn("function DoomApply()", txt)
        self.assertIn("doom_ramp", txt)

    def convert(self, campaign):
        import tempfile as tf
        from test_doom import make_wad
        with tf.TemporaryDirectory() as d:
            out = Path(d) / "m.vmf"
            info = doom2vmf.convert(doom2vmf.Level(make_wad(), None), str(out), 1.5, 0.75, 112, "dev", 10, 24, campaign=campaign)
            return info, out.read_text()

    def test_middle_map_has_exit_door_and_level_change(self):
        lv = campaign.CAMPAIGNS["ep1"]["levels"]
        info, vmf = self.convert(campaign.level_campaign("ep1", 2, 5, lv))
        for cls in ("info_changelevel", "prop_door_rotating_checkpoint", "info_landmark", "logic_script"):
            self.assertIn(f'"classname" "{cls}"', vmf)
        self.assertIn('"map" "doom/ep1_e1m3"', vmf)
        self.assertNotIn('"classname" "trigger_finale"', vmf)
        self.assertIsNotNone(info["exit"])
        self.assertIn("OnGameplayStart", vmf)  # the info_director re-applies the ramp when its game starts

    def test_last_map_has_a_finale_and_no_level_change(self):
        lv = campaign.CAMPAIGNS["ep1"]["levels"]
        info, vmf = self.convert(campaign.level_campaign("ep1", 5, 5, lv))
        for cls in ("trigger_finale", "prop_dynamic", "trigger_multiple"):
            self.assertIn(f'"classname" "{cls}"', vmf)
        self.assertNotIn('"classname" "info_changelevel"', vmf)
        self.assertIn("FinaleEscapeFinished", vmf)  # the escape zone ends the finale

    def test_levels_chain_by_landmark(self):
        lv = campaign.CAMPAIGNS["ep1"]["levels"]
        a, b, last = (campaign.level_campaign("ep1", i, 5, lv) for i in (1, 2, 5))
        self.assertIsNone(a["lm_in"])
        self.assertEqual(a["lm_out"], b["lm_in"])  # the exit of one map is the entry of the next
        self.assertEqual(a["next_map"], "doom/ep1_e1m2")
        self.assertTrue(last["finale"])
        self.assertIsNone(last["next_map"])

    def test_mission_lists_every_map_in_order(self):
        txt = campaign.mission_text("ep1", campaign.CAMPAIGNS["ep1"])
        maps = [ln.split('"')[3] for ln in txt.splitlines() if ln.strip().startswith('"Map"')]
        self.assertEqual(maps, ["doom/ep1_" + l for l in campaign.CAMPAIGNS["ep1"]["levels"]])
        self.assertIn('"coop"', txt)

    def test_support_files(self):
        with tempfile.TemporaryDirectory() as d:
            files = campaign.write_support_files("ep1", Path(d))
            names = {Path(f).name for f in files}
            self.assertTrue({"doom_ep1.txt", "doom_ep1_1.nut", "doom_ep1_5.nut", "doom_finale.nut", "ep1_e1m8_finale.nut"} <= names)
            vtf = (Path(d) / "materials/vgui/maps/doom_ep1.vtf").read_bytes()
            self.assertEqual(vtf[:4], b"VTF\0")
            self.assertEqual(len(vtf), 80 + 256 * 128 * 4)


class CarryOver(unittest.TestCase):
    def test_ramp_script_saves_and_restores_survivors(self):
        t = campaign.ramp_script("ep2", 2, 5, "doom/ep2_e2m3")
        for needle in ("function DoomSave()", "SaveTable(\"doom_carry\"", "RestoreTable(\"doom_carry\"", "DOOMCARRY restored"):
            self.assertIn(needle, t)
        self.assertLess(t.index("DoomSave()\n\t\tprintl"), t.index("SendToServerConsole"))


if __name__ == "__main__":
    unittest.main()
