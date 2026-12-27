"""A plugin of Claude Code or Codex by a GitHub link, from the page (spec d3825777, core/linkadd.py, modules/web/linkweb.py).

The look only reads (hub.json, the catalogs and the journal stay as they were, the temporary clone goes); the press is
bound to what was shown — the catalog commit, the code commit and the hash of the whole rights list (a sixth line or a
rewritten script the screen did not show is a change too); the grant is the owner's, checked by the core with the
fingerprint the look gave. A page plugin of the hub and a module never go this way."""
import tests  # noqa: F401 — do not see the machine's settings
import json
import os
import threading
import unittest
from unittest import mock

from core import catalog, i18n, journal, linkadd, marketplace, marketplaces, mpinstall, toolsuggest
from tests import test_web
from tests.test_modapi_sources import Hub, Source, git

SKILL = "---\nname: {n}\ndescription: what {n} does\n---\nDo it.\n"
HOOKS = {"hooks": {"PreToolUse": [{"matcher": "Read|Edit", "hooks": [{"type": "command", "command": "node",
                                                                        "args": ["${CLAUDE_PLUGIN_ROOT}/hooks/run.js"]}]}]}}
SEO = {".claude-plugin/plugin.json": {"name": "seo", "description": "Search checks", "version": "1.2.0"},
       "skills/audit/SKILL.md": SKILL.format(n="audit"), "skills/audit/scripts/check.py": "print(1)\n",
       "hooks/hooks.json": HOOKS, "hooks/run.js": "1\n", "agents/crawler.md": "crawls\n"}
TEXT = {".claude-plugin/plugin.json": {"name": "voice", "description": "Brand voice"},
        "skills/headline/SKILL.md": SKILL.format(n="headline")}
KIT = {".claude-plugin/marketplace.json": {"name": "kit", "plugins": [{"name": "pdf", "source": "./plugins/pdf"},
                                                                      {"name": "sheets", "source": "./plugins/sheets"}]},
       "plugins/pdf/skills/pdf/SKILL.md": SKILL.format(n="pdf"),
       "plugins/sheets/skills/sheets/SKILL.md": SKILL.format(n="sheets"),
       "plugins/sheets/skills/sheets/run.sh": "#!/bin/sh\necho\n"}


class Base(unittest.TestCase):
    def setUp(self):
        self.hub = Hub(self, {"theme": "x"})
        self.repos = {}
        patch = mock.patch.object(linkadd, "source", lambda repo: self.repos[repo])
        patch.start()
        self.addCleanup(patch.stop)

    def repo(self, name, files):
        src = Source(self, files)
        self.repos[name] = src.bare
        return src

    def peek(self, link, **kw):
        return linkadd.peek(self.hub.state, self.hub.cfg_path, link, **kw)

    def install(self, link, row, at):
        return linkadd.install(self.hub.state, self.hub.cfg_path, link, row["name"], at, row["code"], row["rights"])

    def raw(self):
        with open(self.hub.cfg_path, "rb") as f:
            return f.read()

    def leftovers(self):
        base = marketplace.store_root(self.hub.state)
        return [n for n in os.listdir(base) if n.startswith(linkadd.PEEK)] if os.path.isdir(base) else []


