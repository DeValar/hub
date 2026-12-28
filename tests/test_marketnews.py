"""The hub's own catalog pass with `marketplaces_auto_update` on names the updates it left to the owner in one plain
notice (core/marketnews.py): the plugin, both versions, why it waits, where to go; each version once (`told` of the
catalog in hub.json)."""
import tests  # noqa: F401 — do not see the machine's settings
import copy
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from core import (admit, catalog, codestore, engineplugins, journal, marketnews, marketplace, marketplaces, mpinstall,
                  owner, views)
from tests import test_mpinstall as mp
from tests.test_marketplace import Catalog
from tests.test_modapi_sources import Hub, Source, manifest

RIGHTS, OLDER = "it asks for new rights", "it is older than the installed one"
LOWER = "the catalog names a lower version than the installed one"
PLACE = "the hub cannot confirm that it comes from the same place as the installed one"
REVOKED = "the catalog had revoked the installed one"
COMMAND = "a core module, updated by the command `hub marketplace install owl@shop`"
UNLISTED = "; Settings does not list it, it is updated by the command `hub marketplace install owl@shop`"


def hook(folder, i):
    return {f"{folder}/hooks/hooks.json": {"hooks": {"SessionStart": [{"hooks": [
        {"type": "command", "command": f"echo {i}"}]}]}}} if i else {}


def kit(version, i, **man):
    """The files of a hub plugin owl whose release i asks for one more right: a process, or a hook of its skills."""
    files = {"plugins/owl/hub-plugin.json": {"name": "owl", "description": "An owl", "version": version, **man},
             "plugins/owl/main.js": f"// {i}\n", marketplace.FILE: mp.cat(mp.owl(version=version))}
    if man.get("skills"):
        files.update({"plugins/owl/.claude-plugin/marketplace.json": {"name": "kit", "plugins": [
            {"name": "k", "source": "./k"}]}, "plugins/owl/k/.claude-plugin/plugin.json": {"name": "k"},
            "plugins/owl/k/skills/k/SKILL.md": f"---\nname: k\ndescription: {i}\n---\n"}, **hook("plugins/owl/k", i))
    return files


# form -> the files of its release i (0 — the installed one) under the version
FORMS = {
    "page": lambda v, i: kit(v, i, web="main.js", **({"run": ["python3", f"v{i}.py"]} if i else {})),
    "page and skills": lambda v, i: kit(v, i, web="main.js", skills=True),
    "skills only": lambda v, i: kit(v, i, skills=True),
    "skill set entry": lambda v, i: {".claude-plugin/marketplace.json": {"name": "shop", "plugins": [
        {"name": "owl", "source": "./plugins/owl", "version": v}]},
        "plugins/owl/skills/owl/SKILL.md": f"---\nname: owl\ndescription: {i}\n---\n", **hook("plugins/owl", i)},
    "module": lambda v, i: {marketplace.FILE: mp.cat(mp.owl(version=v, type="module")),
                            "plugins/owl/module.json": manifest(name="owl", ver=v), "plugins/owl/main.py": f"print({i})\n"},
}


