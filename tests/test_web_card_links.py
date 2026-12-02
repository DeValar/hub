"""A card's number in a session's text (qN) is the card's title with a link, from the core's registry of cards
(snapshot "questions", core/questions.py): an open card, and one answered or closed in the days the hub keeps; an older
or unknown number and a number in code stay text. The link's tooltip is the number and what became of the card. A press
opens the card's session at the card: an open one in the dock, briefly lit; an answered one at its place in the feed,
lit, sought in the past when it is older than the loaded feed, with the answer under it in view."""
import tests  # noqa: F401
import json
import time
import unittest

from core import i18n
from tests.test_web_e2e import PageInChrome

DAY = 24 * 3600
KEPT = 3   # question_links_days of the hub under test


class CardLinks(PageInChrome):
    HEAD = "Road to take"
    STEPS = 40

    def page(self, *steps):
        """Every "until" of the steps came true (cdp.mjs does not fail on a timeout)."""
        got = super().page(*steps)
        for step, out in zip(steps, got):
            if "until" in step:
                self.assertIs(out.get("until"), True, f"not reached: {step['until']}\n{got}")
        return got

    def setUp(self):
        super().setUp()
        old = time.time() - (KEPT + 2) * DAY
        self.j.append("owner.settings", None, {"timezone": "UTC", "question_links_days": KEPT}, ts=old)
        for name in ("a", "b"):
            self.j.append("session.requested", name, {"session_id": "s-" + name, "cwd": "/w", "channel": "cli", "owner": True}, ts=old)
            self.j.append("session.started", name, {"session_id": "s-" + name}, ts=old)
        # a card of "a" closed longer ago than the hub keeps: its number is text
        m = self.j.append("message.received", None, {"to": "a", "text": "and the bridge?", "channel": "web", "owner": True}, ts=old)
        self.j.append("turn.started", "a", {"marker": f"m{m['seq']}"}, ts=old)
        gone = self.j.append("permission.requested", "a", {"request_id": "r0", "tool": "AskUserQuestion", "interactive": True,
                                                           "input": {"questions": [{"question": "Which bridge?", "header": "Bridge",
                                                                                    "options": [{"label": "Old"}]}]}}, ts=old)
        self.gone = f"q{gone['seq']}"
        self.j.append("question.dismissed", "a", {"request_id": "r0", "channel": "web", "owner": True}, ts=old + 60)
        self.j.append("turn.result", "a", {"is_error": False}, ts=old + 60)
        # "a": a card answered with an option, a long stretch of work, then an open card
        m = self.j.append("message.received", None, {"to": "a", "text": "which road?", "channel": "web", "owner": True})
        self.ev("turn.started", "a", marker=f"m{m['seq']}")
        done = self.j.append("permission.requested", "a", {"request_id": "r1", "tool": "AskUserQuestion", "interactive": True,
                                                           "input": {"questions": [{"question": "Which road?", "header": "Road",
                                                                                    "options": [{"label": "Northern"}, {"label": "Southern"}]}]}})
        self.done = f"q{done['seq']}"
        self.ev("permission.answered", "a", request_id="r1", behavior="allow", answers={"Which road?": "Northern"}, channel="web",
                owner=True)
        self.answer_key = f"{self.j.seq}answer"
        self.ev("session.said", "a", text=f"Going north, as in {self.done}.")
        for i in range(self.STEPS):
            self.ev("session.said", "a", text=f"Step {i}: " + "word " * 40)
            self.tool("a", f"t{i}", f"echo {i}")
        live = self.j.append("permission.requested", "a", {"request_id": "r2", "tool": "AskUserQuestion", "interactive": True,
                                                           "input": {"questions": [{"question": "Which road now?", "header": self.HEAD,
                                                                                    "options": [{"label": "Northern"}, {"label": "Southern"}]}]}})
        self.live = f"q{live['seq']}"
        # "b" names them all
        m = self.j.append("message.received", None, {"to": "b", "text": "and now?", "channel": "web", "owner": True})
        self.ev("turn.started", "b", marker=f"m{m['seq']}")
        self.ev("session.said", "b", text=f"Waiting: {self.live}, answered: {self.done}, gone: {self.gone}, unknown: q99999, "
                                          f"in code `{self.live}`.")
        self.ev("turn.result", "b", is_error=False)

    # whether the element is wholly inside the feed's window
    SEEN = ("(sel) => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect(); "
            "return r.top >= 0 && r.bottom <= innerHeight && r.height > 0; }")
    LABELS = r"""(() => [...document.querySelectorAll('main .feed .row')].filter((r) => r.textContent.includes('Waiting:'))
      .flatMap((r) => [...r.querySelectorAll('a.card-ref')]).map((a) => [a.dataset.card, a.textContent, a.title, a.getAttribute('href')]))()"""
    CODE = r"""(() => [...document.querySelectorAll('main .feed .row code')].filter((c) => /^q\d+$/.test(c.textContent))
      .map((c) => [c.textContent, !!c.closest('a')]))()"""
    PLAIN = r"""(() => [...document.querySelectorAll('main .feed .row')].filter((r) => r.textContent.includes('Waiting:'))
      .map((r) => r.textContent))()"""
    WHERE = r"""(() => { const f = document.querySelector('main .feed:not(.boards-body)');
      return {card: document.activeElement?.closest?.('.ask-card')?.dataset.ask || null, hash: location.hash,
        main: document.getElementById('main').dataset.for, apart: !!f && f.scrollTop + f.clientHeight < f.scrollHeight - 100}; })()"""

    def seen(self, sel):
        return f"({self.SEEN})({json.dumps(sel)})"

    @staticmethod
    def press(card, where="Waiting:"):
        return (f"(() => {{ const a = [...document.querySelectorAll('main .feed .row a.card-ref[data-card=\"{card}\"]')]"
                f".find((x) => x.closest('.row').textContent.includes({json.dumps(where)})); if (!a) return null; a.click(); return 1; }})()")

    @staticmethod
    def tr(key, **kw):
        return i18n.tr("en", key, **kw)   # the test Chrome speaks English

    def test_a_number_is_the_cards_title_with_a_link_while_the_hub_keeps_the_card(self):
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/b"}, {"wait": "Waiting:"},
                        {"until": "document.querySelectorAll('main .feed a.card-ref').length >= 2", "ms": 5000},
                        {"eval": self.LABELS}, {"eval": self.CODE}, {"eval": self.PLAIN},
                        {"shot": f"{self.profile}/links.png", "width": 1300, "height": 900})
        links = {c: (text, title, href) for c, text, title, href in got[3]["eval"]}
        self.assertEqual(set(links), {self.live, self.done}, got)   # gone and unknown: text
        # the number stays visible beside the title, as in Telegram: a phone has no tooltip
        self.assertEqual(links[self.live], (f"{self.HEAD} ({self.live})", f"{self.live} · {self.tr('web.cardref.open')}", f"#/s/a/{self.live}"), got)
        self.assertEqual(links[self.done], (f"Road ({self.done})", f"{self.done} · {self.tr('web.cardref.answered_as', answer='Northern')}",
                                            f"#/s/a/{self.done}"), got)
        self.assertEqual(got[4]["eval"], [[self.live, False]], got)   # code stays code
        text = got[5]["eval"][0]
        self.assertIn(f"gone: {self.gone}", text)
        self.assertIn("unknown: q99999", text)

    def test_a_press_on_an_open_cards_link_opens_its_session_at_the_card_lit(self):
        sel = ".ask-card[data-session=\"a\"][data-ask=\"r2\"]"
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/b"}, {"wait": "Waiting:"}, {"eval": self.press(self.live)},
                        {"until": "location.hash === '#/s/a'", "ms": 5000},   # the card is landed on: the address is the session's
                        {"until": f"!!document.querySelector('{sel}.flash') && ({self.SEEN})({json.dumps(sel)})", "ms": 8000},
                        {"shot": f"{self.profile}/open.png", "width": 1300, "height": 900},
                        {"until": "document.activeElement?.closest?.('.ask-card')?.dataset.ask === 'r2'", "ms": 3000},
                        {"until": f"!document.querySelector('{sel}.flash')", "ms": 5000})   # the light goes out
        self.assertEqual(got[2]["eval"], 1, got)

    def test_a_press_on_an_answered_cards_link_shows_the_question_and_the_answer_under_it(self):
        self.answered()

    def answered(self):
        key, answer = f"[data-key=\"{self.done[1:]}ask\"]", f"[data-key=\"{self.answer_key}\"]"
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/b"}, {"wait": "Waiting:"}, {"eval": self.press(self.done)},
                        {"until": "location.hash === '#/s/a'", "ms": 5000},
                        {"until": f"{self.seen(key)} && {self.seen(answer)}", "ms": 8000},
                        {"eval": f"document.querySelector('{key}').classList.contains('flash')"},
                        {"eval": self.WHERE}, {"shot": f"{self.profile}/answered.png", "width": 1300, "height": 900})
        self.assertIs(got[5]["eval"], True, got)
        self.assertTrue(got[6]["eval"]["apart"], got)   # the feed let go of its end
        self.assertEqual(got[6]["eval"]["main"], "a", got)

    def test_the_address_loses_the_card_once_it_is_landed_on(self):
        """After the landing the address is the session's own (so a reload does not land again and a plugin that reads
        #/s/<session> sees what it expects), and the cleaning adds no step to the history."""
        key = f"[data-key=\"{self.done[1:]}ask\"]"
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/a"}, {"wait": f"Step {self.STEPS - 1}"},
                        {"eval": "history.length"},
                        {"eval": f"location.hash = '#/s/a/{self.done}'; 1"},
                        {"until": f"{self.seen(key)} && location.hash === '#/s/a'", "ms": 8000},
                        {"eval": "history.length"})
        self.assertEqual(got[5]["eval"], got[2]["eval"] + 1, got)   # the hash change is one step, the cleaning adds none

    def test_a_press_on_a_link_to_the_card_the_page_just_landed_on_lands_again(self):
        key = f"[data-key=\"{self.done[1:]}ask\"]"
        self.page({"go": f"http://127.0.0.1:{self.port}/#/s/a/{self.done}"}, {"wait": f"Step {self.STEPS - 1}"},
                  {"until": f"{self.seen(key)} && location.hash === '#/s/a'", "ms": 8000},
                  # away from the card, then its link in this session's own text: the address is the session's again,
                  # so the press is a hashchange like any other
                  {"eval": "document.querySelector('main .feed').scrollTop = 1e9; 1"},
                  {"until": f"!({self.SEEN})({json.dumps(key)})", "ms": 3000},
                  {"eval": self.press(self.done, "Going north")},
                  {"until": f"{self.seen(key)} && location.hash === '#/s/a'", "ms": 5000})

    def test_a_text_without_a_number_is_not_walked(self):
        """linkCards leaves a text with no qN alone without walking it, whatever the registry holds."""
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/b"}, {"wait": "Waiting:"},
                        {"eval": "window.__walks = 0; const c = document.createTreeWalker.bind(document);"
                                 "document.createTreeWalker = (...a) => { window.__walks++; return c(...a); }; 1"},
                        {"eval": "import('/static/js/markdown.js').then((m) => { const d = document.createElement('div');"
                                 "d.textContent = 'nothing to link here'; m.linkCards(d); window.__plain = window.__walks;"
                                 f"d.textContent = 'see {self.live}'; m.linkCards(d); window.__with = window.__walks; }}); 1"},
                        {"until": "window.__with !== undefined", "ms": 5000},
                        {"eval": "[window.__plain, window.__with]"})
        self.assertEqual(got[-1]["eval"], [0, 1], got)

    def test_a_quote_that_spans_a_cards_title_leads_to_the_row_it_was_selected_in(self):
        """On the page the number is the card's title with the number, so a selection across it copies that, not "qN"
        alone; the quote jump matches it with the row's raw text all the same."""
        for i in range(12):
            self.turn("b", f"filler {i}", said=f"filler answer {i}")
        self.turn("b", "and so?", said="Understood.", quote=f"Waiting: {self.HEAD} ({self.live}), answered: Road ({self.done}), gone:")
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/b", "feed": "compact"}, {"wait": "Understood."},
                        {"until": "document.querySelectorAll('main .feed a.card-ref').length >= 2", "ms": 5000},
                        {"eval": "(() => { const q = [...document.querySelectorAll('.feed .in-reply')]; q[q.length - 1].click(); return q.length; })()"},
                        {"until": "!!document.querySelector('.feed .row.flash')", "ms": 5000}, {"eval": self.JUMPED})
        self.assertIn("Waiting:", got[5]["eval"][0], got)
        self.assertTrue(got[5]["eval"][1], got)   # the row is in view

    def test_an_address_with_an_open_card_hidden_among_folded_questions_unfolds_them(self):
        self.j.append("permission.requested", "a", {"request_id": "r3", "tool": "AskUserQuestion", "interactive": True,
                                                    "input": {"questions": [{"question": "Which sea?", "header": "Sea",
                                                                             "options": [{"label": "Black"}]}]}})
        sel = ".ask-card[data-session=\"a\"][data-ask=\"r2\"]"
        self.page({"go": f"http://127.0.0.1:{self.port}/#/s/a"}, {"wait": f"Step {self.STEPS - 1}"},
                  {"until": "document.querySelectorAll('.ask-card[data-session=\"a\"]').length === 2", "ms": 8000},
                  {"eval": "document.querySelector('.fold-toggle-btn').click(); 1"},
                  {"until": "document.querySelectorAll('.ask-card').length === 0", "ms": 3000},
                  {"eval": f"import('/static/js/dialogs.js').then((m) => m.goCard('a', '{self.live}')); 1"},
                  {"until": f"document.activeElement?.closest?.('.ask-card')?.dataset.ask === 'r2' && ({self.SEEN})({json.dumps(sel)})",
                   "ms": 5000})

    def test_an_address_with_a_card_nobody_knows_is_just_the_session(self):
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/a/q99999"}, {"wait": f"Step {self.STEPS - 1}"},
                        {"until": "document.getElementById('main').dataset.for === 'a' && location.hash === '#/s/a'", "ms": 5000},
                        {"eval": self.WHERE}, {"errors": 300})
        self.assertEqual((got[3]["eval"]["main"], got[3]["eval"]["card"]), ("a", None), got)
        self.assertEqual(got[-1]["errors"], [], got)