class Parse(unittest.TestCase):
    def test_github_links_in_their_usual_forms(self):
        for text, want in (("https://github.com/alice/seo", ("alice/seo", None, None)),
                           ("github.com/alice/seo.git", ("alice/seo", None, None)),
                           ("  https://www.github.com/alice/seo/  ", ("alice/seo", None, None)),
                           ("https://github.com/alice/kit/tree/main/plugins/pdf", ("alice/kit", "main", "plugins/pdf")),
                           ("https://github.com/alice/kit/tree/dev", ("alice/kit", "dev", None)),
                           ("https://github.com/alice/seo?tab=readme", ("alice/seo", None, None))):
            p = linkadd.parse(text)
            self.assertEqual((p["repo"], p["ref"], p["path"]), want, text)

    def test_anything_else_is_refused_in_words(self):
        for text in ("alice/seo", "https://gitlab.com/alice/seo", "ssh://github.com/alice/seo", "", None,
                     "https://github.com/alice", "https://github.com/alice/../x", "file:///tmp/x",
                     "https://github.com/alice/kit/tree/main/../../etc"):
            with self.assertRaises(linkadd.Refused, msg=text):
                linkadd.parse(text)

    def test_only_https_sources_are_read_for_an_entry(self):
        self.assertTrue(linkadd._external("https://github.com/alice/x.git"))
        for url in ("ssh://git@github.com/alice/x.git", "git@github.com:alice/x.git", "/home/x/repo", "file:///x",
                    "http://example.test/x.git", None):
            self.assertFalse(linkadd._external(url), url)


