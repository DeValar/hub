"""An update in place under live processes: a hub from git fast-forwards its tree while hubd, the page, the bot and the
other parts started before keep the earlier code in memory until the full restart. Whatever that code imports lazily
(an import inside a function) loads the NEW file, and the new file's own imports take names from the EARLIER modules
already in memory: a name moved to a module of its own and imported from there by the new code breaks an old process
(the critic of the plan of the five big files: an old bot → modules.update.update → a name its old module lacks). The
same holds the other way on a rollback.

The test starts each long-lived part's module on the earlier tree in a process of its own, puts the other tree in place,
and runs every lazy import of the code that process holds; what fails only after the swap is the finding. The earlier
code is the last release and main where the branch left it (the code a live hub from git runs); a clone without them
skips. So a move of
names goes in two releases: the new names first, the callers move to them after a full restart.
Dev only (tools/test.py DEV_ONLY): it reads the history of this clone."""
import tests  # noqa: F401 — keep the machine's settings out
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import platforms

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TREE = ("core", "modules", "platforms", "i18n", "hosts", "hooks", "observers", "embed")
# the modules the long-lived parts run (bin/hubd, hub-telegram, hub-files, hub-watch, hub-update, hubsched, the page)
# a part is its module and what it loads at its start besides (hubd: its session host, core/daemon.make_host)
PARTS = ("core.daemon+hosts.streamjson+hosts.codex", "modules.web.server", "modules.telegram.bot", "modules.files.server", "modules.watch.watch",
         "modules.update.update", "modules.scheduler.clock", "modules.tailnet.run", "modules.browser.run")

CHILD = r"""
import ast, importlib, json, os, sys
tree, part = sys.argv[1], sys.argv[2]
sys.path.insert(0, tree)
os.chdir(tree)
main, *also = part.split("+")
if not os.path.isfile(os.path.join(tree, *main.split(".")) + ".py"):   # a part this tree has not: nothing of it runs
    print(json.dumps({"absent": True}), flush=True)
    sys.exit(0)
for name in [main] + [m for m in also if os.path.isfile(os.path.join(tree, *m.split(".")) + ".py")]:
    importlib.import_module(name)   # one part, alone in its process, as it runs; failing to start is a failure


def lazy(name, path):
    # the imports inside functions of one module: [(module, name or None)]
    with open(path, encoding="utf-8") as f:
        tree_ = ast.parse(f.read())
    pkg = name if path.endswith("__init__.py") else name.rpartition(".")[0]
    out = []
    for fn in ast.walk(tree_):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for x in ast.walk(fn):
            if isinstance(x, ast.Import):
                out += [(a.name, None) for a in x.names]
            elif isinstance(x, ast.ImportFrom):
                base = x.module or ""
                if x.level:
                    up = pkg.split(".")
                    up = up[:len(up) - x.level + 1]
                    base = ".".join(up + ([base] if base else []))
                out += [(base, a.name) for a in x.names if a.name != "*"]
    return out


ours = ("core", "modules", "platforms", "hosts", "i18n", "embed")
held = {n: m.__file__ for n, m in list(sys.modules.items())
        if getattr(m, "__file__", None) and os.path.realpath(m.__file__).startswith(os.path.realpath(tree) + os.sep)}
wanted = sorted({w for n, f in held.items() if f.endswith(".py") for w in lazy(n, f) if w[0].split(".")[0] in ours},
                key=lambda w: (w[0], w[1] or ""))


def run():
    bad = {}
    for mod, name in wanted:
        try:
            m = importlib.import_module(mod)
            if name and not hasattr(m, name):
                importlib.import_module(mod + "." + name)
        except BaseException as e:   # noqa: BLE001 — a new file failing in any way in the old process is the finding
            bad[f"{mod}:{name}"] = f"{type(e).__name__}: {e}"[:300]
    return bad


print(json.dumps({"loaded": part, "wanted": len(wanted)}), flush=True)
if sys.stdin.readline().strip() == "swap":
    print(json.dumps(run()), flush=True)
"""


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def earlier():
    """{label: (ref, ways)} of the code a live hub may run when it meets this tree: main where the branch left it, or
    the commit before (main itself) — updated from and rolled back to; the last release — updated from (the release's
    own rollback finds the code of the release after it, not this tree)."""
    out = {}
    tag = next(iter(git("tag", "--list", "v[0-9]*", "--merged", "HEAD", "--sort=-v:refname").split()), None)
    if tag:
        out[f"release {tag}"] = (tag, ("update",))
    tip = git("merge-base", "main", "HEAD")   # where the branch left main: what a hub ran before it came
    label = "main where the branch left it"
    if tip and tip == git("rev-parse", "HEAD"):   # main itself: its commit before; no main — nothing to measure
        tip, label = git("rev-parse", "--verify", "-q", "HEAD^1^{commit}"), "the commit before"
    if tip:
        out[label] = (tip, ("update", "rollback"))
    return out


