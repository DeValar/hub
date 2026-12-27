#!/usr/bin/env python3
"""A stand of the hub's end of the channel for the phone app's tests (not the hub-connect service): a TLS 1.3 server
with a self-signed P-256 certificate for <route>.<s> and <route>-f.<s>, which hands each request to a page server on
this machine by the name the phone asked for (SNI): the page's port or Files'. The phone pins the printed `k`.

    fakehub.py --listen 127.0.0.1:18943 --web 18911 --files 18912 --route <26 base32> --s s1.example.test --dir DIR
               [--pair-token TOKEN [--name NAME]]

It prints one JSON line {"route", "s", "k", "listen"} and serves until killed. Each request goes with `Host:
127.0.0.1:<port>` and `Connection: close`, as a local browser would come; the phone's connection closes after each
answer too, unless the file `keep-alive` is in DIR — then it stays open for the next request, as the hub's own server
keeps it, and the file `frozen` makes the ones that served before it was written forget their requests without a word.
The service in front (splicing by SNI) and the hub's own identity of devices are the hub-connect slices; this stand only
lets the app's channel be tested."""
import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import select
import socket
import ssl
import subprocess
import threading
import time
import urllib.parse


def make_cert(d, route, s):
    key, crt = os.path.join(d, "hub.key"), os.path.join(d, "hub.crt")
    if not os.path.exists(crt):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                        "-keyout", key, "-out", crt, "-days", "3650", "-subj", f"/CN={route}.{s}",
                        "-addext", f"subjectAltName=DNS:{route}.{s},DNS:{route}-f.{s}"],
                       check=True, capture_output=True)
    der = subprocess.run(["openssl", "x509", "-in", crt, "-pubkey", "-noout"], check=True, capture_output=True).stdout
    spki = subprocess.run(["openssl", "pkey", "-pubin", "-outform", "DER"], input=der, check=True,
                          capture_output=True).stdout
    k = base64.urlsafe_b64encode(hashlib.sha256(spki).digest()).decode().rstrip("=")
    return key, crt, k


def read_head(conn):
    buf = b""
    while b"\r\n\r\n" not in buf:
        part = conn.recv(65536)
        if not part:
            return None, b""
        buf += part
        if len(buf) > 65536:
            return None, b""
    head, rest = buf.split(b"\r\n\r\n", 1)
    return head, rest


def pipe(a, b, quiet=lambda: False):
    """a to b until a ends; while quiet() the bytes are dropped and the connection stays open — a stream the network
    lost without a word (a phone back from the background, a NAT that forgot it)"""
    try:
        while True:
            data = a.recv(65536)
            if not data:
                break
            if quiet():
                # nothing reaches b; once its side has gone (the app ended the stream) this one ends too — b is TLS
                # (no MSG_PEEK), and a stream's client sends nothing more on it but its end
                r, _, _ = select.select([b], [], [], 0)
                if r and not b.recv(1):
                    break
                continue
            b.sendall(data)
    except OSError:
        pass
    finally:
        try:
            b.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def answer(conn, status, obj):
    body = json.dumps(obj).encode()
    conn.sendall(b"HTTP/1.1 %d X\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
                 % (status, len(body)) + body)


def signed(password):
    """The stand's sign-in cookie: of this password (a new one signs every phone out, as the hub's does; the hub's own
    cookie is signed, core/pagepass.py)."""
    return b"hub_e2e_pass=" + hashlib.sha256(password.encode()).hexdigest()[:16].encode()


