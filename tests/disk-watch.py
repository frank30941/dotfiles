"""Exercise the collector on synthetic data without reading the real HOME."""
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "nix/modules/darwin/disk-watch.pl"

class DiskWatchTest(unittest.TestCase):
    def test_report_retains_last_two_samples_and_only_aggregates(self):
        with tempfile.TemporaryDirectory() as root:
            home = Path(root)
            (home / "Downloads").mkdir()
            (home / "Downloads/private-example").write_bytes(b"test")
            (home / ".colima").symlink_to(home / "Downloads", target_is_directory=True)
            env = {"HOME": root, "LC_ALL": "C"}
            dest = home / "Library/Application Support/dotfiles/disk-watch/report.json"
            subprocess.run(["/usr/bin/perl", str(SCRIPT)], env=env, check=True)
            old_sample = json.loads(dest.read_text())["samples"][0]
            old_sample["started_utc"] = "2026-01-01T00:00:00Z"
            dest.write_text(json.dumps({"schema": 1, "samples": [old_sample]}))
            subprocess.run(["/usr/bin/perl", str(SCRIPT)], env=env, check=True)
            previous = json.loads(dest.read_text())["samples"]
            self.assertEqual(previous[0], old_sample)
            subprocess.run(["/usr/bin/perl", str(SCRIPT)], env=env, check=True)
            raw = dest.read_text()
            report = json.loads(raw)
            self.assertEqual(report["schema"], 1)
            self.assertEqual(len(report["samples"]), 2)
            self.assertEqual(report["samples"][0], previous[1])
            for sample in report["samples"]:
                self.assertGreater(sample["available_kib"], 0)
                self.assertEqual(sample["directories"]["downloads"]["state"], "complete")
                self.assertEqual(sample["directories"]["minikube"], {"state": "absent"})
                self.assertEqual(sample["directories"]["colima"], {"state": "partial"})
            self.assertNotIn(root, raw)
            self.assertNotIn("private-example", raw)
            self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o600)
            self.assertEqual((home / "Downloads/private-example").read_bytes(), b"test")

if __name__ == "__main__":
    unittest.main()
