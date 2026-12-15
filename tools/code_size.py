#!/usr/bin/env python3
"""The size ratchet of the source code: big functions and big files may shrink, not grow.

What is measured (the Python standard library only):
- every Python function or method of the shipped code (SCOPE) whose cyclomatic complexity is over FUNC_CCN: its
  complexity and its code lines;
- every source file (Python, the page's JS, the phone app's Swift, Kotlin and JS) over FILE_LINES code lines.
Code lines are the lines that are neither blank nor only a comment; a Python docstring does not count, and a file's
count leaves out the heads of its functions (their decorators and def lines; a function's own count keeps its def
line): a comment costs nothing, a split costs only its glue.

The baseline (tools/code_size.json) holds today's numbers. tests/test_code_size.py fails when a recorded function or
file grows, or a new one crosses its threshold; the failure names it and says how to split it. A function moved to
another file under the same name (Outer.name) keeps its record (a move is not a growth).
It fails too when the baseline holds room the tree does not use: a record more than SLACK code lines over the fact, or
a function that is gone or under its threshold — room left in the baseline would quietly fill up again. A recorded
file keeps its record when it gets under FILE_LINES: a file cut down to a few hundred lines may not grow back to 1000.
After a shrink, `python3 tools/code_size.py --update` lowers the baseline and drops what is gone; it never raises a
number, so a growth cannot be written into it — split the code instead. It writes nothing while a new function over
the threshold is not accounted for. A split leaves parts, some of them still over
the threshold, and glue lines (a call, a return): `--update --split <path::function>` records the parts, if together
they hold no more complexity than left the split function plus one each (a function's own count starts at one), and
lets the split function's file grow by SPLIT_GLUE lines for each function it gained.

Complexity is McCabe's count, as common tools count it: 1, plus one for each if/elif, conditional expression, loop,
except clause, match case, comprehension loop and its conditions, assert, and for each extra operand of and/or. A nested
function is measured on its own and does not add to the one around it. JS, Swift and Kotlin are measured by file length
only: their functions would need a parser the standard library does not have.
"""
import argparse
import ast
import fnmatch
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(ROOT, "tools", "code_size.json")
FUNC_CCN = 15        # a function with a higher complexity is recorded
FILE_LINES = 1000    # a file with more code lines is recorded
SPLIT_GLUE = 2       # code lines a split may add to its file for each new function: the call to it, its return
SLACK = 20           # code lines a record may stay over the fact before the baseline must be lowered
# the shipped code; tests/ and evals/ are left out: a test file grows with the cases it holds
SCOPE = ("core/", "bin/", "modules/", "tools/", "hosts/", "platforms/", "relay/", "connect/", "mobile/")
OTHER_SOURCE = (".js", ".mjs", ".swift", ".kt")   # measured by file length only
SKIP = ("*/vendor/*", "*.min.js")   # someone else's code (the embeds and the delivery server are outside SCOPE)
UNTRACKED = " (not in git yet: if it is no code of the hub, delete it or ignore it in .gitignore)"
SPLIT_HOW = ("split it: move a branch or a family of cases into a function of its own (a dispatch table by kind keeps "
             "the order of a long if-chain), or move helpers into a module; then lower the baseline with "
             "`python3 tools/code_size.py --update`")
LOWER = "lower the baseline: `python3 tools/code_size.py --update`"


def _python(rel, path):
    if rel.endswith(".py"):
        return True
    if os.path.splitext(rel)[1] or not rel.startswith("bin/"):
        return False
    try:
        with open(path, "rb") as f:
            return b"python" in f.readline()
    except OSError:
        return False


def _git_files(root, *which):
    out = subprocess.run(["git", "-C", root, "ls-files", "-z", *which, "--", *SCOPE], capture_output=True, timeout=60,
                         check=True).stdout.decode()
    return {r for r in out.split("\0") if r}