def signin_gate(conn, lines, rest, d, web):
    """<dir>/password (its text the password): the hub's page with a password as the phone meets it through the channel
    (modules/web/signin.py; tests/test_connect_page.py holds the hub's real answers). Without the cookie hello and the
    page's requests hear 401 {code: "signin"}, the page's document is the sign-in form, and POST /signin sets the cookie
    (303 to the page) or shows the form again with what was wrong. True — answered here."""
    if not web:
        return False
    try:
        password = open(os.path.join(d, "password")).read().strip()
    except FileNotFoundError:   # (a test takes it away while the page's requests still come)
        return False
    if any(l.lower().startswith(b"cookie:") and signed(password) in l for l in lines[1:]):
        return False
    method, target = lines[0].split(b" ")[:2]
    path = target.split(b"?")[0]
    # the whole body first, whatever the answer: one left unread would reset the connection under it
    length = next((int(l.split(b":", 1)[1]) for l in lines[1:] if l.lower().startswith(b"content-length:")), 0)
    while len(rest) < length:
        part = conn.recv(65536)
        if not part:
            break
        rest += part
    if method == b"POST" and path == b"/signin":
        got = urllib.parse.parse_qs(rest[:length].decode("utf-8", "replace")).get("password", [""])[0]
        log_request(d, lines[0].decode(errors="replace"), "303" if got == password else "401")
        if got == password:
            conn.sendall(b"HTTP/1.1 303 See Other\r\nLocation: /\r\nCache-Control: no-store\r\nContent-Length: 0\r\n"
                         b"Set-Cookie: " + signed(password) + b"; Path=/; Max-Age=2592000; HttpOnly; SameSite=Lax\r\n"
                         b"Connection: close\r\n\r\n")
        else:
            signin_form(conn, 401, "Wrong password")
        return True
    log_request(d, lines[0].decode(errors="replace"), "401" if path not in (b"/", b"/index.html", b"/signin") else "200")
    if method == b"GET" and path in (b"/", b"/index.html", b"/signin"):
        signin_form(conn, 200, "")
    else:
        answer(conn, 401, {"error": "Sign in to the hub", "code": "signin"})
    return True


def signin_form(conn, status, said):
    """The hub's sign-in form, as modules/web/signin.page writes it (no-store, no ETag: the phone keeps no copy)."""
    warn = f'<p class="warn" role="alert">{said}</p>' if said else ""
    doc = ('<!doctype html><html lang="en" data-hub-state="signin"><head><meta charset="utf-8"><meta name="viewport" '
           'content="width=device-width,initial-scale=1"><title>Stand hub</title><style>:root{color-scheme:light dark}'
           'body{font:16px/1.5 system-ui,sans-serif;max-width:26em;margin:15vh auto;padding:0 1em}form{display:flex;'
           'flex-direction:column;gap:.5em;margin:1em 0}input,button{font:inherit;padding:.5em}.warn{color:#c33}'
           '@media(prefers-color-scheme:dark){.warn{color:#ff6b6b}}</style>'
           f'</head><body><h1>Stand hub</h1>{warn}<form method="post" action="/signin"><label for="p">Password</label>'
           '<input id="p" name="password" type="password" autocomplete="current-password" autofocus required>'
           '<button type="submit">Sign in</button></form></body></html>').encode()
    conn.sendall(b"HTTP/1.1 %d X\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\n"
                 b"Cache-Control: no-store\r\nConnection: close\r\n\r\n" % (status, len(doc)) + doc)


