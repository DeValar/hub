"""What every `hub` command does is what main's does (tests/cliprobe.py --record): its exit code, its output, the facts it
puts into the core's mailbox and the programs it would start — for the commands of the texts sessions read, the help's
examples, each command's --help, bare, with an unknown flag and with a hanging --for; for the owner, the hub, an agent,
an executor, a plugin and a module; in English and Russian; with the core accepting and refusing. For a refactor of
bin/hub (commands moved into core/*cli.py) that must change nothing; a branch that changes a command on purpose has
nothing to prove here, so the test runs only when asked: HUB_TEST_CLI_RECORD=1 (both records on this machine, about a
minute each). By hand:
    python3 tests/cliprobe.py --record /tmp/after.json
    python3 tests/cliprobe.py --record /tmp/before.json <a copy of main with this tests/cliprobe.py>
    python3 tests/cliprobe.py --compare /tmp/before.json /tmp/after.json
Dev only (tools/test.py DEV_ONLY)."""
import tests  # noqa: F401 — hide the machine's settings
import json
import os
import shutil
import subprocess
import tempfile
import unittest

import platforms
from tests import cliprobe

ROOT = cliprobe.REPO


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


@unittest.skipUnless(os.environ.get("HUB_TEST_CLI_RECORD") == "1", "asked for by a refactor of bin/hub only")
class CliRecord(unittest.TestCase):
    def test_every_command_does_what_mains_does(self):
        base = git("merge-base", "main", "HEAD")   # where the branch left main: only its own commits are measured
        if not base or base == git("rev-parse", "HEAD"):   # main itself: its commit before
            base = git("rev-parse", "--verify", "-q", "HEAD^1^{commit}")
        if not base:
            self.skipTest("no main in this clone")
        tmp = tempfile.mkdtemp(prefix="hub-cli-record-")
        self.addCleanup(platforms.current.rmtree, tmp)
        archive = subprocess.run(["git", "archive", base], cwd=ROOT, check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=archive, check=True)
        if os.path.isdir(os.path.join(ROOT, "embed")) and not os.path.isdir(os.path.join(tmp, "embed")):
            shutil.copytree(os.path.join(ROOT, "embed"), os.path.join(tmp, "embed"),
                            ignore=shutil.ignore_patterns("__pycache__", ".git"))   # an embed of its own repository
        shutil.copy(os.path.join(ROOT, "tests", "cliprobe.py"), os.path.join(tmp, "tests", "cliprobe.py"))
        diff = cliprobe.differences(cliprobe.record(tmp), cliprobe.record(ROOT))
        shown = "\n".join(f"{k}\n  {base}: {json.dumps(a, ensure_ascii=False)[:400]}\n  now: "
                          f"{json.dumps(b, ensure_ascii=False)[:400]}" for k, a, b in diff[:15])
        self.assertEqual(len(diff), 0, f"{len(diff)} command lines do something else than on {base}:\n{shown}")


if __name__ == "__main__":
    unittest.main()
