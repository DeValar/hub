"""The Mac's disk around a run of the iPhone e2e: somebody works on that Mac, a run never fills its disk. Not started with
less than LEAST free, and what a run cut short left behind (the bridge's time limit kills only the runner: its close()
never came) is taken away before the next one: its folder with the build, and its servers, by the pids it wrote down."""
import glob
import os
import shutil
import signal
import subprocess
import tempfile

LEAST = 25 * 10 ** 9
NAME = "hub-ios-e2e-"   # a run's folder in the temporary one
PIDS = "pids"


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


def remember(folder, pid, args):
    """A server of this run, for the next one to end if this run cannot."""
    with open(os.path.join(folder, PIDS), "a") as f:
        f.write(f"{pid} {' '.join(args[1:])}\n")


def _command(pid):
    return subprocess.run(["ps", "-p", str(pid), "-o", "args="], capture_output=True, text=True, timeout=20).stdout.strip()


def _end(folder):
    """The servers the run wrote down that are still those servers (a pid is given again to another program)."""
    try:
        with open(os.path.join(folder, PIDS)) as f:
            rows = [l.rstrip("\n").split(" ", 1) for l in f]
    except OSError:
        return []
    ended = []
    for row in rows:
        if len(row) == 2 and row[0].isdigit() and row[1] and _command(int(row[0])).endswith(row[1]):
            os.kill(int(row[0]), signal.SIGTERM)
            ended.append(row[0])
    return ended


def leftovers(log, mine=None):
    """Folders and servers of runs before this one (`mine`: its own folder). The runs go one at a time."""
    gone = []
    for d in sorted(glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), NAME + "*"))):
        if d == mine or os.path.islink(d) or not os.path.isdir(d):
            continue
        ended = _end(d)
        shutil.rmtree(d, ignore_errors=True)
        gone.append(os.path.basename(d) + (f" (servers {', '.join(ended)} ended)" if ended else ""))
    if gone:
        log("left by earlier runs, taken away:", ", ".join(gone))
    return gone