def pair(conn, rest, length, pairing):
    """/connect/v1/pair as the hub answers it (§3.3): the one-time token, then the CSR signed by the stand's CA."""
    while len(rest) < length:
        part = conn.recv(65536)
        if not part:
            break
        rest += part
    try:
        req = json.loads(rest[:length])
    except ValueError:
        return answer(conn, 400, {"code": "bad_request"})
    # <dir>/pair-again: a new QR's token (pairing again); the first one is spent once used
    again = os.path.join(pairing["dir"], "pair-again")
    fresh = open(again).read().strip() if os.path.exists(again) else ""
    if fresh and req.get("token") == fresh:
        os.remove(again)
    elif req.get("token") != pairing["token"] or pairing.get("used"):
        return answer(conn, 403, {"code": "pair_token"})
    pairing["used"] = True
    d = pairing["dir"]
    with open(os.path.join(d, "device.csr"), "w") as f:
        f.write(req["csr"])
    crt = os.path.join(d, "device.crt")
    subprocess.run(["openssl", "x509", "-req", "-in", os.path.join(d, "device.csr"), "-CA", pairing["ca"],
                    "-CAkey", pairing["ca_key"], "-days", "365", "-out", crt,
                    # random, as the hub's: the Keychain keeps one certificate per issuer and serial
                    "-set_serial", str(secrets.randbits(63))],
                   check=True, capture_output=True)
    spki = subprocess.run(["openssl", "req", "-in", os.path.join(d, "device.csr"), "-pubkey", "-noout"],
                          check=True, capture_output=True).stdout
    der = subprocess.run(["openssl", "pkey", "-pubin", "-outform", "DER"], input=spki, check=True,
                         capture_output=True).stdout
    device = base64.b32encode(hashlib.sha256(der).digest()).decode().lower()[:26]
    pairing["request"] = {k: v for k, v in req.items() if k != "csr"}
    with open(os.path.join(d, "paired.json"), "w") as f:   # what a test seals pushes with: the phone's push key
        json.dump({**pairing["request"], "device": None}, f)
    paired_device = os.path.join(d, "paired.json")
    with open(paired_device, "w") as f:
        json.dump({**pairing["request"], "device": device, "route": pairing["route"]}, f)
    answer(conn, 200, {"device": device, "cert": open(crt).read(), "hub": pairing["name"],
                       "status": "https://hub-connect.example.test/v1/route/" + pairing["route"]})


# The window's own checks, for a phone with no DevTools to ask (the iOS simulator): while <dir>/probe exists, the page's
# address answers this page instead of the hub's. It looks at what the window gives a page and posts it back; the
# stand writes it to <dir>/probe.json and the page then says "probe done" for the UI test to see.
PROBE_PAGE = b"""<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<title>probe</title><style>h1 { font: 20px sans-serif }</style><h1 id="s">probe running</h1>
<script src="/__probe.js"></script>"""   # (a style: the app's window takes a page without one for not there yet)
PROBE_JS = b"""(async () => {
  const r = { bridge: [typeof window.Capacitor, typeof window.webkit?.messageHandlers?.bridge, typeof window.androidBridge],
    handlers: Object.getOwnPropertyNames(window.webkit?.messageHandlers || {}),
    secure: isSecureContext, files: String(window.__hubFilesOrigin), ua: navigator.userAgent,
    fold: document.documentElement.getAttribute("data-hub-fold") };
  r.stranger = await fetch(location.origin + "/", { credentials: "omit" }).then((x) => x.status, (e) => String(e));
  r.mic = await navigator.mediaDevices.getUserMedia({ audio: true })
    .then((s) => (s.getTracks().forEach((t) => t.stop()), "ok"), (e) => e.name);
  r.cam = await navigator.mediaDevices.getUserMedia({ video: true }).then(() => "granted", (e) => e.name);
  await fetch("/__probe/result", { method: "POST", body: JSON.stringify(r) });
  document.getElementById("s").textContent = "probe done";
})();"""


def probe(conn, lines, rest, d):
    first = lines[0].split(b" ")
    path = first[1] if len(first) > 1 else b"/"
    if path == b"/__probe.js":
        return conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/javascript\r\nContent-Length: %d\r\n"
                            b"Connection: close\r\n\r\n" % len(PROBE_JS) + PROBE_JS)
    if path == b"/__probe/result":
        length = next((int(l.split(b":", 1)[1]) for l in lines[1:] if l.lower().startswith(b"content-length:")), 0)
        while len(rest) < length:
            part = conn.recv(65536)
            if not part:
                break
            rest += part
        with open(os.path.join(d, "probe.json"), "wb") as f:
            f.write(rest[:length])
        return answer(conn, 200, {"ok": True})
    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\n"
                 b"Cache-Control: no-store\r\nConnection: close\r\n\r\n" % len(PROBE_PAGE) + PROBE_PAGE)


