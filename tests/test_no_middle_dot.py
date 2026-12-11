"""The owner's rule: the middle dot is not a separator in the page and in Telegram. The parts of a line are joined by a
comma, a colon or a space, a qualifier goes into parentheses. The one exception is the mark that parts the pieces of a
status line (under the field, in the header, the filter pill): a middle dot drawn by CSS (`content: "·"`), paler than the
text next to it, not a character in a string.

This test keeps the strings and the code that build them clean. The CLI output (but the mini-hub queue row of `hub status`,
core.minihub.) and the texts that sessions read keep their form, and the Settings sections have their own pass (the
page-per-section redesign)."""
import json
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOT = "·"

# the catalogs: the page, Telegram, "Files" and the core's lines that reach the page; the Settings sections are another change
PREFIXES = ("web.", "telegram.", "files.", "core.owner.", "core.minihub.")
SETTINGS = ("web.accounts.", "web.brief.", "web.bus.", "web.modinfo.", "web.modules.", "web.plugins.", "web.secrets.",
            "web.setup.", "web.themes.", "web.updates.", "web.clean.usage_bars_hint", "web.usage.manifest_")

# page files that build lines out of parts (no Settings code in them)
PAGE_FILES = [
    "modules/web/static/js/" + f for f in (
        "api.js", "attachments.js", "boards.js", "busthread.js", "cards.js", "dock.js", "feed.js", "feedsearch.js", "kit.js",
        "limits.js", "main.js", "markdown.js", "mcpwait.js", "schedule.js", "sidebar.js", "strip.js", "voice.js", "voicehelp.js")
] + [
    "modules/web/static/clean/rows.js", "modules/web/static/clean/usage.js", "modules/web/static/index.html",
    "modules/web/static/css/dock.css", "modules/web/static/css/feed.css", "modules/web/static/css/sidebar.css",
    "modules/web/bundled/usage/main.js", "modules/files/static/files.js", "modules/telegram/bot.py",
]


def code_of(path):
    """The file without its comments (// and /* */ in JS and CSS, # in Python): what is left builds the text."""
    text = open(os.path.join(REPO, path), encoding="utf-8").read()
    if path.endswith(".py"):
        return "\n".join(re.sub(r"(^|\s)#.*$", "", line) for line in text.splitlines())
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return "\n".join(re.sub(r"(^|\s)//.*$", "", line) for line in text.splitlines())


def separator_in(value):
    """A dot used as a separator: between spaces, or at an end of the string (a part that is joined to a neighbour)."""
    return (" " + DOT + " ") in value or value.startswith(DOT + " ") or value.endswith(" " + DOT) or value == DOT


class NoMiddleDot(unittest.TestCase):
    def catalogs(self):
        folder = os.path.join(REPO, "i18n")
        for name in sorted(os.listdir(folder)):
            if name.endswith(".json") and name not in ("sync.json", "pending.json", "stage.json", "glossary.json"):
                yield name[:-5], json.load(open(os.path.join(folder, name), encoding="utf-8"))

    def test_the_strings_of_the_page_and_of_telegram_have_no_dot_between_parts(self):
        bad = []
        for lang, cat in self.catalogs():
            for key, value in cat.items():
                if not key.startswith(PREFIXES) or key.startswith(SETTINGS):
                    continue
                forms = value.values() if isinstance(value, dict) else [value]
                if any(isinstance(v, str) and separator_in(v) for v in forms):
                    bad.append(f"{lang}:{key}")
        self.assertEqual(bad, [], "a middle dot as a separator: join the parts with a comma or a colon, a qualifier in parentheses")

    def test_the_code_that_builds_the_lines_has_no_dot_either(self):
        bad = []
        for path in PAGE_FILES:
            for n, line in enumerate(code_of(path).splitlines(), 1):
                if path.endswith(".css"):
                    line = re.sub(r'content:\s*"\u00b7"', "", line)   # the drawn mark between parts (the next test)
                if DOT in line:
                    bad.append(f"{path}:{n}: {line.strip()[:100]}")
        self.assertEqual(bad, [])

    def test_the_parts_of_a_flex_row_are_parted_by_a_paler_dot(self):
        for path, rule in (("modules/web/static/css/dock.css", ".stat-left > * + *::before"),
                           ("modules/web/static/css/feed.css", ".head .head-meta .sep::before"),
                           ("modules/web/static/css/sidebar.css", ".wpill .ws::before"),
                           ("modules/web/static/clean/clean.css", "html.th-clean .clean-sep::before")):
            css = code_of(path)
            body = re.search(re.escape(rule) + r"\s*\{([^}]*)\}", css)
            self.assertTrue(body, f"{rule} is there")
            self.assertIn('content: "\u00b7"', body.group(1), f"{rule}: the dot is the mark")
            self.assertNotRegex(body.group(1), r"width: 1px|background", f"{rule}: no thin line")

    def test_the_dot_of_the_status_line_is_not_read_by_a_screen_reader_and_still_drawn_where_alt_text_is_unknown(self):
        # the empty alternative text keeps a screen reader from reading the mark; a browser without that syntax (Firefox before
        # 128, Safari before 17.4) drops the declaration whole, so the plain one stands first and it keeps the dot
        body = re.search(r"\.stat-left > \* \+ \*::before\s*\{([^}]*)\}", code_of("modules/web/static/css/dock.css")).group(1)
        plain, alt = body.find('content: "·";'), body.find('content: "·" / "";')
        self.assertGreaterEqual(plain, 0, "the plain declaration is there")
        self.assertGreater(alt, plain, "the one with alt text comes after it: an old browser keeps the first")


if __name__ == "__main__":
    unittest.main()