class Base(unittest.TestCase):
    def setUp(self):
        self.stand("page")

    def stand(self, form):
        """A hub with owl@shop 1.0.0 of the form installed by the owner."""
        self.form, self.hub, self.at, self.notices = form, Hub(self, {"theme": "x"}), time.time(), []
        self.src = Source(self, FORMS[form]("1.0.0", 0))
        marketplaces.add(self.hub.state, self.hub.cfg_path, self.src.bare)
        self.install()
        self.stood = self.hub.cfg()

    def again(self):
        """hub.json as stand() left it: nothing told, 1.0.0 installed (its code is still there: nothing was updated)."""
        self.edit(lambda raw: (raw.clear(), raw.update(copy.deepcopy(self.stood))))

    def install(self, text="owl@shop"):
        return mpinstall.install(self.hub.state, self.hub.cfg_path, text, accept=True)

    def release(self, v, i, **entry):
        """A catalog commit with version v and release i of the code; entry — over the fields of the catalog's entry."""
        files = FORMS[self.form](v, i)
        listed = (files.get(marketplace.FILE) or files[".claude-plugin/marketplace.json"])["plugins"][0]
        listed.update(entry)
        for k in [k for k, x in listed.items() if x is None]:
            listed.pop(k)
        return self.src.commit(files)

    def edit(self, change):
        with catalog.edit_settings(self.hub.cfg_path) as raw:
            change(raw)

    def auto(self, on=True, **hooks):
        """The hub's own pass, two periods later -> the texts of the notices it sent."""
        self.edit(lambda raw: raw.update(marketplaces_auto_update=on))
        self.at += 2 * marketplaces.REFRESH
        self.notices.clear()
        lines, ok = marketplaces.update(self.hub.state, self.hub.cfg_path, now=self.at, auto=True, unattended=True, **{
            "notify": lambda title, text: self.notices.append((title, text)), **hooks})
        self.assertTrue(ok, lines)
        self.log = "\n".join(lines)
        return [text for _, text in self.notices]

    def one(self, *lines):
        """The pass sent exactly one notice, with exactly these updates."""
        got = self.auto()
        self.assertEqual(len(got), 1, got)
        self.assertEqual([x for x in got[0].splitlines() if x.startswith("- ")], [f"- {x}" for x in lines])
        return got[0]

    def told(self, name="shop"):
        """{entry: the version told} of the catalog; every mark begins with a commit, the installed one."""
        told = self.hub.cfg()["marketplaces"].get(name, {}).get("told")
        for mark in (told or {}).values():
            self.assertRegex(str(mark), "^([0-9a-f]{40} |{})")                 # {} — by hand, of an entry that is gone
        return told and {k: x[41:] for k, x in told.items() if x}

    def meanwhile(self, do):
        """do() runs in the middle of the pass: shop is read and decided, zoo is being downloaded."""
        if "zoo" not in self.hub.cfg()["marketplaces"]:
            marketplaces.add(self.hub.state, self.hub.cfg_path, Catalog(self, {"name": "zoo", "plugins": []}).bare)
        real = marketplace.fetch

        def fetch(*a, **kw):
            if kw.get("name") == "zoo":
                do()
            return real(*a, **kw)
        return mock.patch.object(marketplace, "fetch", fetch)