class CardLinksFar(CardLinks):
    """The answered card is older than the live tail of the feed: the page seeks it in the past."""
    STEPS = 120

    def test_an_answered_card_older_than_the_loaded_feed_is_sought_in_the_past(self):
        got = self.page({"go": f"http://127.0.0.1:{self.port}/#/s/a"}, {"wait": f"Step {self.STEPS - 1}"},
                        {"eval": f"!!document.querySelector('[data-key=\"{self.done[1:]}ask\"]')"})
        self.assertIs(got[2]["eval"], False, got)   # not in the loaded feed
        self.answered()


class CardLinksSetting(PageInChrome):
    def test_the_setting_has_its_own_heading_on_the_look_tab(self):
        """The days the hub keeps a card's link are not an option of the feed: they sit under their own heading, after the
        feed's group and outside its "Advanced"."""
        title, label = (i18n.tr("en", k) for k in ("web.settings.card_links_title", "web.settings.question_links_days"))
        found = r"""(() => { const h = [...document.querySelectorAll('.settings-sec > h3')].find((x) => x.textContent === %s);
          const sec = h?.closest('.settings-sec');
          return !sec ? null : {row: sec.textContent.includes(%s), advanced: !!h.closest('details'), input: !!sec.querySelector('input'),
            after: !!document.querySelector('.settings-sec details.set-more') && !!(sec.compareDocumentPosition(document.querySelector('.settings-sec details.set-more')) & Node.DOCUMENT_POSITION_PRECEDING)}; })()""" % (json.dumps(title), json.dumps(label))
        got = self.page({"local": {"hub.settingsTab": "theme"}}, {"go": f"http://127.0.0.1:{self.port}/#/settings"},
                        {"until": f"!!({found})", "ms": 8000}, {"eval": found})
        self.assertEqual(got[-1]["eval"], {"row": True, "advanced": False, "input": True, "after": True}, got)


def load_tests(loader, standard, pattern):
    return unittest.TestSuite([cls(name) for cls in (CardLinks, CardLinksFar, CardLinksSetting) for name in cls.__dict__ if name.startswith("test_")])
