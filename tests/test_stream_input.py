"""A session's stdin is written by the process's own thread. hubd wrote it under its tick: a live claude (or codex) that
stopped reading filled the pipe, and the write held the whole core - other sessions got nothing, the pulse and the
timers stood - until that process died. Now a write waits for its line a moment, then the line waits in the process's
queue in order, the core goes on, and the process gets it when it reads again; a stop ends the process and its writer."""
import tests  # noqa: F401 — do not see the machine's settings
import os
import sys
import threading
import time
import types
import unittest
from unittest import mock

from core import journal
from core.daemon import Hub
from hosts import codex, streamjson
from hosts.streamjson import StreamHost, StreamProcess
from tests import test_stream_hubd as hubd


def pipe_proc(cls):
    """A process stand-in whose stdin is a real pipe nobody reads yet; -> (proc, read end)."""
    r, w = os.pipe()
    popen = types.SimpleNamespace(stdin=open(w, "w", encoding="utf-8"), poll=lambda: None, pid=4242)
    proc = cls(popen) if cls is StreamProcess else cls(popen, "sid", False)
    return proc, r


def read_all(fd):
    out = b""
    while True:
        got = os.read(fd, 1 << 16)
        if not got:
            return out
        out += got


class WriterQueue(unittest.TestCase):
    def check(self, cls):
        proc, r = pipe_proc(cls)
        self.addCleanup(os.close, r)
        big = "x" * 1_000_000   # far over any pipe buffer

        def writes():
            proc.write({"n": 1, "text": big})
            proc.write({"n": 2})
            proc.write({"n": 3})
        caller = threading.Thread(target=writes, daemon=True)
        caller.start()
        caller.join(5)
        stuck = caller.is_alive()
        if stuck:   # the old code: the caller is held by the pipe until somebody reads
            read_all_later = threading.Thread(target=read_all, args=(r,), daemon=True)
            read_all_later.start()
        self.assertFalse(stuck, "the caller is held by a pipe nobody reads")
        proc.close_input()
        with self.assertRaises(ValueError):
            proc.write({"n": 4})   # after release, as a write to a closed pipe
        lines = read_all(r).decode("utf-8").split(os.linesep)
        self.assertEqual([line[:7] for line in lines], ['{"n": 1', '{"n": 2', '{"n": 3', ""])   # in order, then EOF
        proc.input_thread.join(10)
        self.assertFalse(proc.input_thread.is_alive())

    def test_claude_lines_wait_in_order_and_the_close_comes_after_them(self):
        self.check(StreamProcess)

    def test_codex_lines_wait_in_order_and_the_close_comes_after_them(self):
        self.check(codex.CodexProcess)

    def test_a_broken_pipe_fails_the_write_as_before_and_every_later_one(self):
        proc, r = pipe_proc(StreamProcess)
        os.close(r)   # the process is gone
        with self.assertRaises(OSError):
            proc.write({"n": 1})
        with self.assertRaises(OSError):
            proc.write({"n": 2})

    def test_a_queue_over_its_limit_is_refused(self):
        proc, r = pipe_proc(StreamProcess)
        self.addCleanup(os.close, r)
        with mock.patch.object(streamjson, "INPUT_MAX", 100_000), mock.patch.object(streamjson, "INPUT_WAIT", 0.05):
            proc.write({"text": "x" * 200_000})   # into an empty queue: goes whatever its size
            with self.assertRaises(OSError):
                proc.write({"text": "y" * 10})
        proc.close_input()
        read_all(r)

    def test_a_stand_in_without_a_pipe_is_written_at_once(self):
        import io
        proc = StreamProcess(types.SimpleNamespace(stdin=io.StringIO(), poll=lambda: None, pid=1))
        proc.write({"n": 1})
        self.assertEqual(proc.popen.stdin.getvalue(), '{"n": 1}\n')
        self.assertIsNone(proc.input_thread)