PERF_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "perf.js")


def perf(conn, lines, rest, d, port):
    """While <dir>/perf exists: the hub's own page with the measuring script (perf.js) at the end of its document,
    the script itself, and the place its numbers are posted to (<dir>/perf.json). Anything else — None: as usual."""
    first = lines[0].split(b" ")
    method, path = first[0], (first[1] if len(first) > 1 else b"/")
    if path.split(b"?")[0] == b"/__perf.js":
        js = open(PERF_JS, "rb").read()
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/javascript\r\nContent-Length: %d\r\nCache-Control: no-store\r\n"
                     b"Connection: close\r\n\r\n" % len(js) + js)
        return True
    if path == b"/__perf/result":
        length = next((int(l.split(b":", 1)[1]) for l in lines[1:] if l.lower().startswith(b"content-length:")), 0)
        while len(rest) < length:
            part = conn.recv(65536)
            if not part:
                break
            rest += part
        with open(os.path.join(d, "perf.json"), "wb") as f:
            f.write(rest[:length])
        answer(conn, 200, {"ok": True})
        return True
    if method != b"GET" or path.split(b"?")[0] != b"/":
        return None
    up = socket.create_connection(("127.0.0.1", port))
    up.sendall(lines[0] + b"\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\nAccept-Encoding: identity\r\n\r\n" % port)
    raw = b""
    while True:
        part = up.recv(65536)
        if not part:
            break
        raw += part
    up.close()
    head, body = raw.split(b"\r\n\r\n", 1)
    hl = head.split(b"\r\n")
    if any(l.lower().startswith(b"transfer-encoding:") and b"chunked" in l.lower() for l in hl):
        plain, at = b"", 0
        while True:
            nl = body.index(b"\r\n", at)
            size = int(body[at:nl].split(b";")[0], 16)
            if size == 0:
                break
            plain += body[nl + 2:nl + 2 + size]
            at = nl + 2 + size + 2
        body = plain
    variant = re.sub(rb"[^a-z0-9]", b"", open(os.path.join(d, "perf"), "rb").read().strip())[:16]   # the mark's word
    body = body.replace(b"</body>", b'<script src="/__perf.js?v=%s"></script></body>' % variant, 1)
    kept = [l for l in hl[1:] if not l.lower().startswith((b"content-length:", b"transfer-encoding:", b"connection:"))]
    conn.sendall(b"\r\n".join([hl[0]] + kept + [b"Content-Length: %d" % len(body), b"Cache-Control: no-store",
                                                  b"Connection: close"]) + b"\r\n\r\n" + body)
    return True


def log_request(d, line, status):
    with open(os.path.join(d, "requests.log"), "a") as f:
        f.write(f"{status} {line}\n")


def serve(conn, ports, names, pairing, d, fixed=None, direct=None):
    """`fixed` — the page server's port of a direct listener (no SNI there: the listener says which name it is);
    `direct` — hello's `direct` (hub spec d3212826 §3.1) when the stand has direct ports"""
    try:
        port = fixed or ports.get(names.get(id(conn)) or "", ports["web"])
        last = None   # when this connection's last answer ended (kept open: <dir>/keep-alive)
        while True:
            head, rest = read_head(conn)
            if head is None:
                return
            frozen = os.path.join(d, "frozen")
            if last is not None and os.path.exists(frozen) and os.path.getmtime(frozen) > last:
                # <dir>/frozen: a connection that served before the mark was last written is one the network forgot
                # without a word (a phone back after a long while in the background): its request is taken and never
                # answered, the connection stays until the phone closes it
                log_request(d, head.split(b"\r\n")[0].decode(errors="replace") + " frozen", "-")
                while conn.recv(65536):
                    pass
                return
            if not one(conn, head, rest, port, ports, pairing, d, fixed, direct):
                return
            last = time.time()
    except OSError:
        pass
    finally:
        conn.close()


