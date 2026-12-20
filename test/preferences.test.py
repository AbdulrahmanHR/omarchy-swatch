"""Exercise the helper as a separate process, in isolated state directories."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / "preferences.py"


class PreferencesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)
        self.path = self.state / "omarchy/swatch/preferences.json"
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.state))

    def run_helper(self, *args, success=True):
        result = subprocess.run(["python3", str(SCRIPT), *args], env=self.env, capture_output=True, timeout=8)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return json.loads(result.stdout) if success else None

    def test_round_trip(self):
        self.assertEqual(self.run_helper("read")["favorites"], [])
        self.assertFalse(self.path.exists())
        self.run_helper("favorite", "tokyo-night", "true")
        self.run_helper("hidden", "tokyo-night", "true", "theme:omarchy.webp")
        saved = self.run_helper("read")
        self.assertEqual(saved["favorites"], ["tokyo-night"])
        self.assertEqual(saved["hidden"], {"tokyo-night": ["theme:omarchy.webp"]})
        self.run_helper("hidden", "tokyo-night", "false", "theme:omarchy.webp")
        self.assertEqual(self.run_helper("favorite", "tokyo-night", "false")["hidden"], {})
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_refuses_bad_inputs_without_writing(self):
        self.run_helper("favorite", "../escape", "true", success=False)
        self.run_helper("hidden", "good", "true", "theme:../escape", success=False)
        self.assertFalse(self.path.exists())

    def test_refuses_corrupt_oversized_symlink_and_fifo(self):
        self.path.parent.mkdir(parents=True)
        for raw in [b'broken', b'{}', b'x' * 131073]:
            self.path.write_bytes(raw)
            self.run_helper("favorite", "good", "true", success=False)
            self.assertEqual(self.path.read_bytes(), raw)
        self.path.unlink()
        target = self.state / "untouched"
        target.write_text('do not overwrite')
        self.path.symlink_to(target)
        self.run_helper("favorite", "good", "true", success=False)
        self.assertEqual(target.read_text(), 'do not overwrite')
        self.path.unlink()
        os.mkfifo(self.path)
        self.run_helper("read", success=False)

    def test_favorite_backgrounds_round_trip(self):
        self.assertEqual(self.run_helper("read")["favoriteBackgrounds"], {})
        self.run_helper("favorite-background", "tokyo-night", "true", "theme:1.jpg")
        self.run_helper("favorite-background", "tokyo-night", "true", "extra:1.jpg")
        self.run_helper("favorite-background", "tokyo-night", "true", "theme:1.jpg")
        self.run_helper("hidden", "tokyo-night", "true", "theme:1.jpg")
        saved = json.loads(self.path.read_bytes())
        self.assertEqual(saved["version"], 2)
        self.assertEqual(saved["favoriteBackgrounds"], {"tokyo-night": ["theme:1.jpg", "extra:1.jpg"]})
        self.assertEqual(saved["hidden"], {"tokyo-night": ["theme:1.jpg"]})
        self.run_helper("favorite-background", "tokyo-night", "false", "theme:1.jpg")
        cleared = self.run_helper("favorite-background", "tokyo-night", "false", "extra:1.jpg")
        self.assertEqual(cleared["favoriteBackgrounds"], {})
        self.assertEqual(cleared["hidden"], {"tokyo-night": ["theme:1.jpg"]})
        self.run_helper("favorite-background", "tokyo-night", "true", "theme:../x", success=False)
        self.run_helper("favorite-background", "../x", "true", "theme:1.jpg", success=False)
        self.run_helper("favorite-background", "tokyo-night", "true", success=False)

    def test_version_1_migrates_without_loss(self):
        self.path.parent.mkdir(parents=True)
        old = b'{"version": 1, "favorites": ["retro-82"], "hidden": {"nord": ["theme:a.png"]}}'
        self.path.write_bytes(old)
        read = self.run_helper("read")
        self.assertEqual(read, {"version": 2, "favorites": ["retro-82"], "hidden": {"nord": ["theme:a.png"]},
                                "favoriteBackgrounds": {}})
        self.assertEqual(self.path.read_bytes(), old)  # reads never write
        self.run_helper("favorite-background", "nord", "true", "theme:b.png")
        self.assertEqual(json.loads(self.path.read_bytes()),
                         {"version": 2, "favorites": ["retro-82"], "hidden": {"nord": ["theme:a.png"]},
                          "favoriteBackgrounds": {"nord": ["theme:b.png"]}})

    def test_refuses_malformed_schema_without_writing(self):
        self.path.parent.mkdir(parents=True)
        for raw in [b'{"version": 2, "favorites": [], "hidden": {}}',
                    b'{"version": 1, "favorites": [], "hidden": {}, "favoriteBackgrounds": {}}',
                    b'{"version": true, "favorites": [], "hidden": {}}',
                    b'{"version": 3, "favorites": [], "hidden": {}, "favoriteBackgrounds": {}}',
                    b'{"version": 2, "favorites": [], "hidden": {}, "favoriteBackgrounds": []}',
                    b'{"version": 2, "favorites": [], "hidden": {}, "favoriteBackgrounds": {"a": ["x/y"]}}',
                    b'{"version": 2, "favorites": [], "hidden": {}, "favoriteBackgrounds": {"../a": []}}']:
            self.path.write_bytes(raw)
            self.run_helper("read", success=False)
            self.run_helper("favorite-background", "good", "true", "theme:1.jpg", success=False)
            self.assertEqual(self.path.read_bytes(), raw)

    def test_concurrent_updates_are_merged(self):
        processes = [subprocess.Popen(["python3", str(SCRIPT), "favorite", name, "true"],
                                      env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                     for name in ["one", "two", "three"]]
        for process in processes:
            process.communicate(timeout=8)
            self.assertEqual(process.returncode, 0)
        self.assertEqual(set(self.run_helper("read")["favorites"]), {"one", "two", "three"})


if __name__ == "__main__":
    unittest.main()
