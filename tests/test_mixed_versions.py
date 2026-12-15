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
PARTS = ("core.daemon", "modules.web.server", "modules.telegram.bot", "modules.files.server", "modules.watch.watch",
         "modules.update.update", "modules.scheduler.clock", "modules.tailnet.run", "modules.browser.run")

CHILD = r"""
import ast, importlib, json, os, sys
tree, parts = sys.argv[1], sys.argv[2].split(",")
sys.path.insert(0, tree)
os.chdir(tree)
loaded = []
for p in parts:
    try:
        importlib.import_module(p)
        loaded.append(p)
    except Exception as e:   # a part this tree has not: nothing of it runs
        pass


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


print(json.dumps({"loaded": loaded, "wanted": len(wanted)}), flush=True)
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
    if not tip or tip == git("rev-parse", "HEAD"):   # main itself: its commit before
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


class MixedVersions(unittest.TestCase):
    def extract(self, ref, into):
        names = [n for n in TREE if git("cat-file", "-t", f"{ref}:{n}") == "tree"]
        archive = subprocess.run(["git", "archive", ref, "--", *names], cwd=ROOT, check=True,
                                 capture_output=True).stdout
        os.makedirs(into)
        subprocess.run(["tar", "-x", "-C", into], input=archive, check=True)
        if os.path.isdir(os.path.join(ROOT, "embed")) and not os.path.isdir(os.path.join(into, "embed")):
            # an embed kept as a repository of its own is not in the core's history: the same on both sides
            shutil.copytree(os.path.join(ROOT, "embed"), os.path.join(into, "embed"), symlinks=True,
                            ignore=shutil.ignore_patterns("__pycache__", ".git"))

    def broken(self, start, then, tmp):
        """What the code of `start` held in a process fails to import lazily once `then` is in place, and not before."""
        def probe(swap_to):
            tree = os.path.join(tmp, "tree")
            platforms.current.rmtree(tree) if os.path.isdir(tree) else None
            os.makedirs(tree)
            put(start, tree)
            env = {**os.environ, "HUB_STATE_DIR": os.path.join(tmp, "state"), "HUB_CONFIG_DIR": os.path.join(tmp, "cfg"),
                   "PYTHONDONTWRITEBYTECODE": "1"}
            errors = os.path.join(tmp, "stderr.txt")   # a file, not a pipe: a chatty import never blocks the child
            with open(errors, "w+", encoding="utf-8") as err:
                child = subprocess.Popen([sys.executable, "-c", CHILD, tree, ",".join(PARTS)], cwd=tree, env=env,
                                         text=True, encoding="utf-8", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=err)
                try:
                    head = json.loads(child.stdout.readline() or "null")   # the child's first line, or its end
                    err.seek(0)
                    self.assertTrue(head and head["loaded"], err.read()[-3000:] if head is None else head)
                    put(swap_to, tree)
                    out, _ = child.communicate("swap\n", timeout=600)
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait()
                err.seek(0)
                self.assertEqual(child.returncode, 0, err.read()[-3000:])
            return json.loads(out.strip().splitlines()[-1])
        before = probe(start)   # its own tree in place: what fails anyway (a platform's module, an optional one)
        after = probe(then)
        return {k: v for k, v in after.items() if k not in before}

    def test_a_new_file_that_wants_a_new_name_of_a_loaded_module_shows(self):
        """The case it is for: a name moved, and a file the parts load lazily (core/criticroute.py, hubd's critic)
        imports it from a module hubd holds from its start (core/daemon.py) — the earlier process lacks it."""
        tmp = tempfile.mkdtemp(prefix="hub-mixed-")
        self.addCleanup(platforms.current.rmtree, tmp)
        new = os.path.join(tmp, "new")
        os.makedirs(new)
        put(ROOT, new)
        with open(os.path.join(new, "core", "daemon.py"), "a", encoding="utf-8") as f:
            f.write("\nMOVED_PROBE = 1\n")
        path = os.path.join(new, "core", "criticroute.py")
        with open(path, encoding="utf-8") as f:
            body = f.read()
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("from core.daemon import MOVED_PROBE  # noqa: F401\n" + body)
        got = self.broken(ROOT, new, tmp)
        self.assertIn("cannot import name 'MOVED_PROBE'", " ".join(got.values()), got)

    def test_the_earlier_parts_import_the_new_files_and_back(self):
        found = earlier()
        if not found:
            self.skipTest("no earlier release or main in this clone (a published snapshot)")
        tmp = tempfile.mkdtemp(prefix="hub-mixed-")
        self.addCleanup(platforms.current.rmtree, tmp)
        for label, (ref, ways) in found.items():
            old = os.path.join(tmp, "old-" + ref.replace("/", "_").replace("^", "_"))
            self.extract(ref, old)
            with self.subTest(earlier=label, way="update"):
                self.assertEqual(self.broken(old, ROOT, tmp), {}, f"the parts of {label} after the update to this tree")
            if "rollback" in ways:
                with self.subTest(earlier=label, way="rollback"):
                    self.assertEqual(self.broken(ROOT, old, tmp), {},
                                     f"the parts of this tree after a rollback to {label}")


if __name__ == "__main__":
    unittest.main()