def one(conn, head, rest, port, ports, pairing, d, fixed, direct):
    """One request of the phone's connection. -> True when the answer left it open for the next one (<dir>/keep-alive:
    a framed answer of the page or Files, as the hub's own server keeps its connections; else each answer closes it)."""
    lines = head.split(b"\r\n")
    if pairing:
        length = next((int(l.split(b":", 1)[1]) for l in lines[1:] if l.lower().startswith(b"content-length:")), 0)
        if lines[0].startswith(b"POST /connect/v1/pair "):
            pair(conn, rest, length, pairing)
            return False
        if not conn.getpeercert():   # every other path: the device's certificate (§3.4)
            answer(conn, 403, {"code": "device_needed"})
            return False
        if os.path.exists(os.path.join(pairing["dir"], "revoked")):   # the test unpairs by this mark
            answer(conn, 403, {"code": "device_revoked"})
            return False
    if signin_gate(conn, lines, rest, d, port == ports["web"]):
        return False
    if lines[0].startswith(b"GET /api/app/hello"):   # as the hub's connect provider answers it (§3.5)
        mark = os.path.join(pairing["dir"], "mobile_min") if pairing else ""
        hello = {"v": 1, "hub": "main", "name": "Stand hub", "version": "0.0.0", "lang": "en",
                 "files": "https://" + next(n for n in ports if "-f." in n), "local": False,
                 "mobile_min": open(mark).read().strip() if mark and os.path.exists(mark) else None}
        if direct and not os.path.exists(os.path.join(d, "no-direct")):
            hello["direct"] = direct
        log_request(d, lines[0].decode(errors="replace") + (" direct" if fixed else ""), "200")
        answer(conn, 200, hello)
        return False
    if port == ports["web"] and os.path.exists(os.path.join(d, "probe")):
        probe(conn, lines, rest, d)
        return False
    if port == ports["web"] and os.path.exists(os.path.join(d, "perf")) and perf(conn, lines, rest, d, port):
        return False
    kept = []
    for l in lines[1:]:
        low = l.lower()
        if low.startswith((b"host:", b"connection:")):
            continue
        if low.startswith((b"origin:", b"referer:")):   # the hub's names back to the page server's own origins
            for name, p in ports.items():
                if "." in name:
                    l = re.sub(rb"https://" + re.escape(name.encode()) + rb"(:\d+)?", b"http://127.0.0.1:%d" % p, l)
        if low.startswith(b"accept-encoding:") and lines[0].startswith(b"GET /api/stream") and os.path.exists(os.path.join(d, "late-snapshot")):
            continue   # the late snapshot's stream is plain: a comment line can open it ahead of the snapshot
        kept.append(l)
    head = b"\r\n".join([lines[0], b"Host: 127.0.0.1:%d" % port, b"Connection: close"] + kept)
    # the whole body first (an SSL socket is not read and written from two threads at once), then the answer
    length = 0
    for l in kept:
        if l.lower().startswith(b"content-length:"):
            length = int(l.split(b":", 1)[1].strip() or 0)
    while len(rest) < length:
        part = conn.recv(65536)
        if not part:
            break
        rest += part
    stream = port == ports["web"] and lines[0].startswith(b"GET /api/stream")
    if not held(conn, d, lines[0], port == ports["web"], stream):
        return False
    up = socket.create_connection(("127.0.0.1", port))
    try:
        up.sendall(head + b"\r\n\r\n" + rest)
        if not stream and os.path.exists(os.path.join(d, "keep-alive")):
            # the next request read on this connection must start where this one ended: a body of its length only
            plain = len(rest) <= length and not any(l.lower().startswith(b"transfer-encoding:") for l in kept)
            return whole(conn, up, lines[0], d, fixed, plain)
        first = up.recv(65536)   # the status of every answer, for a test that wants no failed resource
        status = first.split(b" ", 2)[1].decode(errors="replace") if first.startswith(b"HTTP/") else "?"
        log_request(d, lines[0].decode(errors="replace") + (" direct" if fixed else ""), status)
        # <dir>/late-snapshot: the stream opens at once (its head and a comment line: the page's connection mark goes on),
        # the first snapshot itself comes this many seconds later (a plain stream: the request's Accept-Encoding is dropped)
        late = os.path.join(d, "late-snapshot")
        end = first.find(b"\r\n\r\n") + 4
        if stream and os.path.exists(late) and end > 4:
            conn.sendall(first[:end] + b": open\n\n")
            time.sleep(float(open(late).read().strip() or 6))
            first = first[end:]
        if first:
            conn.sendall(first)
        # <dir>/silent-streams: the page streams open before the mark was last written go silent (new ones flow)
        mark, began = os.path.join(d, "silent-streams"), time.time()
        pipe(up, conn, quiet=lambda: stream and os.path.exists(mark) and os.path.getmtime(mark) > began)
        return False
    finally:
        up.close()