def put(src, dst):
    """The tree of src in place of dst's, as git leaves it after a fast-forward: the files replaced, not the folder."""
    for n in TREE:
        platforms.current.rmtree(os.path.join(dst, n)) if os.path.isdir(os.path.join(dst, n)) else None
        if os.path.isdir(os.path.join(src, n)):
            shutil.copytree(os.path.join(src, n), os.path.join(dst, n), symlinks=True,
                            ignore=shutil.ignore_patterns("__pycache__", "node_modules", "*.pyc"))


def extract(ref, into):
    names = [n for n in TREE if git("cat-file", "-t", f"{ref}:{n}") == "tree"]
    archive = subprocess.run(["git", "archive", ref, "--", *names], cwd=ROOT, check=True, capture_output=True).stdout
    os.makedirs(into)
    subprocess.run(["tar", "-x", "-C", into], input=archive, check=True)
    if os.path.isdir(os.path.join(ROOT, "embed")) and not os.path.isdir(os.path.join(into, "embed")):
        # an embed kept as a repository of its own is not in the core's history: the same on both sides
        shutil.copytree(os.path.join(ROOT, "embed"), os.path.join(into, "embed"), symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", ".git"))


class MixedVersions(unittest.TestCase):
    """One test per long-lived part (each in a process of its own, as it runs): the earlier trees are extracted once."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="hub-mixed-")
        cls.found = {}
        for label, (ref, ways) in earlier().items():
            old = os.path.join(cls.tmp, "old-" + ref.replace("/", "_").replace("^", "_"))
            extract(ref, old)
            cls.found[label] = (old, ways)

    @classmethod
    def tearDownClass(cls):
        platforms.current.rmtree(cls.tmp)

    def broken(self, start, then, part):
        """What the code of `start` one part holds fails to import lazily once `then` is in place, and not before."""
        tmp = tempfile.mkdtemp(prefix="probe-", dir=self.tmp)

        def probe(swap_to):
            tree = os.path.join(tmp, "tree")
            platforms.current.rmtree(tree) if os.path.isdir(tree) else None
            os.makedirs(tree)
            put(start, tree)
            env = {**os.environ, "HUB_STATE_DIR": os.path.join(tmp, "state"), "HUB_CONFIG_DIR": os.path.join(tmp, "cfg"),
                   "PYTHONDONTWRITEBYTECODE": "1"}
            errors = os.path.join(tmp, "stderr.txt")   # a file, not a pipe: a chatty import never blocks the child

            def said():   # read apart from the child's handle: its write position stays its own
                with open(errors, encoding="utf-8", errors="replace") as f:
                    return f.read()[-3000:]
            with open(errors, "w", encoding="utf-8") as err:   # this probe's only
                child = subprocess.Popen([sys.executable, "-c", CHILD, tree, part], cwd=tree, env=env, text=True,
                                         encoding="utf-8", stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
                try:
                    head = json.loads(child.stdout.readline() or "null")   # the child's first line, or its end
                    self.assertTrue(head and (head.get("loaded") or head.get("absent")), said())
                    if head.get("absent"):
                        child.wait(60)
                        return None
                    put(swap_to, tree)
                    out, _ = child.communicate("swap\n", timeout=600)
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait()
            self.assertEqual(child.returncode, 0, said())
            return json.loads(out.strip().splitlines()[-1])
        before = probe(start)   # its own tree in place: what fails anyway (a platform's module, an optional one)
        if before is None:
            return {}
        return {k: v for k, v in probe(then).items() if k not in before}

    def test_an_old_bot_meets_a_new_update_that_wants_a_new_name(self):
        """The case it is for (the plan of the five big files): a name moved to core/statemark.py, and the new
        modules/update/update.py imports it from there; an earlier bot holds core.statemark from its start and loads
        the new update lazily (its INSTALL_FLAG) — the earlier statemark lacks the name."""
        new = os.path.join(tempfile.mkdtemp(prefix="new-", dir=self.tmp), "tree")
        os.makedirs(new)
        put(ROOT, new)
        with open(os.path.join(new, "core", "statemark.py"), "a", encoding="utf-8") as f:
            f.write("\nMOVED_PROBE = 1\n")
        path = os.path.join(new, "modules", "update", "update.py")
        with open(path, encoding="utf-8") as f:
            body = f.read()
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("from core.statemark import MOVED_PROBE  # noqa: F401\n" + body)
        got = self.broken(ROOT, new, "modules.telegram.bot")
        self.assertIn("cannot import name 'MOVED_PROBE'", got.get("modules.update.update:INSTALL_FLAG", ""), got)

    def check(self, part):
        if not self.found:
            self.skipTest("no earlier release or main in this clone (a published snapshot)")
        for label, (old, ways) in self.found.items():
            with self.subTest(earlier=label, way="update"):
                self.assertEqual(self.broken(old, ROOT, part), {}, f"{part} of {label} after the update to this tree")
            if "rollback" in ways:
                with self.subTest(earlier=label, way="rollback"):
                    self.assertEqual(self.broken(ROOT, old, part), {},
                                     f"{part} of this tree after a rollback to {label}")


for _part in PARTS:
    setattr(MixedVersions, "test_the_earlier_" + _part.split("+")[0].replace(".", "_") + "_imports_the_new_files_and_back",
            lambda self, part=_part: self.check(part))


if __name__ == "__main__":
    unittest.main()