def files(root=ROOT):
    """(relative path, "py" | "other", not in git yet) of the measured files: git's list where there is one, with
    the new files not yet added (the tests run before a commit); a walk otherwise."""
    try:
        tracked = _git_files(root, "--cached")
        rels = tracked | _git_files(root, "--others", "--exclude-standard")
    except (OSError, subprocess.SubprocessError):
        rels = set()
        for top in SCOPE:
            for d, subdirs, names in os.walk(os.path.join(root, top)):
                subdirs[:] = [s for s in subdirs if s not in ("node_modules", "__pycache__", "build", ".gradle", "Pods")]
                rels |= {os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/") for n in names}
        tracked = rels
    found = []
    for rel in sorted(rels):
        path = os.path.join(root, rel)
        if any(fnmatch.fnmatch(rel, p) for p in SKIP) or not os.path.isfile(path):
            continue
        if _python(rel, path):
            found.append((rel, "py", rel not in tracked))
        elif rel.endswith(OTHER_SOURCE):
            found.append((rel, "other", rel not in tracked))
    return found


def _code_lines(text, comment):
    """The numbers (1-based) of the lines that are neither blank nor only a comment."""
    out = set()
    in_block = False
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if comment == "//":
            s, in_block = _outside_blocks(s, in_block)
        if s and not s.startswith(comment):
            out.add(i)
    return out


def _outside_blocks(s, in_block):
    """The code of a line outside the /* */ comments that open at its start, and whether one is still open at its end.
    A /* after code is read as code, as are the lines after it: a /* in a regex or a string must not hide the code
    below (a count may be too high, never too low)."""
    while True:
        if in_block:
            end = s.find("*/")
            if end < 0:
                return "", True
            s, in_block = s[end + 2:].strip(), False
        if not s.startswith("/*"):
            return s, False
        s, in_block = s[2:], True


def complexity(node):
    """McCabe's complexity of one function, without the functions and classes nested in it."""
    n = 1
    todo = list(ast.iter_child_nodes(node))
    while todo:
        x = todo.pop()
        if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(x, (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.Assert,
                          ast.match_case)):
            n += 1
        elif isinstance(x, ast.BoolOp):
            n += len(x.values) - 1
        elif isinstance(x, ast.comprehension):
            n += 1 + len(x.ifs)
        todo.extend(ast.iter_child_nodes(x))
    return n


def _docstring(node):
    body = node.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        return set(range(body[0].lineno, body[0].end_lineno + 1))
    return set()


def _head(node):
    """A function's or class's head: its decorators and def line(s), its docstring."""
    first = min([node.lineno] + [d.lineno for d in node.decorator_list])
    return set(range(first, node.body[0].lineno)) | _docstring(node)


def python_file(rel, text):
    """({key: (complexity, code lines)} of a Python file's functions, the file's code lines, its number of
    functions); key is "path::Outer.name"."""
    tree = ast.parse(text, rel)
    code = _code_lines(text, "#")
    found, heads, count = {}, _docstring(tree), 0

    def walk(node, prefix):
        nonlocal heads, count
        for x in ast.iter_child_nodes(node):
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qual = f"{prefix}{x.name}"
                head = _head(x)
                heads |= head
                if not isinstance(x, ast.ClassDef):
                    count += 1
                    lines = code & set(range(x.lineno, x.end_lineno + 1))
                    key, k = f"{rel}::{qual}", 2
                    while key in found:   # the same name defined twice (a conditional definition)
                        key, k = f"{rel}::{qual}#{k}", k + 1
                    found[key] = (complexity(x), len(lines - _docstring(x)))
                walk(x, qual + ".")
            else:
                walk(x, prefix)
    walk(tree, "")
    return found, len(code - heads), count


def measure(root=ROOT):
    """{"functions": {key: [ccn, lines]}, "files": {path: [code lines, functions]}} of what is over its threshold;
    "all": {key: ccn} of every function, "sizes": {path: [code lines, functions]} of every file, "new": the files not
    in git yet."""
    funcs, sizes, every, new, every_file = {}, {}, {}, [], {}
    for rel, kind, untracked in files(root):
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
            text = f.read()
        if untracked:
            new.append(rel)
        if kind == "py":
            found, n, count = python_file(rel, text)
            every.update({key: ccn for key, (ccn, _) in found.items()})
            funcs.update({key: [ccn, lines] for key, (ccn, lines) in found.items() if ccn > FUNC_CCN})
        else:
            n, count = len(_code_lines(text, "//")), 0
        every_file[rel] = [n, count]
        if n > FILE_LINES:
            sizes[rel] = [n, count]
    return {"functions": funcs, "files": sizes, "all": every, "sizes": every_file, "new": new}


def _size(now, rel):
    """[code lines, functions] of a file of the tree, under the threshold too; None when it is gone."""
    return (now.get("sizes") or now["files"]).get(rel)


def load(path=None):
    with open(path or BASELINE, encoding="utf-8") as f:
        return json.load(f)


def save(base, path=None):
    """One entry per line, sorted: two branches that touch different entries merge without a conflict."""
    path = path or BASELINE
    out = ["{", f' "thresholds": {json.dumps(base["thresholds"])},']
    for part in ("functions", "files"):
        items = sorted(base[part].items())
        out.append(f' "{part}": {{')
        out += [f"  {json.dumps(k)}: {json.dumps(v)}{',' if i < len(items) - 1 else ''}" for i, (k, v) in enumerate(items)]
        out.append(" }," if part == "functions" else " }")
    out.append("}")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(path + ".tmp", path)


def _qual(key):
    return key.split("::", 1)[1].split("#")[0]


def moved(now, base):
    """{new key: old key} for a function that left its recorded file under the same name (Outer.name): it is held to
    the old record, not taken for a new one."""
    gone = [k for k in base if k not in now]
    out = {}
    for key in now:
        if key in base:
            continue
        same = [g for g in gone if _qual(g) == _qual(key) and g not in out.values()]
        if same:
            out[key] = max(same, key=lambda g: base[g][0])
    return out


def compare(now, base):
    """The lines of what grew or newly crossed a threshold, and of the room the baseline holds unused; empty when the
    tree keeps to the baseline."""
    return _compare_functions(now, base) + _compare_files(now, base)


def _compare_functions(now, base):
    problems = []
    bf, nf = base["functions"], now["functions"]
    move = moved(nf, bf)
    for key, (ccn, lines) in sorted(nf.items()):
        was = bf.get(key) or bf.get(move.get(key, ""))
        path, qual = key.split("::", 1)
        path += UNTRACKED if path in now.get("new", ()) else ""
        if was is None:
            problems.append(f"{path}: {qual} — a new function with complexity {ccn} (over {FUNC_CCN}); {SPLIT_HOW}. If "
                            "it is a part of a recorded function you split: `python3 tools/code_size.py --update "
                            "--split <path::that function>`")
        elif ccn > was[0] or lines > was[1]:
            problems.append(f"{path}: {qual} grew — complexity {was[0]} → {ccn}, code lines {was[1]} → {lines}; "
                            f"{SPLIT_HOW}")
        elif was[1] - lines > SLACK:
            problems.append(f"{path}: {qual} is {was[1] - lines} code lines under its record ({was[1]} → {lines}); "
                            f"{LOWER}")
    for key in sorted(set(bf) - set(nf) - set(move.values())):
        path, qual = key.split("::", 1)
        problems.append(f"{path}: {qual} is gone or under complexity {FUNC_CCN}, its record stays; {LOWER}")
    return problems


def _compare_files(now, base):
    problems = []
    for rel, (n, _) in sorted(now["files"].items()):
        if rel not in base["files"]:
            shown = rel + (UNTRACKED if rel in now.get("new", ()) else "")
            problems.append(f"{shown}: {n} code lines, over {FILE_LINES}; move a part into a module of its own")
    for rel, (was, _) in sorted(base["files"].items()):
        n = (_size(now, rel) or [None])[0]
        if n is None:
            problems.append(f"{rel} is gone, its record stays; {LOWER}")
        elif n > was:
            problems.append(f"{rel} grew — code lines {was} → {n}; move a part into a module of its own, then "
                            "`python3 tools/code_size.py --update` (after a split of a function in it: --split)")
        elif was - n > SLACK:
            problems.append(f"{rel} is {was - n} code lines under its record ({was} → {n}); {LOWER}")
    return problems


def held(key, now, base):
    """The complexity a split function holds now, under the threshold too: where it was, or where it went under the
    same Outer.name (the most of such, the least credit); 0 when it is gone."""
    every = now.get("all") or {}
    if key in every:
        return every[key]
    went = [ccn for k, ccn in every.items() if _qual(k) == _qual(key) and k not in base["functions"]]
    return max(went, default=0)


def lowered(now, base, splits=None):
    """The baseline after a shrink: lower numbers kept, what is gone dropped, nothing raised. With splits ({key of a
    split function: its complexity now}) the new functions over the threshold are recorded, if together they hold no
    more than the complexity that left the split ones plus one each, and the split ones' files may grow by SPLIT_GLUE
    lines for each function they gained. Returns (baseline, refusal or None)."""
    bf, nf = base["functions"], now["functions"]
    move = moved(nf, bf)
    splits = dict(splits or {})
    for key, old in move.items():   # a split function moved too: what it holds now is where it went
        if old in splits:
            splits[old] = max(splits[old], nf[key][0])
    funcs, parts = {}, {}
    for key, (ccn, lines) in nf.items():
        was = bf.get(key) or bf.get(move.get(key, ""))
        if was:
            funcs[key] = [min(ccn, was[0]), min(lines, was[1])]
        else:
            parts[key] = [ccn, lines]
    why = _split_refusal(bf, parts, splits)
    split_files = set()
    if splits and not why:   # a split function's file, and the one it moved to
        funcs.update(parts)
        split_files = {s.split("::", 1)[0] for s in splits} | {k.split("::", 1)[0] for k, old in move.items()
                                                                if old in splits}
    return {"thresholds": base["thresholds"], "functions": funcs, "files": _lowered_files(now, base, split_files)}, why


def _lowered_files(now, base, split_files):
    """The files' records after a shrink, kept under the threshold too (dropped only when the file is gone); a file of
    a split may grow by the glue of the functions it gained. The count of functions only grows between splits: deleted
    helpers do not pay for the glue of later ones."""
    sizes = {}
    for rel, (was, was_count) in base["files"].items():
        got = _size(now, rel)
        if got is None:
            continue
        n, count = got
        split = rel in split_files
        glue = SPLIT_GLUE * max(0, count - was_count) if split else 0
        sizes[rel] = [min(n, was + glue), count if split else max(count, was_count)]
    return sizes


def _split_refusal(bf, parts, splits):
    """Why the new functions over the threshold (parts) are not recorded as the parts of the split ones; None when they
    are, or when there are none."""
    unknown = [s for s in splits if s not in bf]
    if parts and not splits:
        return "new functions over the threshold; split them, or name the function they came from with --split"
    if unknown:
        return f"not in the baseline: {', '.join(unknown)}"
    kept = [s for s in splits if splits[s] >= bf[s][0]]
    if kept:   # a split's glue is paid by what left the function: one that lost nothing earns its file no lines
        return f"not split, its complexity is the recorded one or more: {', '.join(kept)}"
    left = sum(bf[s][0] - splits[s] for s in splits)
    held = sum(ccn for ccn, _ in parts.values())
    if held > left + len(parts):
        return (f"the parts hold complexity {held}, more than left the split functions ({left}) plus one each "
                f"({len(parts)}): split them further")
    return None


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--update", action="store_true", help="lower the baseline after a shrink (never raises it)")
    p.add_argument("--split", action="append", default=[], metavar="PATH::FUNCTION",
                   help="with --update: the recorded function you split; its parts over the threshold are recorded")
    p.add_argument("--init", action="store_true", help="write the first baseline (refused when there is one)")
    p.add_argument("--top", type=int, default=0, help="print the N most complex functions")
    a = p.parse_args(argv)
    now = measure()
    if a.init:
        if os.path.exists(BASELINE):
            print(f"{os.path.relpath(BASELINE, ROOT)} exists: --update lowers it; a growth is split, not recorded")
            return 2
        save({"thresholds": {"function_ccn": FUNC_CCN, "file_lines": FILE_LINES}, **now})
        print(f"baseline: {len(now['functions'])} functions, {len(now['files'])} files")
        return 0
    if a.top:
        for key, (ccn, lines) in sorted(now["functions"].items(), key=lambda kv: -kv[1][0])[:a.top]:
            print(f"{ccn:6} {lines:6}  {key}")
        return 0
    if a.split and not a.update:
        p.error("--split goes with --update")
    if a.update:
        base = load()
        new, why = lowered(now, base, {s: held(s, now, base) for s in a.split})
        if why:   # not saved: a lowered record of a split function would take the credit of its split away
            print(f"the baseline is left as it was: {why}")
            for line in compare(now, base):
                print(line)
            return 1
        save(new)
        print(f"baseline: {len(new['functions'])} functions, {len(new['files'])} files")
    problems = compare(now, load())
    for line in problems:
        print(line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