def held(conn, d, line, web, stream):
    """What the stand's marks in DIR do to a request before it goes to the page server: it waits, or (False) it is cut."""
    # <dir>/drop-sends: a message to the hub is cut with no answer while the mark is there (no way to the hub for the
    # owner's words; the page itself still comes) — the phone app's outbox keeps them
    if web and line.startswith(b"POST /api/send ") and os.path.exists(os.path.join(d, "drop-sends")):
        log_request(d, line.decode(errors="replace") + " dropped", "-")
        return False
    slow = os.path.join(d, "slow-stream")   # a big hub's first state, megabytes through the channel: it comes late
    if stream and os.path.exists(slow):
        time.sleep(float(open(slow).read().strip() or 6))
    # <dir>/hold-stream: the same, for as long as the mark is there (a test that orders its steps by what happened, not by
    # the device's speed, lets the state come when it has seen what it waits for)
    while stream and os.path.exists(os.path.join(d, "hold-stream")):
        time.sleep(0.25)
    # <dir>/hold-page: the page's document is not answered while the mark is there (a hub whose page server hangs: the
    # channel stays open and says nothing)
    hold = os.path.join(d, "hold-page")
    if web and re.match(rb"^GET /(\?\S*)? HTTP", line):
        while os.path.exists(hold):
            time.sleep(0.25)
    return not web or held_file(conn, d, line)


def held_file(conn, d, line):
    """The same for the page's own files."""
    # <dir>/hold-files: scripts and styles wait while the mark is there (a page caught between its document and its files);
    # <dir>/held-files says that one does
    files = os.path.join(d, "hold-files")
    if line.startswith(b"GET /static/") and os.path.exists(files):
        open(os.path.join(d, "held-files"), "w").close()
    while line.startswith(b"GET /static/") and os.path.exists(files):
        time.sleep(0.25)
    if cut_script(d, line):
        log_request(d, line.decode(errors="replace") + " lost", "502")
        conn.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        return False
    return True


def cut_script(d, line):
    """<dir>/cut-script: the next script is lost on the way for this load of the page, answered 502 as a relay answers when
    the way broke (one cut with no answer the phone's proxy asks for again by itself): every ask of it, the page's preload
    and its import alike. The document asked again ends it, and the mark goes."""
    cut = os.path.join(d, "cut-script")
    if not os.path.exists(cut):
        return False
    with open(cut) as f:
        which = f.read()
    if which and re.match(rb"^GET /(\?\S*)? HTTP", line):
        os.remove(cut)
        return False
    if not re.match(rb"^GET /static/\S+\.js ", line):
        return False
    path = line.split()[1].decode()
    if not which:
        with open(cut, "w") as f:
            f.write(path)
    return which in ("", path)