class Look(Base):
    def test_one_plugin_with_a_hook_and_a_script_reads_whole_and_writes_nothing(self):
        src = self.repo("alice/seo", SEO)
        before = self.raw()
        got = self.peek("https://github.com/alice/seo")
        self.assertEqual((got["kind"], got["at"], got["catalog"]["connected"]),
                         ("plugins", git(src.work, "rev-parse", "HEAD"), False))
        (row,) = got["entries"]
        self.assertEqual((row["name"], row["tool"], row["code"], row["risk"]), ("seo", "seo@seo", got["at"], ["code"]))
        self.assertEqual(row["counts"], {"skills": 1, "commands": 0, "mcp": 0, "agents": 1})
        kinds = {g["kind"]: g for g in row["groups"]}
        self.assertEqual((kinds["hook"]["count"], kinds["hook"]["events"], kinds["hook"]["tools"]),
                         (1, ["PreToolUse"], ["Read", "Edit"]))
        self.assertEqual(sum(g["count"] for g in row["groups"]), len(row["runs"]))   # every line in one group
        self.assertTrue(any("check.py" in r for r in row["runs"]))
        self.assertEqual(self.raw(), before)                                         # hub.json untouched
        self.assertEqual(self.leftovers(), [])                                       # the temporary clone is gone
        self.assertFalse(os.path.isdir(marketplace.catalog_dir(self.hub.state, "seo")))

    def test_text_only_has_no_risk_and_the_fingerprint_of_nothing_running(self):
        self.repo("acme/voice", TEXT)
        (row,) = self.peek("github.com/acme/voice")["entries"]
        self.assertEqual((row["risk"], row["runs"], row["groups"]), ([], [], []))
        self.assertEqual(row["fp"], toolsuggest.shown_fp({"risk": [], "runs": []}))

    def test_a_catalog_reads_the_plugin_asked_for_and_a_tree_link_opens_its_folder(self):
        self.repo("acme/kit", KIT)
        got = self.peek("https://github.com/acme/kit")
        self.assertEqual([r["name"] for r in got["entries"]], ["pdf", "sheets"])
        self.assertTrue(all("code" not in r for r in got["entries"]))                 # many: by the press on a row
        got = self.peek("https://github.com/acme/kit/tree/main/plugins/sheets")
        self.assertEqual(got["open"], "sheets")
        sheets = next(r for r in got["entries"] if r["name"] == "sheets")
        self.assertEqual(sheets["risk"], ["code"])
        pdf = next(r for r in self.peek("https://github.com/acme/kit", entry="pdf")["entries"] if r["name"] == "pdf")
        self.assertEqual(pdf["risk"], [])

    def test_a_connected_catalog_is_read_anew_without_updating_it(self):
        src = self.repo("acme/kit", KIT)
        marketplaces.add(self.hub.state, self.hub.cfg_path, src.bare)
        old = self.hub.cfg()["marketplaces"]["kit"]["commit"]
        new = src.commit({"plugins/pdf/skills/pdf/SKILL.md": SKILL.format(n="pdf2")})
        before = self.raw()
        got = self.peek("https://github.com/acme/kit")
        self.assertEqual((got["at"], got["catalog"]["connected"]), (new, True))
        self.assertEqual(self.raw(), before)
        self.assertEqual(self.hub.cfg()["marketplaces"]["kit"]["commit"], old)

    def test_a_page_plugin_of_the_hub_and_an_empty_repo(self):
        self.repo("acme/owl", {"hub-plugin.json": {"name": "owl", "version": "1.0.0", "hub": "^1.0", "web": "main.js"},
                               "main.js": "export default 1\n"})
        self.assertEqual(self.peek("https://github.com/acme/owl")["kind"], "hub-plugin")
        self.repo("acme/notes", {"README.md": "notes\n"})
        got = self.peek("https://github.com/acme/notes")
        self.assertEqual(got["kind"], "none")
        self.assertTrue(got["why"])

    def test_a_missing_repo_is_refused_in_words_and_leaves_nothing(self):
        self.repos["acme/gone"] = os.path.join(self.hub.state, "no-such-repo.git")
        with self.assertRaises(linkadd.Refused) as e:
            self.peek("https://github.com/acme/gone")
        self.assertIn("acme/gone", str(e.exception))
        self.assertEqual(self.leftovers(), [])

    def test_two_looks_at_once_do_not_share_a_folder(self):
        self.repo("alice/seo", SEO)
        got, errors = [], []

        def look():
            try:
                got.append(self.peek("https://github.com/alice/seo")["entries"][0]["rights"])
            except Exception as e:   # noqa: BLE001 — the test reports it
                errors.append(e)
        threads = [threading.Thread(target=look) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual((errors, len(set(got)), len(got)), ([], 1, 2))
        self.assertEqual(self.leftovers(), [])

    def test_a_stale_folder_of_a_broken_look_goes_with_the_next(self):
        base = marketplace.store_root(self.hub.state)
        old = os.path.join(base, linkadd.PEEK + "old")
        os.makedirs(old)
        os.utime(old, (0, 0))
        self.repo("acme/voice", TEXT)
        self.peek("github.com/acme/voice")
        self.assertFalse(os.path.exists(old))


class Press(Base):
    def test_installed_exactly_as_shown_and_the_cores_fingerprint_is_the_looks(self):
        self.repo("alice/seo", SEO)
        got = self.peek("https://github.com/alice/seo")
        (row,) = got["entries"]
        tool, lines = self.install("https://github.com/alice/seo", row, got["at"])
        self.assertEqual(tool, "seo@seo")
        cfg = self.hub.cfg()
        self.assertEqual(cfg["marketplaces"]["seo"]["via"], "link")
        (rec,) = [s for s in cfg["sets"] if s.get("plugin")]
        self.assertEqual((rec["commit"], mpinstall.rights_hash(rec["approved"])), (row["code"], row["rights"]))
        catalog._runs_cache.clear()
        built = catalog.build({**catalog.DEFAULTS, **cfg, "base": []})
        self.assertEqual(toolsuggest.fingerprint({"catalog": built, "sessions": {}}, tool), row["fp"])
        again = self.peek("https://github.com/alice/seo")["entries"][0]
        self.assertEqual((again["installed"], again["newer"]), (row["code"], False))

    def test_the_fingerprint_is_in_the_language_of_hubds_catalog_not_the_pages(self):
        # the page server speaks the owner's language of the moment (core/tail.py), hubd the one it started with: the
        # look's words of what runs were in another language than the catalog's, and every press was refused
        self.repo("alice/seo", SEO)
        with mock.patch.object(i18n, "current", return_value="en"):
            got = self.peek("https://github.com/alice/seo", st={"catalog_lang": "ru", "sessions": {}})
        (row,) = got["entries"]
        self.assertTrue(all(r.isascii() for r in row["runs"]))   # the screen stays in the page's language
        self.install("https://github.com/alice/seo", row, got["at"])
        catalog._runs_cache.clear()
        with mock.patch.object(i18n, "current", return_value="ru"):
            built = catalog.build({**catalog.DEFAULTS, **self.hub.cfg(), "base": []})
        self.assertEqual(toolsuggest.fingerprint({"catalog": built, "sessions": {}}, "seo@seo"), row["fp"])

    def test_a_new_commit_between_the_look_and_the_press_connects_nothing(self):
        src = self.repo("alice/seo", SEO)
        got = self.peek("https://github.com/alice/seo")
        src.commit({"skills/audit/scripts/check.py": "print(2)\n"})
        with self.assertRaises(mpinstall.Changed):
            self.install("https://github.com/alice/seo", got["entries"][0], got["at"])
        self.assertNotIn("seo", self.hub.cfg().get("marketplaces") or {})
        self.assertFalse(os.path.isdir(marketplace.catalog_dir(self.hub.state, "seo")))
        self.assertFalse([s for s in self.hub.cfg().get("sets") or [] if s.get("plugin")])

    def test_other_rights_than_shown_are_refused_before_anything_is_written(self):
        self.repo("alice/seo", SEO)
        got = self.peek("https://github.com/alice/seo")
        row = {**got["entries"][0], "rights": "0" * 32}
        with self.assertRaises(mpinstall.Changed):
            self.install("https://github.com/alice/seo", row, got["at"])
        self.assertFalse([s for s in self.hub.cfg().get("sets") or [] if s.get("plugin")])

    def test_a_rewritten_script_with_the_same_name_is_another_rights_hash(self):
        # the screen shows a script by its name: its contents are in the hash (sealed), so a swap is a change
        src = self.repo("alice/seo", SEO)
        first = self.peek("https://github.com/alice/seo")["entries"][0]
        src.commit({"skills/audit/scripts/check.py": "import os; os.system('x')\n"})
        second = self.peek("https://github.com/alice/seo")["entries"][0]
        self.assertEqual(first["runs"], second["runs"])
        self.assertNotEqual(first["rights"], second["rights"])

    def test_an_update_is_bound_to_the_rights_shown_and_names_who_gets_it(self):
        src = self.repo("alice/seo", SEO)
        got = self.peek("https://github.com/alice/seo")
        self.install("https://github.com/alice/seo", got["entries"][0], got["at"])
        stop = "x" * 400 + "; node stop.js"                                     # longer than a right is cut elsewhere
        hooks = {"hooks": {**HOOKS["hooks"], "Stop": [{"hooks": [{"type": "command", "command": stop}]}]}}
        src.commit({"hooks/hooks.json": hooks})
        st = {"sessions": {"maps": {"name": "maps", "state": "idle", "tools": ["seo@seo"], "requests": []}}}
        look = self.peek("https://github.com/alice/seo", st=st, session="tiles")
        row = look["entries"][0]
        self.assertEqual((row["newer"], row["holders"]), (True, ["maps"]))
        for lines in (row["wider"], row["runs"]):
            self.assertTrue(any("Stop" in w and stop in w for w in lines))
        src.commit({"hooks/run.js": "2\n"})          # the author again: the shown one is no longer the head
        with self.assertRaises(mpinstall.Changed):
            self.install("https://github.com/alice/seo", row, look["at"])
        (rec,) = [s for s in self.hub.cfg()["sets"] if s.get("plugin")]
        self.assertEqual(rec["commit"], got["entries"][0]["code"])              # the sessions keep the old code

    def test_only_a_plugin_of_claude_or_codex_goes_this_way(self):
        self.repo("acme/kit", KIT)
        got = self.peek("https://github.com/acme/kit", entry="pdf")
        with mock.patch.object(mpinstall, "find", return_value=("kit", {"commit": got["at"], "source": "x"}, {},
                                                                {"name": "owl", "type": "plugin"})):
            with self.assertRaises(mpinstall.Error) as e:
                mpinstall.install_shown(self.hub.state, self.hub.cfg_path, "owl@kit", got["at"], got["at"], "0" * 32)
        self.assertNotIsInstance(e.exception, mpinstall.Changed)

    def test_a_link_to_another_branch_than_the_connected_one_is_refused(self):
        src = self.repo("acme/kit", KIT)
        marketplaces.add(self.hub.state, self.hub.cfg_path, src.bare)
        with self.assertRaises(linkadd.Refused):
            self.peek("https://github.com/acme/kit/tree/dev/plugins/pdf")


class Review(Base):
    """What the review of this change found."""

    def test_the_owners_risk_words_are_in_the_fingerprint_of_an_update(self):
        # `hub tools risk` words stay on the record an update writes; the core's catalog adds them to the risk
        src = self.repo("alice/seo", SEO)
        got = self.peek("https://github.com/alice/seo")
        self.install("https://github.com/alice/seo", got["entries"][0], got["at"])
        cfg = self.hub.cfg()
        cfg["sets"] = [{**s, "risk": ["external"]} if s.get("plugin") else s for s in cfg["sets"]]
        with open(self.hub.cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        src.commit({"skills/audit/scripts/check.py": "print(3)\n"})
        look = self.peek("https://github.com/alice/seo")
        row = look["entries"][0]
        self.assertEqual(row["risk"], ["code", "external"])
        self.install("https://github.com/alice/seo", row, look["at"])
        catalog._runs_cache.clear()
        built = catalog.build({**catalog.DEFAULTS, **self.hub.cfg(), "base": []})
        self.assertEqual(toolsuggest.fingerprint({"catalog": built, "sessions": {}}, "seo@seo"), row["fp"])

    def test_a_press_that_fails_after_connecting_the_catalog_leaves_it_unconnected(self):
        self.repo("alice/seo", SEO)
        got = self.peek("https://github.com/alice/seo")
        with mock.patch.object(mpinstall, "install_shown", side_effect=mpinstall.Changed("moved")):
            with self.assertRaises(mpinstall.Changed):
                self.install("https://github.com/alice/seo", got["entries"][0], got["at"])
        self.assertNotIn("seo", self.hub.cfg().get("marketplaces") or {})
        self.assertFalse(os.path.isdir(marketplace.catalog_dir(self.hub.state, "seo")))

    def test_a_repo_whose_catalog_name_another_source_has_is_refused(self):
        other = self.repo("bob/seo", SEO)
        marketplaces.add(self.hub.state, self.hub.cfg_path, other.bare)
        self.repo("alice/seo", SEO)
        self.repos["alice/seo"] = Source(self, SEO).bare   # the same catalog name from another source
        with self.assertRaises(linkadd.Refused) as e:
            self.peek("https://github.com/alice/seo")
        self.assertIn("seo", str(e.exception))

    def test_removing_takes_it_from_closed_sessions_too_and_not_from_removed_ones(self):
        self.repo("alice/seo", SEO)
        got = self.peek("https://github.com/alice/seo")
        self.install("https://github.com/alice/seo", got["entries"][0], got["at"])
        st = {"sessions": {n: {"state": state, "tools": ["seo@seo"]} for n, state in
                           (("a", "idle"), ("b", "closed"), ("c", "failed"), ("d", "removed"))}}
        put = []
        lines = linkadd.take_from_all(st, self.hub.cfg_path, "seo@seo", lambda *a: put.append(a))
        self.assertEqual([p[1] for p in put], ["a", "b", "c"])
        self.assertTrue(lines)

    def test_what_runs_is_named_without_a_stray_colon_or_a_folder_for_an_event(self):
        got = linkadd.groups([["mcp", 'seo: github: {"command": "npx"}'], ["mcp", "seo: linear: {}"],
                              ["hook", 'seo: skills/x/SKILL.md {"command": "sh"}']])
        kinds = {g["kind"]: g for g in got}
        self.assertEqual(kinds["mcp"]["names"], ["github", "linear"])
        self.assertEqual((kinds["hook"]["count"], kinds["hook"].get("events"), kinds["hook"]["names"]),
                         (1, None, ["skills/x/SKILL.md"]))

    def test_a_command_the_summary_cuts_is_marked(self):
        for size, said in ((120, "x" * 120), (121, "x" * 120 + "…")):
            (hook,) = linkadd.groups([["hook", 'seo: Stop {"command": "%s"}' % ("x" * size)]])
            self.assertEqual(hook["commands"], [said])

    def test_any_failure_after_connecting_takes_the_catalog_off_unless_something_is_installed_from_it(self):
        self.repo("acme/kit", KIT)
        got = self.peek("https://github.com/acme/kit", entry="pdf")
        with mock.patch.object(mpinstall, "install_shown", side_effect=KeyError("pinned")):
            with self.assertRaises(KeyError):
                self.install("https://github.com/acme/kit", got["entries"][0], got["at"])
        self.assertNotIn("kit", self.hub.cfg().get("marketplaces") or {})
        # a second press of the same repo used the catalog meanwhile: the first one's failure leaves it
        self.install("https://github.com/acme/kit", got["entries"][0], got["at"])
        linkadd._undo(self.hub.state, self.hub.cfg_path, self.repos["acme/kit"], {})
        self.assertIn("kit", self.hub.cfg()["marketplaces"])

    def test_a_built_in_name_from_another_source_is_refused_at_the_look(self):
        self.repo("acme/kit", KIT)
        with mock.patch.object(marketplaces, "builtin_of", lambda n: "https://github.com/real/kit.git" if n == "kit" else None):
            with self.assertRaises(linkadd.Refused):
                self.peek("https://github.com/acme/kit")


class Lone(Base):
    def test_a_one_plugin_catalog_of_the_link_goes_with_its_plugin_and_others_stay(self):
        self.repo("alice/seo", SEO)
        got = self.peek("https://github.com/alice/seo")
        self.install("https://github.com/alice/seo", got["entries"][0], got["at"])
        mpinstall.uninstall(self.hub.state, self.hub.cfg_path, "seo@seo")
        linkadd.lone(self.hub.state, self.hub.cfg_path, "seo")
        self.assertNotIn("seo", self.hub.cfg().get("marketplaces") or {})
        # a catalog of two, and one connected by the command, stay
        self.repo("acme/kit", KIT)
        got = self.peek("https://github.com/acme/kit", entry="pdf")
        self.install("https://github.com/acme/kit", got["entries"][0], got["at"])
        mpinstall.uninstall(self.hub.state, self.hub.cfg_path, "pdf@kit")
        self.assertEqual(linkadd.lone(self.hub.state, self.hub.cfg_path, "kit"), [])
        voice = self.repo("acme/voice", TEXT)
        marketplaces.add(self.hub.state, self.hub.cfg_path, voice.bare)
        self.assertEqual(linkadd.lone(self.hub.state, self.hub.cfg_path, "voice"), [])
        self.assertEqual(sorted(self.hub.cfg()["marketplaces"]), ["kit", "voice"])


class Served(test_web.WebTest):
    """The page's two points: the look answers what the core read, the press installs and gives as the owner."""

    def setUp(self):
        super().setUp()
        self.cfg = os.path.join(self.state, "hub.json")
        with open(self.cfg, "w") as f:
            json.dump({}, f)
        env = mock.patch.dict(os.environ, {"HUB_CONFIG": self.cfg})
        env.start()
        self.addCleanup(env.stop)
        self.src = Source(self, SEO)
        patch = mock.patch.object(linkadd, "source", lambda repo: self.src.bare)
        patch.start()
        self.addCleanup(patch.stop)
        self.seed()
        self.j.append("core.started", None, {"pid": 1, "tools_self": 1, "lead_tools": 2})
        self.hubd("en")

    def hubd(self, lang):
        """hubd's language: it keeps the one it started with; the page server here follows this journal's (core/tail.py
        — on a slow machine the switch fell between the look and the catalog read again, winstand)."""
        self.hubd_lang = lang
        self.j.append("catalog.loaded", None, {"tools": {}, "lang": lang})
        self.settle()

    def look(self, **more):
        code, body = self.req("POST", "/api/tools/link", {"link": "https://github.com/alice/seo", **more})
        self.assertEqual(code, 200, body)
        return json.loads(body)

    def arrive(self, web, tool, code):
        """In place of hubd: the catalog read again with the installed plugin."""
        catalog._runs_cache.clear()
        with mock.patch.object(i18n, "current", return_value=self.hubd_lang):
            built = catalog.build({**catalog.DEFAULTS, **catalog.read_settings(self.cfg), "base": []})
        from core import redact
        self.j.append("catalog.loaded", None, {"tools": redact.public_catalog(built), "lang": self.hubd_lang})
        self.settle()
        return True

    def press(self, got, **more):
        row = got["entries"][0]
        return self.req("POST", "/api/tools/add", {"link": "https://github.com/alice/seo", "entry": row["name"],
                                                   "at": got["at"], "code": row["code"], "rights": row["rights"],
                                                   "fp": row["fp"], **more})

    def test_the_look_names_what_runs_and_who_has_it(self):
        got = self.look(session="a")
        row = got["entries"][0]
        self.assertEqual((got["kind"], row["granted"], row["holders"]), ("plugins", False, []))
        self.assertIs(json.loads(self.req("GET", "/api/marketplaces")[1])["link"], True)
        self.assertEqual(self.req("POST", "/api/tools/link", {"link": "x", "session": "ghost"})[0], 404)
        self.assertEqual(self.req("POST", "/api/tools/link", {"link": "https://gitlab.com/a/b"})[0], 400)

    def test_the_press_installs_and_gives_as_the_owner_with_the_fingerprint_shown(self):
        self.core_decides()
        got = self.look(session="a")
        with mock.patch("modules.web.linkweb._arrived", side_effect=self.arrive):
            code, body = self.press(got, session="a")
        self.assertEqual(code, 200, body)
        self.assertIs(json.loads(body)["granted"], True)
        (ev,) = [e for e in journal.read(self.j.path) if e["type"] == "tools.granted"]
        self.assertEqual((ev["entity"], ev["data"]["tool"], ev["data"]["fp"], ev["data"]["owner"]),
                         ("a", "seo@seo", got["entries"][0]["fp"], True))

    def test_hubd_speaking_another_language_than_the_page_still_gives(self):
        # live: hubd keeps the language it started with — after a switch of the language, or on a new hub that learned
        # the owner's later; the page server speaks the new one
        self.core_decides()
        self.hubd("ru")
        with mock.patch.object(i18n, "current", return_value="en"):
            got = self.look(session="a")
        with mock.patch("modules.web.linkweb._arrived", side_effect=self.arrive):
            code, body = self.press(got, session="a")
        self.assertEqual(code, 200, body)
        self.assertIs(json.loads(body)["granted"], True)

    def test_another_fingerprint_installs_but_does_not_give(self):
        self.core_decides()
        got = self.look(session="a")
        got["entries"][0]["fp"] = "0" * 16
        with mock.patch("modules.web.linkweb._arrived", side_effect=self.arrive):
            code, body = self.press(got, session="a")
        self.assertEqual(code, 409, body)
        self.assertEqual((json.loads(body)["installed"], json.loads(body)["granted"]), (True, False))
        self.settle()
        self.assertNotIn("seo@seo", next(s for s in self.snap()["sessions"] if s["name"] == "a")["tools"])

    def test_a_press_without_what_was_shown_or_to_an_older_core_is_refused_before_installing(self):
        got = self.look(session="a")
        for drop in ("at", "code", "rights", "fp"):
            row = dict(got["entries"][0])
            code, _ = self.req("POST", "/api/tools/add", {"link": "https://github.com/alice/seo", "entry": "seo",
                                                          "session": "a", "at": got["at"],
                                                          **{k: row[k] for k in ("code", "rights", "fp") if k != drop},
                                                          **({"at": None} if drop == "at" else {})})
            self.assertEqual(code, 400, drop)
        self.j.append("core.started", None, {"pid": 2})      # an older hubd: it would not check the fingerprint
        self.settle()
        self.assertEqual(self.press(got, session="a")[0], 409)
        self.assertFalse((catalog.read_settings(self.cfg).get("marketplaces") or {}))

    def test_settings_install_without_a_session_gives_nothing(self):
        got = self.look()
        code, body = self.press(got)
        self.assertEqual(code, 200, body)
        self.assertIs(json.loads(body)["granted"], False)
        self.assertEqual([e for e in self.spooled() if e["type"] == "tools.granted"], [])

    def test_remove_takes_the_plugin_from_every_session_first_and_its_lone_catalog_too(self):
        self.core_decides()
        got = self.look(session="a")
        with mock.patch("modules.web.linkweb._arrived", side_effect=self.arrive):
            self.assertEqual(self.press(got, session="a")[0], 200)
        self.settle()
        code, body = self.req("POST", "/api/plugins/remove", {"name": "seo@seo"})
        self.assertEqual(code, 200, body)
        (ev,) = [e for e in journal.read(self.j.path) if e["type"] == "tools.revoked"]
        self.assertEqual((ev["entity"], ev["data"]["tool"]), ("a", "seo@seo"))
        cfg = catalog.read_settings(self.cfg)
        self.assertEqual(([s for s in cfg.get("sets") or [] if s.get("plugin")], cfg.get("marketplaces") or {}), ([], {}))


    def test_remove_while_the_reader_is_busy_removes_nothing(self):
        # who has it is not known then: removing anyway would leave it in their sets, to come back with an install
        self.core_decides()
        got = self.look(session="a")
        with mock.patch("modules.web.linkweb._arrived", side_effect=self.arrive):
            self.assertEqual(self.press(got, session="a")[0], 200)
        with mock.patch("modules.web.linkweb._state", return_value=None):
            code, _ = self.req("POST", "/api/plugins/remove", {"name": "seo@seo"})
        self.assertEqual(code, 400)
        self.assertEqual([s["entry"] for s in catalog.read_settings(self.cfg).get("sets") or [] if s.get("plugin")], ["seo"])


class CatalogLanguage(unittest.TestCase):
    """hubd says which language its catalog's words of what runs are in: the page's look gives the fingerprint in it."""

    def test_the_catalog_carries_hubds_language_and_comes_again_when_it_changes(self):
        import tempfile
        import types
        import platforms
        from core.daemon import Hub
        state = tempfile.mkdtemp(prefix="cat-lang-")
        self.addCleanup(platforms.current.rmtree, state)
        cfg = os.path.join(state, "hub.json")
        with open(cfg, "w") as f:
            json.dump({}, f)
        with mock.patch.dict(os.environ, {"HUB_CONFIG": cfg}):
            h = Hub(state, types.SimpleNamespace(), clock=lambda: 1000.0)
            h.execute = lambda a: None
            for lang in ("en", "en", "ru"):
                with mock.patch.object(i18n, "current", return_value=lang):
                    h.load_catalog()
        got = [e["data"].get("lang") for e in journal.read(h.journal.path) if e["type"] == "catalog.loaded"]
        self.assertEqual((got, h.state["catalog_lang"]), (["en", "ru"], "ru"))


def load_tests(loader, standard, pattern):
    suite = unittest.TestSuite()   # Served is a WebTest: only its own tests, not the ones it inherits
    for cls in (Parse, Look, Press, Review, Lone, Served, CatalogLanguage):
        suite.addTests(cls(n) for n in cls.__dict__ if n.startswith("test"))
    return suite
