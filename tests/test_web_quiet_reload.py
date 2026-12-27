"""The phone app's page behind the hub (an update of the page's files or of the hub's version) is not reloaded while the
person sees it: the app's window keeps the last picture of a page that reloads and lets the finger scroll it into a dark
void. It reloads when nobody looks (hidden for a while, the hub answering), or on a press on the banner, under a still
plate; a start on an earlier copy draws the hub first. A browser's tab reloads at once as before."""
import os
import tempfile
import unittest
from unittest import mock

import tests  # noqa: F401
from modules.web import server as web_server
from tests.test_web_e2e import PageInChrome

NAV = "performance.getEntriesByType('navigation')[0].type"
BANNER = "document.querySelector('main > .banner.on')?.textContent || ''"
TOP = "Math.round(document.querySelector('main .feed').scrollTop)"
HIDE = ("(Object.defineProperty(document, 'hidden', { configurable: true, get: () => %s }),"
        " document.dispatchEvent(new Event('visibilitychange', { bubbles: true })), 1)")
APP = ("{ const u = navigator.userAgent + ' AgentsHub/1.0 (iOS) AgentsHubSwitch/1 AgentsHubCache/1';"
       " Object.defineProperty(Navigator.prototype, 'userAgent', { get: () => u }); }")
DRAWN = {"until": "document.documentElement.dataset.snap === '1' && document.body.innerText.includes('answer 11')", "ms": 20000}