class DeafEngine(unittest.TestCase):
    """hubd with the fake claude: session a stops reading its stdin, session b goes on."""
    setUp, tearDown, cli, sess, send, delivered, events, new_session, repo = (
        hubd.StreamHubdTest.setUp, hubd.StreamHubdTest.tearDown, hubd.StreamHubdTest.cli, hubd.StreamHubdTest.sess, hubd.StreamHubdTest.send,
        hubd.StreamHubdTest.delivered, hubd.StreamHubdTest.events, hubd.StreamHubdTest.new_session, hubd.StreamHubdTest.repo)
    until = hubd.StreamHubdTest.until

    def new_hub(self):
        self.deaf = os.path.join(self.state, "hear-again")
        host = StreamHost(self.state, claude=(sys.executable, hubd.FAKE), env={"FAKE_TURN_S": "0.2", "FAKE_DEAF_FILE": self.deaf})
        return Hub(self.state, host, registry_dir=os.path.join(self.state, "registry"))

    def ticking(self):
        """The core's ticks in their own thread (a stuck tick must not hang the test): -> the counter, stopped at cleanup."""
        ticks, stop = [0], threading.Event()

        def loop():
            while not stop.is_set():
                self.hub.tick()
                ticks[0] += 1
                time.sleep(0.03)
        t = threading.Thread(target=loop, daemon=True)
        t.start()

        def end():
            stop.set()
            if t.is_alive():   # the old code: the tick is stuck in the write until that process dies
                for p in list(self.hub.host.procs.values()):
                    if p.popen.poll() is None:
                        p.popen.kill()
            t.join(20)
        self.addCleanup(end)
        return ticks, end

    def wait(self, pred, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if pred():
                return True
            time.sleep(0.1)
        return False

    def mine(self, name, text):
        return [m for m in list(self.hub.state["messages"].values()) if m["session"] == name and text in m["text"]]

    def deafen_a(self):
        self.new_session("a")
        self.new_session("b")
        mid = self.send("a", "/deaf")
        self.until(lambda: self.delivered(mid) and self.sess("a")["state"] == "idle")

    def test_another_session_and_the_tick_go_on_while_one_process_does_not_read(self):
        self.deafen_a()
        ticks, end = self.ticking()
        self.cli("message.received", to="a", text="big " + "x" * 400_000)
        self.assertTrue(self.wait(lambda: any(m["state"] == "typing" for m in self.mine("a", "big "))))
        before = ticks[0]
        self.cli("message.received", to="b", text="second")
        self.assertTrue(self.wait(lambda: any(m["state"] == "delivered" for m in self.mine("b", "second"))),
                        "session b got nothing while a does not read")
        self.assertGreater(ticks[0] - before, 3)
        end()
        # a stop does not wait for the stuck write: the process ends, and its writer with it
        proc, said = self.hub.host.procs["a"], []
        stop = threading.Thread(target=lambda: said.append(self.hub.host.release("a", now=True)), daemon=True)
        stop.start()
        stop.join(10)
        self.assertEqual(said, [streamjson.RELEASING])   # answered, not stuck behind the write
        proc.leaving.join(streamjson.STOP_WAIT + 10)
        proc.input_thread.join(10)
        self.assertIsNotNone(proc.popen.poll())
        self.assertFalse(proc.input_thread.is_alive())

    def test_the_line_reaches_the_process_when_it_reads_again_in_order(self):
        self.deafen_a()
        ticks, end = self.ticking()
        self.cli("message.received", to="a", text="big " + "x" * 400_000)
        self.assertTrue(self.wait(lambda: any(m["state"] == "typing" for m in self.mine("a", "big "))))
        self.cli("message.received", to="a", text="after")
        self.assertTrue(self.wait(lambda: self.mine("a", "after")))   # queued behind the line a has not read
        open(self.deaf, "w").close()   # it reads again
        self.assertTrue(self.wait(lambda: all(m["state"] == "delivered" for m in self.mine("a", "big ") + self.mine("a", "after"))
                                  and self.mine("a", "after"), timeout=20))
        end()
        heads = [e["data"].get("prompt_head", "") for e in journal.read(self.hub.journal.path)
                 if e["type"] == "turn.started" and e["entity"] == "a"]
        self.assertEqual([h.split("] ", 1)[-1][:5] for h in heads[-2:]], ["big x", "after"])
        self.assertEqual(len([h for h in heads if "big x" in h]), 1)   # once


if __name__ == "__main__":
    unittest.main()