class Tells(Base):
    def waits(self, why):
        """The reason as the notice gives it for this form: with the command where Settings → Plugins has no "Update"."""
        return COMMAND if self.form == "module" else why + UNLISTED * (self.form == "skills only")

    def test_an_update_of_every_form_is_named_once_and_the_next_version_again(self):
        for form in FORMS:
            with self.subTest(form):
                self.stand(form)
                why = self.waits(RIGHTS)
                self.release("1.1.0", 1)
                text = self.one(f"`owl@shop`: `1.0.0` → `1.1.0` — {why}")
                self.assertEqual(text.endswith("\n\nTo look at them and update: Settings → Plugins."),
                                 form not in ("skills only", "module"), text)
                self.assertEqual([t for t, _ in self.notices], ["Plugins"])
                self.release("1.1.0", 2)                                       # the same version, other code
                self.assertEqual(self.auto(), [])
                self.assertIn("can be updated: owl@shop", self.log)            # the log is as it was
                self.release("1.2.0", 2)
                self.one(f"`owl@shop`: `1.0.0` → `1.2.0` — {why}")
                self.assertEqual(self.told(), {"owl": "1.2.0"})

    def test_without_a_version_the_code_tells_one_update_from_another(self):
        for form in FORMS:
            with self.subTest(form):
                self.stand(form)
                sha = self.release("1.1.0", 1, version=None)
                self.one(f"`owl@shop`: `1.0.0` → `{sha[:7]}` — {self.waits(RIGHTS)}")
                self.src.commit({"README.md": "another commit of the catalog, the same code of the entry\n"})
                self.assertEqual(self.auto(), [])
                sha = self.release("1.1.0", 2, version=None)
                self.one(f"`owl@shop`: `1.0.0` → `{sha[:7]}` — {self.waits(RIGHTS)}")
        row = {"name": "owl", "source": {"kind": "github", "sha": "b" * 40}}, "plugin", "shop:owl", "a" * 40
        self.assertEqual(marketnews._mark(self.hub.state, "shop", "c" * 40, row), "a" * 40 + " " + "b" * 40)

    def named_again(self, listed, code, first, second):
        """Named -> the owner updated -> new code under the same version of the entry (listed): named again, once. code —
        the version the code itself has; first, second — the two lines: `{was}` and `{now}` are the short commits."""
        self.stand(self.form)
        was = self.release(code, 1, version=listed)
        self.one("`owl@shop`: `1.0.0` → " + first.format(now=was[:7]))
        self.assertEqual(self.auto(), [])
        self.install()
        self.assertEqual(self.auto(), [])
        now = self.release(code, 2, version=listed)
        self.one("`owl@shop`: " + second.format(was=was[:7], now=now[:7]))
        self.src.commit({"README.md": "the same code of the entry\n"})
        self.assertEqual(self.auto(), [])

    def test_a_catalog_that_does_not_raise_its_version(self):
        for self.form in FORMS:
            with self.subTest(self.form):
                why = self.waits(RIGHTS)
                self.named_again("1.1.0", "1.1.0", f"`1.1.0` — {why}", f"`1.1.0` → `{{now}}` — {why}")

    def test_a_catalog_whose_version_lags_behind_the_code(self):
        for self.form in FORMS:
            with self.subTest(self.form):
                why, was = self.waits(RIGHTS) if self.form != "module" else LOWER, "1.1.0"
                first = why
                if self.form == "skill set entry":                             # its version is the entry's: installed, too
                    first, was = LOWER, "0.5.0"
                self.named_again("0.5.0", "1.1.0", f"`{{now}}` — {first}", f"`{was}` → `{{now}}` — {why}")

    def test_a_catalog_that_does_not_raise_its_version_over_code_without_one(self):
        """Nothing to compare the entry's version with: the installed one is not known."""
        for self.form in ("page", "page and skills", "skills only", "module"):
            with self.subTest(self.form):
                why = self.waits(RIGHTS)
                self.named_again("1.1.0", "", f"`1.1.0` — {why}", f"`{{was}}` → `1.1.0` — {why}")

    def test_nobody_named_a_version_as_in_most_catalogs_of_claude_and_codex(self):
        self.stand("skill set entry")
        was = self.release("", 0, version=None)
        marketplaces.update(self.hub.state, self.hub.cfg_path, "shop", now=self.at)
        self.install()
        now = self.release("", 1, version=None)
        self.one(f"`owl@shop`: `{was[:7]}` → `{now[:7]}` — {RIGHTS}")
        ext = "e" * 40                                                         # an entry of another repo: its own commit
        self.release("", 1, version=None, source={"source": "url", "url": "https://example.com/owl.git", "sha": ext})
        self.one(f"`owl@shop`: `{was[:7]}` → `{ext[:7]}` — {PLACE}")

    def test_a_version_that_says_nothing_gives_way_to_the_commit(self):
        """The same version over other code, a version against what the code said, one with nothing to show."""
        for form in FORMS:
            with self.subTest(form, version="the same"):
                self.stand(form)
                sha = self.release("1.0.0", 1)
                self.one(f"`owl@shop`: `1.0.0` → `{sha[:7]}` — {self.waits(RIGHTS)}")
                self.release("1.0.0", 2)                                       # not updated yet: named once is enough
                self.assertEqual(self.auto(), [])
        for form in ("page", "page and skills", "skills only"):                # the entry's version lags behind its code's
            with self.subTest(form, version="lags"):
                self.stand(form)
                sha = self.release("1.1.0", 1, version="0.5.0")
                self.one(f"`owl@shop`: `1.0.0` → `{sha[:7]}` — {self.waits(RIGHTS)}")
        self.stand("page")
        sha = self.release("1.1.0", 1, version="\u200b\u202e")
        self.one(f"`owl@shop`: `1.0.0` → `{sha[:7]}` — {RIGHTS}")
        self.assertEqual((marketnews._code("\u200b", None), marketnews._code("\u200b", "a")), ("`?`", "`a`"))

    def test_older_code_is_called_older_and_no_way_to_it_is_named(self):
        """Neither the command nor the page: its "Update" would roll the installed one back. The code of a module, and of a
        skill set with a lower version, the pass does not read: only the version of the catalog is known to be lower."""
        for form in FORMS:
            with self.subTest(form):
                self.stand(form)
                self.release("0.9.0", 0)
                sha = self.src.commit({"plugins/owl/NEW.md": "x\n"})
                text = self.one("`owl@shop`: `1.0.0` → " + (
                    f"`{sha[:7]}` — {LOWER}" if form in ("skill set entry", "module") else f"`0.9.0` — {OLDER}"))
                self.assertNotIn("hub marketplace", text)
                self.assertNotIn("Settings", text)
                if form in ("page", "page and skills", "skills only"):         # the entry's version is not its code's
                    sha = self.release("0.9.0", 0, version="1.5.0")
                    self.one(f"`owl@shop`: `1.0.0` → `{sha[:7]}` — {OLDER}")
        with mock.patch.object(codestore, "older", return_value=True):         # an earlier commit, the same version
            self.stand("skill set entry")
            sha = self.src.commit({"plugins/owl/NEW.md": "x\n"})
            self.one(f"`owl@shop`: `1.0.0` → `{sha[:7]}` — {OLDER}")

    def test_a_module_added_by_hand_ahead_of_the_catalog(self):
        """The command would put the catalog's older code over the owner's newer one."""
        src = Source(self, {marketplace.FILE: {"name": "den", "plugins": []}, "owl/module.json": manifest("owl", "2.0.0")})
        marketplaces.add(self.hub.state, self.hub.cfg_path, src.bare)
        self.hub.add(src.bare, subdir="owl")
        sha = src.commit({marketplace.FILE: {"name": "den", "plugins": [
            {"name": "owl", "type": "module", "source": "./owl", "version": "1.5.0"}]},
            "owl/module.json": manifest("owl", "1.5.0")})
        self.assertNotIn("hub marketplace", self.one(f"`owl@den`: `2.0.0` → `{sha[:7]}` — {LOWER}"))

    def test_names_of_the_longest_kind_are_whole(self):
        """A cut command does not work. The longest line there is still fits the stored text."""
        shop, owl = "s" * 41, "o" * 41
        self.assertTrue(marketplace.NAME.fullmatch(shop) and not marketplace.NAME.fullmatch(shop + "s"))

        def den(at):
            return {marketplace.FILE: {"name": shop, "plugins": [
                {"name": owl, "type": "module", "source": f"./{at}", "version": "2" * 40}]},
                f"{at}/module.json": manifest("owl", "v" * 99)}
        src = Source(self, den("a"))
        marketplaces.add(self.hub.state, self.hub.cfg_path, src.bare)
        self.install(f"{owl}@{shop}")
        src.commit(den("b"))
        text = self.one(f"`{owl}@{shop}`: `{'v' * 80}` → `{'2' * 40}` — a core module, its code is in another place now: take the "
                        f"installed one off with `hub module remove`, then `hub marketplace install {owl}@{shop}`")
        self.assertLess(len(text), owner.NOTICE_TEXT // 2)

    def test_the_version_of_a_module_whose_folder_holds_several(self):
        def den(version, mods):
            return {marketplace.FILE: {"name": "den", "plugins": [
                {"name": "owl", "type": "module", "source": "./mods", "version": version}]},
                **{f"mods/{n}/module.json": manifest(n, v) for n, v in mods.items()}}
        why = COMMAND.replace("shop", "den")
        for mods, shown in (({"aaa": "9.9.9", "owl": "1.0.0"}, "1.0.0"), ({"nest": "1.0.0"}, "1.0.0"),
                            ({"aaa": "9.9.9", "bbb": "1.0.0"}, None), ({"owl": ""}, None)):
            with self.subTest(mods):
                self.stand("page")
                src = Source(self, den("1.0.0", mods))
                marketplaces.add(self.hub.state, self.hub.cfg_path, src.bare)
                self.install("owl@den")
                was = self.hub.cfg()["modules"]["sources"][0]["commit"]
                src.commit(den("1.1.0", {n: "1.1.0" for n in mods}))
                self.one(f"`owl@den`: `{shown or was[:7]}` → `1.1.0` — {why}")

    def test_the_way_it_names_leads_to_the_update(self):
        """Every form, every reason but "older": a row of Settings → Plugins with a newer version, or the command, which
        shows the new rights and asks for --accept."""
        for form in FORMS:
            self.stand(form)
            for version, what, change in (("1.1.0", RIGHTS, {}), ("1.2.0", PLACE, {"market_source": ""}),
                                          ("1.3.0", REVOKED, {"revoked": "stole keys"}), ("1.4.0", PLACE, None)):
                if form == "module" and what != RIGHTS:
                    continue
                with self.subTest(form, what=what, moved=change is None):
                    self.again()
                    self.edit(lambda raw: [x.update(change or {}) for _, _, x in marketplaces._records(raw)])
                    if change is None:
                        self.src.commit({k.replace("plugins/owl/", "moved/"): v for k, v in FORMS[form](version, 1).items()})
                    self.release(version, 1, **({"source": "./moved"} if change is None else {}))
                    text, cfg = self.auto()[0], self.hub.cfg()
                    self.assertIn(self.waits(what), text)
                    e, = [e for e in marketplaces.page(self.hub.state, self.hub.cfg_path)["entries"] if e.get("newer")]
                    rows = [*cfg.get("extensions", {}), *(x["key"] for x in engineplugins.installed(cfg))]
                    self.assertEqual(e["installed"] in rows, "Settings → Plugins" in text, text)
                    self.assertEqual("`hub marketplace install owl@shop`" in text, "Settings → Plugins" not in text, text)
                    if form != "module":                                       # its rights are module.json's: none new here
                        with self.assertRaises(mpinstall.NeedsConsent) as asked:
                            mpinstall.install(self.hub.state, self.hub.cfg_path, "owl@shop")
                        self.assertIn("hub marketplace install owl@shop --accept", str(asked.exception))
                        self.assertIn("v1.py" if form == "page" else "echo 1", str(asked.exception))
                    self.install()
                    self.assertFalse([e for e in marketplaces.page(self.hub.state, self.hub.cfg_path)["entries"]
                                      if e.get("newer")])

    def test_what_the_pass_does_not_take_says_why(self):
        """An install the hub does not know the source of, or one that was revoked. Of a lower version only the number is known."""
        def unknown(rec):
            rec.pop("market_source")

        def revoked(rec):
            rec["revoked"] = "stole keys"
        for form in ("page", "page and skills", "skills only", "skill set entry"):
            self.stand(form)
            self.src.commit({"plugins/owl/NEW.md": "x\n"})
            for change, version, why in ((unknown, "1.1.0", PLACE), (unknown, "0.9.0", LOWER),
                                         (revoked, "1.2.0", REVOKED), (revoked, "0.8.0", REVOKED)):
                with self.subTest(form, change=change.__name__, version=version):
                    self.again()
                    self.edit(lambda raw: [change(x) for _, _, x in marketplaces._records(raw)])
                    sha = self.release(version, 0)
                    new = sha[:7] if version < "1" else version                # its code is not read: it may lag behind it
                    text = self.one(f"`owl@shop`: `1.0.0` → `{new}` — {why if why == LOWER else self.waits(why)}")
                    self.assertEqual("Settings → Plugins" in text, form != "skills only" and why != LOWER)

    def test_an_entry_that_moved_to_another_folder(self):
        for form in FORMS:
            with self.subTest(form):
                self.stand(form)
                self.src.commit({k.replace("plugins/owl/", "moved/"): v for k, v in FORMS[form]("1.1.0", 0).items()})
                self.release("1.1.0", 0, source="./moved")
                self.one("`owl@shop`: `1.0.0` → `1.1.0` — " + (
                    self.waits(PLACE) if form != "module" else "a core module, its code is in another place now: take the "
                    "installed one off with `hub module remove`, then `hub marketplace install owl@shop`"))

    def test_the_command_of_a_moved_module_alone_would_add_a_second_one(self):
        """Why its line is another one: the way it names leaves one module."""
        from core import modsrc
        self.stand("module")
        self.src.commit({k.replace("plugins/owl/", "moved/"): v for k, v in FORMS["module"]("1.1.0", 0).items()})
        self.release("1.1.0", 0, source="./moved")
        self.assertIn("`hub module remove`, then `hub marketplace install owl@shop`", self.auto()[0])
        before = self.hub.cfg()["modules"]
        self.install()
        self.assertEqual(len(self.hub.cfg()["modules"]["sources"]), 2)
        self.edit(lambda raw: raw.update(modules=before))
        modsrc.remove(self.hub.state, self.hub.cfg_path, "owl")
        self.install()
        self.assertEqual([x["subdir"] for x in self.hub.cfg()["modules"]["sources"]], ["moved"])

    def test_a_module_whose_code_is_in_another_repo_now(self):
        self.stand("module")
        self.release("1.1.0", 0, source={"git": "https://example.com/owl.git", "sha": "b" * 40, "subdir": "plugins/owl"})
        self.assertIn("its code is in another place now", self.auto()[0])

    def test_two_modules_of_one_repo_and_one_added_by_hand(self):
        """A module's key is its repo; one the owner added by hand (`hub module add`) has no `market` and no `entry`."""
        def files(owl, fox):
            return {marketplace.FILE: {"name": "den", "plugins": [
                {"name": n, "type": "module", "source": f"./{n}", "version": v} for n, v in (("owl", owl), ("fox", fox))]},
                "owl/module.json": manifest(name="owl", ver=owl), "fox/module.json": manifest(name="fox", ver=fox)}

        def line(n, was, now):
            return f"`{n}@den`: `{was}` → `{now}` — a core module, updated by the command `hub marketplace install {n}@den`"
        for by_hand in (True, False):
            with self.subTest(by_hand=by_hand):
                self.stand("page")
                den = Source(self, files("1.0.0", "2.0.0"))
                marketplaces.add(self.hub.state, self.hub.cfg_path, den.bare)
                for n in ("owl", "fox"):
                    self.hub.add(den.bare, subdir=n) if by_hand else self.install(f"{n}@den")
                den.commit(files("1.1.0", "2.1.0"))
                self.one(line("owl", "1.0.0", "1.1.0"), line("fox", "2.0.0", "2.1.0"))
                den.commit(files("1.2.0", "2.2.0"))
                with self.meanwhile(lambda: self.edit(lambda raw: raw["modules"].update(
                        sources=[x for x in raw["modules"]["sources"] if x["subdir"] != "fox"]))):
                    self.one(line("owl", "1.0.0", "1.2.0"))

    def test_all_that_waits_is_one_notice_and_the_next_has_only_what_is_new(self):
        def den(**versions):
            return {marketplace.FILE: {"name": "den", "plugins": [
                {"name": n, "type": "module", "source": f"./{n}", "version": v} for n, v in versions.items()]},
                **{f"{n}/module.json": manifest(name=n, ver=v) for n, v in versions.items()}}

        def line(n, now):
            return f"`{n}@den`: `1.0.0` → `{now}` — a core module, updated by the command `hub marketplace install {n}@den`"
        src = Source(self, den(fox="1.0.0", elk="1.0.0"))
        marketplaces.add(self.hub.state, self.hub.cfg_path, src.bare)
        self.install("fox@den")
        self.install("elk@den")
        self.release("1.1.0", 1)
        src.commit(den(fox="2.0.0", elk="1.0.0"))
        both = self.one(line("fox", "2.0.0"), f"`owl@shop`: `1.0.0` → `1.1.0` — {RIGHTS}")
        src.commit(den(fox="2.0.0", elk="3.0.0"))
        self.assertNotIn("Settings", self.one(line("elk", "3.0.0")))
        self.assertIn("Settings → Plugins", both)                              # one of the two is updated there
        self.assertEqual(self.auto(), [])
        self.assertEqual((self.told("den"), self.told()), ({"fox": "2.0.0", "elk": "3.0.0"}, {"owl": "1.1.0"}))

    def test_a_long_list_fits_the_stored_text_and_the_rest_is_in_the_next_notice(self):
        def den(v):
            return {marketplace.FILE: {"name": "den", "plugins": [
                {"name": f"owl-{i}", "type": "module", "source": f"./m{i}", "version": v} for i in range(24)]},
                **{f"m{i}/module.json": manifest(name=f"owl-{i}", ver=v) for i in range(24)}}
        src, seen = Source(self, den("1.0.0")), []
        marketplaces.add(self.hub.state, self.hub.cfg_path, src.bare)
        self.edit(lambda raw: raw.update(modules={"sources": [
            {"git": src.bare, "subdir": f"m{i}", "commit": "a" * 40} for i in range(24)]}))
        with mock.patch.object(marketplaces, "_newer", return_value=True):
            for n in (True, True, False):
                got = self.auto()
                self.assertEqual(bool(got), n)
                for text in got:
                    self.assertLessEqual(len(text), owner.NOTICE_TEXT)
                    self.assertNotIn("Settings", text)                         # nothing here is updated there
                    seen += [x.split("`")[1] for x in text.splitlines() if x.startswith("- ")]
        self.assertEqual(sorted(seen), sorted([f"owl-{i}@den" for i in range(24)]))

    def test_the_authors_words_stay_one_line_of_text(self):
        self.release("1.1.0", 1, version="1.1\n- [x](https://example.com) `y`\u202e")
        self.one(f"`owl@shop`: `1.0.0` → `1.1 - [x](https://example.com) 'y'` — {RIGHTS}")
        self.assertEqual(len(marketnews._code("x" * 500)), 82)                 # a manifest's version has no limit


class Silent(Base):
    def test_off_a_manual_update_a_sessions_pass_and_an_update_that_installed_itself(self):
        self.release("1.1.0", 1)
        for off in (None, False, "true", 1):
            self.assertEqual(self.auto(off), [])
        self.edit(lambda raw: raw.update(marketplaces_auto_update=True))
        for how in ({"name": "shop"}, {}, {"auto": True}):                     # auto alone — `--auto` of a session
            self.at += 2 * marketplaces.REFRESH
            lines, _ = marketplaces.update(self.hub.state, self.hub.cfg_path, now=self.at, **how,
                                           notify=lambda *a: self.notices.append(a))
            self.assertIn("can be updated: owl@shop", "\n".join(lines))
        self.assertEqual((self.notices, self.told()), ([], None))
        self.install()
        self.src.commit({"plugins/owl/main.js": "// the same rights\n"})
        self.assertEqual(self.auto(), [])
        self.assertIn("updated by itself: owl@shop", self.log)
        self.assertIsNone(self.told())

    def test_the_named_version_that_then_installed_itself(self):
        """The installed commit changes without the owner only by this pass's own install: nothing is left to name."""
        for form in ("page", "page and skills", "skills only", "skill set entry"):
            with self.subTest(form):
                self.stand(form)
                self.release("1.1.0", 1)
                self.assertEqual(len(self.auto()), 1)
                self.src.commit({**FORMS[form]("1.1.0", 0), **{k: {"hooks": {}} for k in FORMS[form]("1.1.0", 1)
                                                               if k.endswith("hooks.json")}})
                self.assertEqual(self.auto(), [])                              # the author took the new right back
                self.assertIn("updated by itself: owl@shop", self.log)
                self.assertEqual(self.auto(), [])

    def test_a_revoked_entry_and_a_failed_install(self):
        self.release("1.1.0", 1, revoked="steals keys")
        self.assertEqual(self.auto(), [])
        self.assertIn("steals keys", self.log)
        self.src.commit(FORMS["page"]("1.1.0", 1))
        with mock.patch.object(marketplace, "fetch_code", side_effect=RuntimeError("no network")):
            self.assertEqual(self.auto(), [])
        self.assertIn("no network", self.log)
        self.one(f"`owl@shop`: `1.0.0` → `1.1.0` — {RIGHTS}")                  # it was not marked as told

    def test_a_record_changed_while_its_update_was_downloading(self):
        real = marketplace.fetch_code

        def meanwhile(*a, **kw):
            self.edit(lambda raw: raw["extensions"]["shop:owl"].update(note="mine"))
            return real(*a, **kw)
        self.release("1.1.0", 1)
        with mock.patch.object(marketplace, "fetch_code", meanwhile):
            self.assertEqual(self.auto(), [])                                  # the pass did not decide about it
        self.one(f"`owl@shop`: `1.0.0` → `1.1.0` — {RIGHTS}")

    def test_what_the_owner_did_while_the_pass_was_reading(self):
        def nothing():
            pass

        def removed():
            self.edit(lambda raw: raw.update(extensions={}, sets=[], modules={}))

        def disconnected():
            marketplaces.remove(self.hub.state, self.hub.cfg_path, "shop")

        def another():
            self.edit(lambda raw: raw["marketplaces"]["shop"].update(source="https://example.com/other.git"))
        for form in FORMS:
            self.stand(form)
            self.release("1.1.0", 1)
            with self.meanwhile(nothing):   # the catalog zoo is connected
                self.stood = self.hub.cfg()
            for do in (nothing, removed, another, disconnected, self.install):   # the last one: it replaces the old code
                with self.subTest(form, do=do.__name__):
                    self.again()
                    with self.meanwhile(do):
                        self.assertEqual(len(self.auto()), do is nothing)
                    self.assertNotIn("not told", self.log)
                    self.assertEqual(self.told(), {"owl": "1.1.0"} if do is nothing else None)


class Remembers(Base):
    LINE = f"`owl@shop`: `1.0.0` → `1.1.0` — {RIGHTS}"

    def setUp(self):
        super().setUp()
        self.release("1.1.0", 1)

    def test_a_notice_that_failed_is_a_line_of_the_log_and_the_next_pass_sends_it(self):
        seen = []

        def broken(title, text):
            seen.append(self.told())
            raise OSError("disk full")
        self.auto(notify=broken)
        self.assertIn("the owner was not told of the updates that wait: disk full", self.log)
        self.assertIn("can be updated: owl@shop", self.log)
        self.auto(notify=None)                                                 # a caller that cannot tell: not a failure
        self.assertNotIn("not told", self.log)
        self.assertEqual((seen, self.told()), ([None], None))
        self.one(self.LINE)

    def test_a_pass_that_broke_tells_what_it_had_read(self):
        with self.meanwhile(lambda: self.edit(lambda raw: raw["marketplaces"]["zoo"].update(
                source="https://example.com/other.git"))), self.assertRaisesRegex(RuntimeError, "zoo"):
            self.auto()
        self.assertEqual(len(self.notices), 1)
        self.assertEqual(self.told(), {"owl": "1.1.0"})

    def test_told_of_a_wrong_shape_does_not_stop_the_pass(self):
        for bad in ("abc", None, [1], 7, {"owl": 7}, {"owl": None}, {"gone": {}}):
            with self.subTest(bad=bad):
                self.edit(lambda raw: raw["marketplaces"]["shop"].update(told=bad))
                self.one(self.LINE)
                self.assertEqual(self.told()["owl"], "1.1.0")
                self.assertEqual(self.auto(), [])

    def test_hub_ups_own_process_puts_it_into_the_hubs_chat_and_a_session_does_not(self):
        j = journal.Journal(os.path.join(self.hub.state, "journal.jsonl"))
        j.append("session.requested", "hub", {"cwd": "/h", "kind": "hub", "channel": "cli", "owner": True})

        def said(**who):
            def due(raw):
                raw["marketplaces_auto_update"] = True
                raw["marketplaces"]["shop"]["updated"] = 0
            self.edit(due)
            env = {k: v for k, v in os.environ.items() if k not in ("HUB_SESSION", "HUB_EXTENSION", "HUB_MODULE")}
            env.update(HUB_STATE_DIR=self.hub.state, HUB_CONFIG=self.hub.cfg_path, HUB_CLI_WAIT="0", **who)
            r = subprocess.run([sys.executable, mp.HUB, "marketplace", "update", "--auto"], env=env, capture_output=True,
                               text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("can be updated: owl@shop", r.stdout)
            box = os.path.join(self.hub.state, "spool")
            items = [catalog.read_settings(os.path.join(box, n)) for n in sorted(os.listdir(box))
                     if n.endswith(".json")] if os.path.isdir(box) else []
            return [x for x in items if x["type"] == "owner.notify"]
        self.assertEqual(said(HUB_SESSION="hub"), [])
        (x,) = said()
        self.assertEqual(len(said()), 1)                                       # still the first one: no second
        st = journal.load_state(self.hub.state)
        self.assertIsNone(admit.check(st, x["type"], x["entity"], x["data"], x["src"]))
        ((feed, row),) = views._items(st, {"seq": st["seq"] + 1, "ts": 1, **x})
        self.assertEqual((feed, row["kind"], row["title"]), ("hub", "notify", "Plugins"))
        self.assertIn(self.LINE, row["text"])


if __name__ == "__main__":
    unittest.main()
