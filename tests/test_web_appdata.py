"""The page's side of the phone app's own store (appdata.js, spec d3626933 §2.3–2.4): what it asks the app's proxy and
how — a write after a pause, a removal at once, on the way out only what fits the browser's keepalive budget (the big
value waits for the page's next turn in front), every change with X-Hub; and nothing at all outside the app. Node with
a fake fetch and a manual clock."""
import tests  # noqa: F401
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node is required for the appdata fixture")
class AppData(unittest.TestCase):
    def js(self, body, agent="Mozilla/5.0 AgentsHub/1.0 (iOS) AgentsHubSwitch/1 AgentsHubCache/1 AgentsHubData/1"):
        prelude = r'''
import assert from 'node:assert/strict';
import fs from 'node:fs';
let now = 0, serial = 0;
const timers = new Map(), sent = [], on = {};
globalThis.setTimeout = (fn, ms = 0) => { const id = ++serial; timers.set(id, {fn, at: now + ms}); return id; };
globalThis.clearTimeout = (id) => timers.delete(id);
const tick = (ms) => { now += ms; for (const [id, t] of [...timers]) if (t.at <= now) { timers.delete(id); t.fn(); } };
Object.defineProperty(globalThis, 'navigator', {value: {userAgent: AGENT}, configurable: true});
globalThis.document = {visibilityState: 'visible', addEventListener: (e, fn) => { (on['doc:' + e] ||= []).push(fn); }};
globalThis.addEventListener = (e, fn) => { (on[e] ||= []).push(fn); };
let answer = () => ({status: 200, body: '{}'});
globalThis.fetch = async (url, init = {}) => {
  sent.push({url, method: init.method || 'GET', keepalive: !!init.keepalive, hub: init.headers?.['X-Hub'], body: init.body});
  const a = answer(url, init);
  return {ok: a.status < 300, status: a.status, json: async () => JSON.parse(a.body), headers: {get: (h) => (a.headers || {})[h] ?? null}};
};
const m = await import('data:text/javascript;base64,' + Buffer.from(fs.readFileSync('modules/web/static/js/appdata.js', 'utf8')).toString('base64'));
const hide = () => { document.visibilityState = 'hidden'; for (const fn of on['doc:visibilitychange'] || []) fn(); };
'''.replace("AGENT", repr(agent))
        result = subprocess.run([NODE, "--input-type=module", "-e", prelude + body], cwd=ROOT, capture_output=True,
                                text=True, encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])

    def test_a_write_waits_for_the_pause_a_removal_goes_at_once_every_change_with_x_hub(self):
        self.js(r"""
assert.equal(m.on, true);
m.put('route', '#/s/maps'); m.put('route', '#/s/tiles');
assert.equal(sent.length, 0);
tick(m.DELAY);
assert.deepEqual(sent.map((s) => [s.method, s.url, s.body, s.hub, s.keepalive]), [['PUT', '/__app/kv/route', '#/s/tiles', '1', false]]);
m.put('hub.drafts', null, 0);
assert.deepEqual(sent.at(-1), {url: '/__app/kv/hub.drafts', method: 'DELETE', keepalive: false, hub: '1', body: undefined});
""")

    def test_on_the_way_out_only_what_fits_the_keepalive_budget_goes_and_the_rest_waits(self):
        self.js(r"""
m.put('feeds.maps', 'x'.repeat(400 * 1024));   // a feed: big
m.put('route', '#/s/maps');
m.put('hub.drafts', '{"a":{"text":"half"}}');
hide();
assert.deepEqual(sent.map((s) => [s.url, s.keepalive]).sort(), [['/__app/kv/hub.drafts', true], ['/__app/kv/route', true]]);
assert.ok(sent.reduce((n, s) => n + (s.body?.length || 0), 0) < 64 * 1024);
// back in front: the big one goes with the next pause
document.visibilityState = 'visible';
m.put('route', '#/s/tiles');
tick(m.DELAY);
assert.deepEqual(sent.slice(2).map((s) => [s.url, s.keepalive]).sort(), [['/__app/kv/feeds.maps', false], ['/__app/kv/route', false]]);
""")

    def test_reads_and_the_outbox(self):
        self.js(r"""
answer = (url) => url.startsWith('/__app/kv?') ? {status: 200, body: JSON.stringify({values: {route: '#/s/maps'}})}
  : url === '/__app/outbox' ? {status: 200, body: JSON.stringify({entries: [{id: 'outbox.0123456789', state: 'waiting'}]})}
  : {status: 204, body: ''};
assert.deepEqual(await m.load(['route', 'feeds.*']), {route: '#/s/maps'});
assert.equal(sent[0].url, '/__app/kv?keys=' + encodeURIComponent('route,feeds.*'));
assert.deepEqual(await m.outbox(), [{id: 'outbox.0123456789', state: 'waiting'}]);
assert.equal(await m.again('outbox.0123456789'), true);
assert.equal(await m.drop('outbox.0123456789'), true);
assert.deepEqual(sent.slice(-2).map((s) => [s.method, s.url, s.hub]),
  [['POST', '/__app/outbox/outbox.0123456789/again', '1'], ['DELETE', '/__app/outbox/outbox.0123456789', '1']]);
assert.equal(m.kept({headers: {get: (h) => h === 'X-Hub-Outbox' ? 'kept' : null}}), true);
assert.equal(m.kept({headers: {get: () => null}}), false);
answer = () => ({status: 404, body: '{"error":"not_found"}'});   // an app whose window keeps nothing
assert.deepEqual(await m.load(['route']), {});
assert.deepEqual(await m.outbox(), []);
""")

    def test_outside_the_app_nothing_is_asked(self):
        self.js(r"""
assert.equal(m.on, false);
m.put('route', '#/s/maps'); tick(1000); hide();
assert.deepEqual(await m.load(['route']), {});
assert.deepEqual(await m.outbox(), []);
assert.equal(sent.length, 0);
""", agent="Mozilla/5.0 AgentsHub/1.0 (iOS) AgentsHubSwitch/1 AgentsHubCache/1")
