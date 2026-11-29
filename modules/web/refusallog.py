"""A line in the hub's log (the web server's stderr, logs/hub-up.log) for each refusal the page server gives a client:
401, 403, 429 and 503 on any path (sign-in, access, not from the page, busy, starting), and any 4xx/5xx the page itself
answers on a module's path (/api/mod/…, /mod/…/view/…); a module's own answers passed through are not refusals.
Without it a refusal a phone got could not be found on the hub afterwards.

The line: local time, code, method, path without the query, Host, the connection's peer, "proxy" when it came through
one (the peer is then the proxy's; a forwarded client address is not trusted and not logged). A public peer address is
cut to its network (203.0.113.x): the log goes into the support file; loopback, private and tailnet addresses stay
whole — they tell the owner's own devices apart. Bounded: the same code + path + Host + peer is written at most once per
WINDOW (the next line of it counts the repeats in between), and at most BURST lines per WINDOW in all (a scan of many
paths: the next line says how many were not shown).
"""
import ipaddress
import re
import sys
import threading
import time

WINDOW = 600.0    # seconds: one line per code + path + Host + peer; BURST lines in all
BURST = 20
KEEP = 1024       # remembered keys; past it the oldest go (a repeat of a forgotten one is written as new)
CODES = (401, 403, 429, 503)   # refusals on any path; on a module's path every code from 400 up
MODULE = re.compile(r"/api/mod/|/mod/[^/?]+/view(?:[/?]|$)")
# 10/8, 172.16/12, 192.168/16 (RFC 1918), 100.64/10 (tailnets, RFC 6598), 169.254/16 and fe80::/10 (link), fc00::/7 (ULA)
OWN = tuple(ipaddress.ip_network(n) for n in ((0x0A000000, 8), (0xAC100000, 12), (0xC0A80000, 16), (0x64400000, 10),
                                               (0xA9FE0000, 16), "fc00::/7", "fe80::/10"))


def _clean(text, limit):
    """Printable, one line, at most `limit` characters: a header is the client's text."""
    text = "".join(c if c.isprintable() and c != " " else "?" for c in str(text or "-"))
    return text[:limit] + ("..." if len(text) > limit else "")


def _peer(peer):
    """A public address cut to its network; any other as is."""
    try:
        ip = ipaddress.ip_address(str(peer).split("%", 1)[0])
    except ValueError:
        return peer
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback or any(ip.version == n.version and ip in n for n in OWN):
        return peer
    if ip.version == 4:
        return ".".join(str(ip).split(".")[:3]) + ".x"
    return ":".join(ip.exploded.split(":")[:3]) + "::x"


class Log:
    def __init__(self, clock=time.monotonic, wall=time.time, out=None, window=WINDOW, burst=BURST, keep=KEEP):
        self.clock, self.wall, self.out = clock, wall, out
        self.window, self.burst, self.keep = window, burst, keep
        self.lock = threading.Lock()
        self.seen = {}        # key -> [clock of its last line, repeats since]
        self.lines = []       # clocks of the lines within the window
        self.hidden = 0       # refusals not shown over BURST

    def note(self, code, method, path, host, peer, proxy=False):
        """Write one refusal unless the same one was written within the window. Returns the line, or None."""
        path = _clean((path or "").partition("?")[0], 200)
        host, peer, method = _clean(host, 100), _clean(_peer(peer), 60), _clean(method, 10)
        key = (code, path, host, peer)
        with self.lock:
            now = self.clock()
            last = self.seen.get(key)
            if last and now - last[0] < self.window:
                last[1] += 1
                return None
            self.lines = [t for t in self.lines if now - t < self.window]
            if len(self.lines) >= self.burst:
                self.hidden += 1
                return None
            self.lines.append(now)
            repeats, hidden = (last[1] if last else 0), self.hidden
            self.hidden = 0
            self.seen.pop(key, None)
            self.seen[key] = [now, 0]
            while len(self.seen) > self.keep:
                self.seen.pop(next(iter(self.seen)))
        line = (f"web refused: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(self.wall()))} {code} {method} {path}"
                f" host={host} peer={peer}" + (" proxy" if proxy else "")
                + (f" (+{repeats} same since the last line)" if repeats else "")
                + (f" ({hidden} other refusals not shown)" if hidden else ""))
        try:
            print(line, file=self.out or sys.stderr, flush=True)
        except (OSError, ValueError):
            pass
        return line


LOG = Log()


def refusal(code, path):
    """Whether the page's answer `code` on `path` is a refusal to write down."""
    return code in CODES or code >= 400 and bool(MODULE.match(path or ""))


def note(h, code, log=None):
    """For the page's Handler h answering `code` (its log_request): the line, if it is a refusal and due. Never raises —
    the answer matters more."""
    try:
        code = int(code)
    except (TypeError, ValueError):
        return None   # "-": not a status
    command = getattr(h, "command", None)
    if not command:
        return None   # a request line that did not parse: its path is the previous request's on this connection
    try:
        path = h.path
        if not refusal(code, path):
            return None
        from modules.tailnet import access
        peer, headers = h.client_address[0], getattr(h, "headers", None) or {}
        return (log or LOG).note(code, command, path, headers.get("Host"), peer,
                                 proxy=bool(headers) and access.via_proxy(peer, headers))
    except Exception as e:  # noqa: BLE001
        print(f"web: refusal not logged: {e!r}", file=sys.stderr, flush=True)
        return None