def whole(conn, up, line, d, fixed, keepable=True):
    """The page server's whole answer (it closes after each), to the phone on a connection kept open when the answer
    says where it ends (a length, chunks, or no body) and the request ended where its length said (`keepable`); else as
    it is, and the connection closes."""
    data = b""
    while True:
        part = up.recv(65536)
        if not part:
            break
        data += part
    status = data.split(b" ", 2)[1].decode(errors="replace") if data.startswith(b"HTTP/") else "?"
    log_request(d, line.decode(errors="replace") + (" direct" if fixed else ""), status)
    end = data.find(b"\r\n\r\n")
    hl = data[:end].split(b"\r\n") if end >= 0 else []
    low = [h.lower() for h in hl]
    framed = end >= 0 and (status in ("204", "304") or line.startswith(b"HEAD ")
                           or any(h.startswith(b"content-length:") for h in low)
                           or any(h.startswith(b"transfer-encoding:") and b"chunked" in h for h in low))
    if not framed or not keepable:
        conn.sendall(data)
        return False
    hl = [h for h in hl if not h.lower().startswith(b"connection:")] + [b"Connection: keep-alive"]
    conn.sendall(b"\r\n".join(hl) + data[end:])
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", default="127.0.0.1:18943")
    ap.add_argument("--web", type=int, required=True)
    ap.add_argument("--files", type=int, required=True)
    ap.add_argument("--route", required=True)
    ap.add_argument("--s", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--pair-token", help="serve /connect/v1/pair with this one-time token, and require the device's "
                                         "certificate on every other path")
    ap.add_argument("--name", default="stand")
    ap.add_argument("--direct", help="the hub's direct port at home: ADDR,WEB_PORT,FILES_PORT — listeners on this machine's "
                                     "loopback, hello names ADDR (an emulator reaches the machine's loopback at its own "
                                     "private address); a file `no-direct` in DIR keeps it out of hello")
    a = ap.parse_args()
    os.makedirs(a.dir, exist_ok=True)
    key, crt, k = make_cert(a.dir, a.route, a.s)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(crt, key)
    pairing = None
    if a.pair_token:
        ca, ca_key = os.path.join(a.dir, "ca.crt"), os.path.join(a.dir, "ca.key")
        if not os.path.exists(ca):
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                            "-keyout", ca_key, "-out", ca, "-days", "3650", "-subj", "/CN=stand devices"],
                           check=True, capture_output=True)
        pairing = {"token": a.pair_token, "dir": a.dir, "ca": ca, "ca_key": ca_key, "name": a.name, "route": a.route}
        ctx.verify_mode = ssl.CERT_OPTIONAL   # pairing comes without a certificate; the rest is checked per path
        ctx.load_verify_locations(ca)
        ctx.post_handshake_auth = False
    names = {}
    ports = {f"{a.route}.{a.s}": a.web, f"{a.route}-f.{a.s}": a.files, "web": a.web}

    def sni(sock, name, _ctx):
        names[id(sock)] = name

    ctx.sni_callback = sni
    host, port = a.listen.rsplit(":", 1)
    srv = socket.create_server((host, int(port)))
    direct = None

    def listen(server, fixed=None):
        while True:
            raw, _ = server.accept()
            try:
                conn = ctx.wrap_socket(raw, server_side=True)
            except (ssl.SSLError, OSError) as e:
                print(f"handshake: {e}", flush=True)
                raw.close()
                continue
            threading.Thread(target=serve, args=(conn, ports, names, pairing, a.dir, fixed, direct), daemon=True).start()

    if a.direct:   # the hub's direct ports: the same TLS, the same devices, no SNI — the listener names the page or Files
        addr, dweb, dfiles = a.direct.split(",")
        direct = {"addrs": [addr], "web": int(dweb), "files": int(dfiles)}
        for dport, page in ((int(dweb), a.web), (int(dfiles), a.files)):
            threading.Thread(target=listen, args=(socket.create_server(("127.0.0.1", dport)), page), daemon=True).start()
    print(json.dumps({"route": a.route, "s": a.s, "k": k, "listen": a.listen}), flush=True)
    listen(srv)


if __name__ == "__main__":
    main()
