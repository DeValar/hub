"""The Mac's disk around a run of the iPhone e2e: somebody works on that Mac, a run never fills its disk. Not started with
less than LEAST free, and what a run cut short left behind (the bridge's time limit kills only the runner: its close()
never came) is taken away before the next one: what still runs of it, and its folder with the build."""
import glob
import os
import shutil
import signal
import subprocess
import tempfile
import time

LEAST = 25 * 10 ** 9
NAME = "hub-ios-e2e-"   # a run's folder in the temporary one
PIDS, KEPT = "pids", "kept"


def free(path=None):
    return shutil.disk_usage(path or tempfile.gettempdir()).free


def say(n):
    return f"{n / 10 ** 9:.1f} GB free"


def enough(log, least=LEAST):
    """Raises when the disk has less than `least` free: nothing is built then."""
    n = free()
    log("disk:", say(n))
    if n < least:
        raise RuntimeError(f"not started: {say(n)}, a run needs {least / 10 ** 9:.0f}")


def _running():
    """{pid: its command line}"""
    try:
        r = subprocess.run(["ps", "-axo", "pid=,args="], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    rows = [l.strip().split(" ", 1) for l in r.stdout.splitlines()]
    return {int(r[0]): r[1].strip() for r in rows if len(r) == 2}


def remember(folder, pid, args):
    """A server of this run, for the next one to end if this run cannot."""
    with open(os.path.join(folder, PIDS), "a") as f:
        f.write(f"{pid} {' '.join(args[1:])}\n")


def remember_me(folder):
    """The run's own script: it may go on after its runner is gone."""
    me = os.getpid()
    remember(folder, me, ["", *_running().get(me, "").split(" ")[1:]])


def keep(folder):
    """Left there on purpose (--keep)."""
    open(os.path.join(folder, KEPT), "w").close()


def _of(folder):
    """What still runs of that run: what it wrote down and is still that program (a pid is given again to another one),
    and whatever was started on its folder (xcodebuild). Never this script."""
    running, mine = _running(), set()
    try:
        with open(os.path.join(folder, PIDS)) as f:
            rows = [l.rstrip("\n").split(" ", 1) for l in f]
    except OSError:
        rows = []
    for row in rows:
        if len(row) == 2 and row[0].isdigit() and row[1] and running.get(int(row[0]), "").endswith(row[1]):
            mine.add(int(row[0]))
    mine |= {pid for pid, args in running.items() if folder + os.sep in args}
    return sorted(mine - {os.getpid()})


def _end(folder, wait=10):
    pids = _of(folder)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:   # gone by itself meanwhile
            pass
    until = time.time() + wait
    while pids and time.time() < until and _of(folder):
        time.sleep(0.5)
    return pids


def leftovers(log, mine=None):
    """Folders of runs before this one (`mine`: its own), and what still runs of them. The runs go one at a time."""
    gone = []
    for d in sorted(glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), NAME + "*"))):
        if d == mine or os.path.islink(d) or not os.path.isdir(d) or os.path.exists(os.path.join(d, KEPT)):
            continue
        ended = _end(d)
        shutil.rmtree(d, ignore_errors=True)
        gone.append(os.path.basename(d) + (f" (ended {', '.join(map(str, ended))})" if ended else "")
                    + (" — not all of it" if os.path.exists(d) else ""))
    if gone:
        log("left by earlier runs, taken away:", ", ".join(gone))
    return gone
