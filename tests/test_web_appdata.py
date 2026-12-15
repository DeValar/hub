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
const settle = () => new Promise((r) => setImmediate(r));   // the answers of the writes on their way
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
await settle();
// back in front: what the way out held back goes at once, with no change of its own
document.visibilityState = 'visible';
for (const fn of on['doc:visibilitychange'] || []) fn();
tick(0);
assert.deepEqual(sent.slice(2).map((s) => [s.url, s.keepalive]), [['/__app/kv/feeds.maps', false]]);
""")

    def test_on_pagehide_a_write_at_once_goes_with_keepalive_though_the_page_still_reads_visible(self):
        self.js(r"""
for (const fn of on.pagehide || []) fn();                  // a reload: pagehide comes while still "visible"
m.put('hub.drafts', '{"a":{"text":"typed just now"}}', 0);
assert.deepEqual(sent.map((s) => [s.url, s.keepalive]), [['/__app/kv/hub.drafts', true]]);
""")

    def test_a_write_the_app_did_not_take_for_a_passing_reason_is_tried_again_a_refusal_is_not(self):
        self.js(r"""
let status = 0;
answer = () => ({status, body: '{}'});
m.put('hub.drafts', null, 0);                              // a sent draft's removal: no answer
await settle();
assert.equal(sent.length, 1);
status = 204;
tick(m.AGAIN);
assert.deepEqual(sent.map((s) => s.method), ['DELETE', 'DELETE']);   // tried again
await settle();
tick(10000);
assert.equal(sent.length, 2);                              // taken: no more
status = 503;
m.put('route', '#/s/a', 0); await settle();
status = 204;
m.put('route', '#/s/b');                                   // a newer value came meanwhile: it wins, not the failed one
tick(m.AGAIN);
await settle();
assert.deepEqual(sent.slice(2).map((s) => s.body), ['#/s/a', '#/s/b']);
status = 413;
m.put('feeds.big', 'x', 0); await settle();
tick(10000);
assert.equal(sent.filter((s) => s.url === '/__app/kv/feeds.big').length, 1);   // refused (full): not again
""")

    def test_tries_end_later_each_time_and_its_disk_is_a_refusal(self):
        self.js(r"""
answer = () => ({status: 0, body: ''});
m.put('route', '#/s/a', 0);
for (let i = 0; i < 10; i++) { await settle(); tick(m.LONGEST); }
assert.equal(sent.length, m.MOST_TRIES);                   // a few times, then no more
const gaps = [];
sent.length = 0;
m.put('route', '#/s/b', 0); await settle();
let last = now;
for (let i = 0; i < 6; i++) { tick(1000); await settle(); if (sent.length > gaps.length + 1) { gaps.push(now - last); last = now; } }
assert.ok(sent.length >= 2 && gaps[0] >= m.AGAIN, JSON.stringify(gaps));
answer = () => ({status: 507, body: '{"error":"disk"}'});   // the phone's disk: not tried again
sent.length = 0;
m.put('feeds.x', 'x'.repeat(1000), 0); await settle(); tick(m.LONGEST); await settle();
assert.equal(sent.filter((s) => s.url === '/__app/kv/feeds.x').length, 1);
""")

    def test_an_older_write_that_failed_never_comes_back_over_a_newer_one_sent_on_the_way_out(self):
        self.js(r"""
let fail = true;
const pending = [];
answer = () => ({status: 204, body: ''});
const real = globalThis.fetch;
globalThis.fetch = (url, init) => { if (init.body === '#/s/a') return new Promise((r) => pending.push(() => r(fail ? Promise.reject(new Error('cut')) : real(url, init)))); return real(url, init); };
m.put('route', '#/s/a', 0);                                // on its way, slow
m.put('route', '#/s/b');                                   // waits for it
hide();                                                    // the way out sends the newer one at once
assert.equal(sent.at(-1).body, '#/s/b');
pending.shift()();                                         // the older one fails now
await settle(); tick(m.LONGEST); await settle();
assert.equal(sent.filter((s) => s.body === '#/s/a').length, 0, 'the older value is not sent again');
""")

    def test_the_keepalive_budget_is_for_every_write_on_its_way_together(self):
        self.js(r"""
const held = [];
const real = globalThis.fetch;
globalThis.fetch = (url, init) => new Promise((r) => held.push(() => r(real(url, init))));
const half = 'y'.repeat(35 * 1024);
m.put('one', half); hide();                                // on its way, with keepalive
m.put('two', half, 0);                                     // a second write on the way out: the budget is the same one
held.forEach((f) => f()); await settle();
const kept = sent.filter((s) => s.keepalive);
assert.equal(kept.length, 1, 'the two together are past 64 KiB');
assert.ok(kept.reduce((n, s) => n + s.body.length, 0) < 64 * 1024);
""")

    def test_one_write_of_a_name_at_a_time_in_order(self):
        self.js(r"""
let release;
answer = () => ({status: 204, body: ''});
const slow = globalThis.fetch;
globalThis.fetch = (url, init) => { if (!release) return new Promise((r) => { release = () => r(slow(url, init)); }); return slow(url, init); };
m.put('route', '#/s/a', 0);
m.put('route', '#/s/b', 0);                                // the first is still on its way: this one waits for it
assert.deepEqual(sent.map((s) => s.body), []);
release(); await settle();
tick(m.DELAY); await settle();
assert.deepEqual(sent.map((s) => s.body), ['#/s/a', '#/s/b']);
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
