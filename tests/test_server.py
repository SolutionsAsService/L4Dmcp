import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VMF = '''versioninfo
{
	"editorversion" "400"
}
world
{
	"id" "1"
	"classname" "worldspawn"
	solid
	{
		"id" "2"
		side
		{
			"id" "3"
			"material" "DEV/DEV_MEASUREWALL01D"
		}
	}
}
entity
{
	"id" "4"
	"classname" "info_player_start"
}
entity
{
	"id" "4"
	"classname" "light"
}
'''


class Server:
    def __enter__(self):
        self.p = subprocess.Popen([sys.executable, "-m", "l4dmcp.server"], cwd=ROOT, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True)
        self.n = 0
        return self

    def __exit__(self, *a):
        self.p.terminate()

    def call(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def tool(self, name, **args):
        r = self.call("tools/call", {"name": name, "arguments": args})["result"]
        return json.loads(r["content"][0]["text"])


class TestServer(unittest.TestCase):
    def test_lists_tools(self):
        with Server() as s:
            self.assertEqual(s.call("initialize")["result"]["serverInfo"]["name"], "l4dmcp")
            names = {t["name"] for t in s.call("tools/list")["result"]["tools"]}
            self.assertTrue({"l4d_compile_map", "l4d_find_install", "l4d_validate_vmf", "l4d_run_map"} <= names)

    def test_validate_flags_duplicate_ids_and_missing_finale(self):
        with tempfile.TemporaryDirectory() as d, Server() as s:
            f = Path(d) / "m.vmf"
            f.write_text(VMF)
            r = s.tool("l4d_validate_vmf", vmf=str(f))
            self.assertFalse(r["ok"])
            self.assertTrue(any("duplicate" in p for p in r["problems"]))
            self.assertTrue(any("finale" in p for p in r["problems"]))
            self.assertEqual(r["entity_counts"]["info_player_start"], 1)

    def test_unknown_tool_is_an_error(self):
        with Server() as s:
            self.assertIn("error", s.call("tools/call", {"name": "nope", "arguments": {}}))

    def test_find_install_with_bad_override(self):
        with Server() as s:
            self.assertFalse(s.tool("l4d_find_install", game_dir="Z:/does/not/exist")["found"])


if __name__ == "__main__":
    unittest.main()
