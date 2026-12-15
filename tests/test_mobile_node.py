"""The phone app's own Node checks, without a device: mobile/test/*.test.mjs (the shell's list and pairing, the push
vectors, the page probes, the device test's screen pixels, view tree and timed grabs). `npm test` in mobile/ runs the same files; here
each one is a test that runs `node --test <file>`, so tools/test.py runs them too."""
import tests  # noqa: F401 — keep the machine's settings out
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
FILES = sorted((ROOT / "mobile" / "test").glob("*.test.mjs"))
EXPECTED = ("grabs", "hubcolor", "ink", "pair", "qrpick", "rows", "screen", "shell", "skip", "stateprobe", "views")


@unittest.skipUnless(NODE, "Node is required for the phone app's checks")
class MobileNode(unittest.TestCase):
    def run_file(self, path):
        result = subprocess.run([NODE, "--test", str(path.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True,
                                timeout=120)
        self.assertEqual(result.returncode, 0, (result.stdout[-4000:] + "\n" + result.stderr[-2000:]).strip())

    def test_every_check_file_is_there(self):
        names = {f.name.removesuffix(".test.mjs") for f in FILES}
        self.assertEqual(sorted(set(EXPECTED) - names), [], "a check file is missing: its checks would not run")


def _check(path):
    def test(self):
        self.run_file(path)
    test.__doc__ = f"node --test mobile/test/{path.name}"
    return test


for _path in FILES:   # one test per file: a red one names its file, and the runner can split them
    setattr(MobileNode, "test_" + _path.name.removesuffix(".test.mjs").replace("-", "_"), _check(_path))


if __name__ == "__main__":
    unittest.main()