class QuietReload(PageInChrome):
    def setUp(self):
        super().setUp()
        self.behind = {}   # "page" — the page's files are another version, "hub" — the hub's version is
        walk, version = web_server.pagecache.walk, web_server.Web.version
        self.enterContext(mock.patch.object(web_server.pagecache, "walk", lambda d, fresh=None: (
            (self.behind["page"], {}) if fresh == 5 and "page" in self.behind else walk(d, fresh))))
        self.enterContext(mock.patch.object(web_server.Web, "version", lambda w: self.behind.get("hub") or version(w)))
        self.ev("session.requested", "a", session_id="s-a", cwd="/w", channel="cli", owner=True)
        self.ev("session.started", "a", session_id="s-a")
        for i in range(12):
            self.said(f"answer {i}\n\n" + "a line of the answer\n\n" * 9)

    def said(self, text):
        self.ev("turn.started", "a", marker=None, prompt_head="x")
        self.ev("session.said", "a", text=text)
        self.ev("turn.result", "a", text=text)

    def page(self, *steps):   # a phone's width in every call: the browser keeps it for one
        return super().page({"size": [390, 800]}, *steps)[1:]

    def open(self, *more, agent=APP):
        return self.page({"go": f"http://127.0.0.1:{self.port}/#/s/a", "init": agent}, DRAWN, {"sleep": 700}, *more)

    def update(self, which="page"):
        self.behind[which] = "0" * 12
        self.said("written after the update")

    def test_a_chat_on_the_screen_is_not_reloaded_and_goes_on_working(self):
        for which in ("page", "hub"):
            with self.subTest(which):
                self.behind.clear()
                self.open({"eval": "(window.__same = 1, document.querySelector('main .feed').scrollTop -= 900, 1)"}, {"sleep": 400})
                top = self.page({"eval": TOP})[0]["eval"]
                self.update(which)
                got = self.page({"until": f"!!({BANNER})", "ms": 6000}, {"sleep": 1500}, {"eval": f"[window.__same, {NAV}]"}, {"eval": TOP}, {"eval": BANNER})
                self.assertEqual(got[2]["eval"], [1, "navigate"], "reloaded under the reader")
                self.assertEqual(got[4]["eval"], "The hub was updated. Tap to refresh the page")
                self.assertLess(abs(got[3]["eval"] - top), 60, "the reader is where they were")
                # the old files against the new hub: its news come, a card comes and is answered, a message goes
                self.ev("permission.requested", "a", request_id=f"r-{which}", tool="AskUserQuestion", interactive=True, input={
                    "questions": [{"question": "Paint the map?", "options": [{"label": "Yes"}, {"label": "No"}]}]})
                got = self.page({"until": "!!document.querySelector('.ask-card')", "ms": 8000},
                                {"eval": "import('/static/js/api.js').then((a) => a.sendMessage({session: 'a', text: 'hello there'})).then((r) => { window.__sent = r; }), 1"},
                                {"until": "!!window.__sent", "ms": 8000}, {"eval": "[window.__sent.ok, window.__same]"})
                self.assertTrue(got[0]["until"])
                self.assertEqual(got[3]["eval"], [True, 1])

    def test_a_page_nobody_looks_at_reloads_and_the_reader_is_back_at_the_same_row(self):
        self.open({"eval": "(document.querySelector('main .feed').scrollTop -= 900, 1)"}, {"sleep": 600})
        row = ("(() => { const f = document.querySelector('main .feed'), t = f.getBoundingClientRect().top;"
               " return [...f.querySelectorAll('[data-key]')].find((n) => n.getBoundingClientRect().bottom > t + 60)?.innerText.slice(0, 12); })()")
        was = self.page({"eval": row})[0]["eval"]
        self.update()
        got = self.page({"until": f"!!({BANNER})", "ms": 8000}, {"eval": HIDE % "true"}, {"sleep": 2500}, {"eval": NAV},
                        {"until": f"{NAV} === 'reload'", "ms": 9000}, DRAWN, {"sleep": 1200}, {"eval": row}, {"eval": BANNER})
        self.assertEqual(got[3]["eval"], "navigate", "a short look away starts nothing")
        self.assertTrue(got[4]["until"], "hidden, the hub answering: reloaded")
        self.assertEqual(got[-2]["eval"], was)
        self.assertEqual(got[-1]["eval"], "")

    def test_nothing_starts_when_the_page_is_back_was_frozen_or_the_hub_does_not_answer(self):
        self.open()
        self.update()
        late = "(window.__now = Date.now, 1)", "(Date.now = () => window.__now() + 60000, 1)"
        got = self.page({"until": f"!!({BANNER})", "ms": 8000}, {"eval": HIDE % "true"}, {"sleep": 2500}, {"eval": HIDE % "false"},
                        {"sleep": 5000}, {"eval": NAV},
                        # frozen on the way to the background: the timer comes long after its time
                        {"eval": late[0]}, {"eval": HIDE % "true"}, {"sleep": 1000}, {"eval": late[1]}, {"sleep": 5500}, {"eval": NAV},
                        {"eval": "(Date.now = window.__now, 1)"}, {"eval": HIDE % "false"},
                        {"eval": "(window.fetch = () => Promise.reject(new TypeError('no way')), 1)"}, {"eval": HIDE % "true"}, {"sleep": 6500}, {"eval": NAV})
        self.assertEqual([got[5]["eval"], got[11]["eval"], got[17]["eval"]], ["navigate"] * 3)

    def test_a_hub_slow_to_answer_is_asked_again_while_the_page_is_hidden(self):
        self.open()
        self.update()
        slow = ("(() => { const f = window.fetch; window.__asked = 0; window.fetch = (u, o) => (!String(u).includes('/api/signin') || ++window.__asked > 1 ? f(u, o)"
                " : new Promise((_, no) => o.signal.addEventListener('abort', () => setTimeout(no, 100, o.signal.reason)))); return 1; })()")
        got = self.page({"until": f"!!({BANNER})", "ms": 8000}, {"eval": slow}, {"eval": HIDE % "true"}, {"until": f"{NAV} === 'reload'", "ms": 25000})
        self.assertTrue(got[3]["until"], "given up after one slow answer")

    def test_a_plugin_switched_off_leaves_the_page_at_once_unless_something_is_not_sent(self):
        listed = web_server.Web.extensions
        on = {"yes": True}
        extra = {"name": "ears", "main": "main.js", "css": [], "dir": self.enterContext(tempfile.TemporaryDirectory())}
        with open(os.path.join(extra["dir"], "main.js"), "w") as f:
            f.write("export default () => {};")
        self.enterContext(mock.patch.object(web_server.Web, "extensions", lambda w: [*listed(w), *([extra] if on["yes"] else [])]))
        typed = "(() => { const m = document.querySelector('#msg'); m.focus(); return document.execCommand('%s', false, 'half a thought'); })()"
        self.open({"eval": typed % "insertText"})
        on["yes"] = False
        self.update("hub")
        got = self.page({"until": f"!!({BANNER})", "ms": 8000}, {"sleep": 1500}, {"eval": NAV},
                        {"eval": "(() => { const m = document.querySelector('#msg'); m.focus(); m.select(); return document.execCommand('delete'); })()"})
        self.assertEqual(got[2]["eval"], "navigate", "the text is not lost")
        self.said("one more")
        self.assertTrue(self.page({"until": f"{NAV} === 'reload'", "ms": 9000})[0]["until"], "the plugin's code goes on")

    def test_a_start_on_the_kept_first_screen_stays_too(self):
        # the update came while the app was closed: its start draws the hub as last seen, from an earlier document
        self.open({"sleep": 2500}, {"go": "about:blank"})
        self.behind["page"] = "0" * 12
        seen = ("new MutationObserver(() => { if (document.documentElement.classList.contains('from-cache')) window.__kept = true; })"
                ".observe(document, { attributes: true, subtree: true, attributeFilter: ['class'] });")
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/a", "init": APP + seen}, {"until": "window.__kept", "ms": 8000}, DRAWN, {"sleep": 2000}, {"eval": NAV}, {"eval": BANNER})
        self.assertTrue(got[1]["until"])
        self.assertEqual([got[4]["eval"], got[5]["eval"]], ["navigate", "The hub was updated. Tap to refresh the page"])

    def test_a_start_on_an_earlier_document_with_nothing_kept_draws_the_hub_first(self):
        self.behind["page"] = "0" * 12
        got = self.open({"sleep": 1500}, {"eval": f"[{NAV}, document.documentElement.dataset.hubState]"}, {"eval": BANNER})
        self.assertEqual(got[-2]["eval"], ["navigate", "ok"], "reloaded instead of the chat")
        self.assertEqual(got[-1]["eval"], "The hub was updated. Tap to refresh the page")

    def test_a_start_made_of_two_versions_reloads_once_under_the_plate(self):
        # the app's cache lost some files of the earlier document: they came from the hub of today
        walk = web_server.pagecache.walk
        plate = "addEventListener('pagehide', () => { const p = document.querySelector('.reload-cover'); if (p) sessionStorage.setItem('plate', p.textContent); });"
        with mock.patch.object(web_server.pagecache, "walk", lambda d, fresh=None: ("0" * 12, {}) if fresh else walk(d, fresh)):
            got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/a", "init": APP + plate}, {"until": f"{NAV} === 'reload'", "ms": 15000}, DRAWN,
                            {"sleep": 2500}, {"eval": f"[{NAV}, sessionStorage.getItem('plate'), performance.timeOrigin < Date.now() - 2000]"}, {"eval": BANNER})
            self.assertTrue(got[1]["until"], "left as it is, half old and half new")
            self.assertEqual(got[4]["eval"], ["reload", "Loading…", True], "once")
            # a message left just as the plate went up: the page stays for its answer, the plate is gone
            send = ("sessionStorage.clear(); addEventListener('hub-updated', () => { window.__sending = 1; window.requestAnimationFrame = () => 0;"
                    " import('/static/js/api.js').then((a) => a.awaitingReceipt(1)); });")
            got = self.page({"go": "about:blank"}, {"go": f"http://127.0.0.1:{self.port}/#/s/a", "init": APP + send}, {"until": "window.__sending", "ms": 15000}, {"sleep": 1500},
                            {"eval": f"[{NAV}, document.querySelectorAll('.reload-cover').length, {BANNER}]"})
            self.assertEqual([got[2]["until"], got[4]["eval"]], [True, ["navigate", 0, "The hub was updated. Tap to refresh the page"]])

    def test_other_words_are_read_first_and_the_line_comes_back(self):
        self.open()
        self.update()
        said = "import('/static/js/api.js').then((a) => { %s; }), 1"
        got = self.page({"until": f"!!({BANNER})", "ms": 8000}, {"eval": said % "window.__ok = a.say('from a plugin')"}, {"sleep": 300}, {"eval": f"[window.__ok, {BANNER}]"},
                        {"eval": said % "a.banner('the core refused')"}, {"sleep": 200})
        self.assertEqual(got[3]["eval"], [True, "from a plugin"])
        self.said("more news")
        got = self.page({"until": "document.body.innerText.includes('more news')", "ms": 8000}, {"sleep": 800}, {"eval": BANNER},
                        {"eval": "(document.querySelector('main > .banner').click(), 1)"})
        self.assertEqual(got[2]["eval"], "the core refused")
        self.said("and more")
        self.assertTrue(self.page({"until": f"({BANNER}).startsWith('The hub was updated. Tap')", "ms": 8000})[0]["until"])

    def test_the_hub_back_at_the_pages_version_takes_the_line_away(self):
        self.open()
        self.update("hub")
        self.assertTrue(self.page({"until": f"!!({BANNER})", "ms": 8000})[0]["until"])
        self.behind.clear()
        self.said("rolled back")
        got = self.page({"until": f"!({BANNER})", "ms": 8000}, {"eval": HIDE % "true"}, {"sleep": 6500}, {"eval": NAV})
        self.assertEqual([got[0]["until"], got[3]["eval"]], [True, "navigate"])

    def test_an_open_file_chooser_over_the_app_holds_it(self):
        self.open()
        self.update()
        got = self.page({"until": f"!!({BANNER})", "ms": 8000}, {"eval": "(document.getElementById('file-input').dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })), 1)"},
                        {"eval": HIDE % "true"}, {"sleep": 6500}, {"eval": NAV}, {"eval": "(document.getElementById('file-input').dispatchEvent(new Event('cancel', { bubbles: true })), 1)"},
                        {"until": f"{NAV} === 'reload'", "ms": 9000})
        self.assertEqual(got[4]["eval"], "navigate")
        self.assertTrue(got[6]["until"], "closed")

    def test_what_is_not_sent_yet_holds_it(self):
        self.open({"eval": "(() => { const m = document.querySelector('#msg'); m.focus(); return document.execCommand('insertText', false, 'half a thought'); })()"})
        self.update()
        got = self.page({"until": "document.body.innerText.includes('written after the update')", "ms": 8000}, {"sleep": 600}, {"eval": BANNER},
                        {"eval": HIDE % "true"}, {"sleep": 6500}, {"eval": NAV}, {"eval": "document.querySelector('#msg').value"},
                        # sent (the field is empty) while the page is still hidden: looked at again
                        {"eval": "(() => { const m = document.querySelector('#msg'); m.focus(); m.select(); return document.execCommand('delete'); })()"},
                        {"until": f"{NAV} === 'reload'", "ms": 14000})
        self.assertEqual([got[2]["eval"], got[5]["eval"], got[6]["eval"]],
                         ["The hub was updated. Send or clear the field, then refresh the page", "navigate", "half a thought"])
        self.assertTrue(got[8]["until"])

    def test_a_press_on_the_banner_reloads_under_a_plate_with_nothing_to_scroll(self):
        self.open({"eval": "(window.__plate = null, addEventListener('pagehide', () => {"
                           " const e = document.elementFromPoint(195, 400), f = document.querySelector('main .feed');"
                           " localStorage.setItem('plate', JSON.stringify([e.className, e.textContent, getComputedStyle(f).visibility])); }), 1)"})
        self.update()
        got = self.page({"until": f"!!({BANNER})", "ms": 8000}, {"eval": "(document.querySelector('main > .banner').click(), 1)"},
                        {"until": f"{NAV} === 'reload'", "ms": 8000}, DRAWN, {"sleep": 800},
                        {"eval": "JSON.parse(localStorage.getItem('plate'))"}, {"eval": "document.querySelectorAll('.reload-cover').length"}, {"eval": BANNER})
        self.assertTrue(got[2]["until"])
        self.assertEqual(got[5]["eval"], ["reload-cover", "Loading…", "hidden"])
        self.assertEqual([got[6]["eval"], got[7]["eval"]], [0, ""])

    def test_a_browsers_tab_reloads_at_once_as_before(self):
        self.open(agent="1;")
        self.update("hub")
        self.assertTrue(self.page({"until": f"{NAV} === 'reload'", "ms": 8000})[0]["until"])


def load_tests(loader, standard, pattern):
    """Only its own tests: the page's class comes with the import, and its tests already run in test_web_e2e."""
    return unittest.TestSuite(QuietReload(n) for n in QuietReload.__dict__ if n.startswith("test"))


if __name__ == "__main__":
    unittest.main()
