"""The hub skill (plugins/hub-base/skills/hub/SKILL.md) names the core's ways to wait and the command forms sessions
otherwise guess. 2026-11-30, the audit of how sessions use the core (two weeks of the fleet's transcripts): ~114 h of turns
deaf to messages in `until … sleep` loops, 14.7 h of them over a session's own background output; `hub run` called 0 times
against 322 nohup/setsid/systemd-run/crontab; ScheduleWakeup instead of `hub schedule add --at`; ~400 `--help` calls,
most on `hub shot`, `hub schedule add` and `hub wait`; `find ~` for a project folder instead of `hub projects`; and
backticks inside a double-quoted `hub send "…"` run by the sender's shell — the skill's template was in double quotes."""
import tests  # noqa: F401 — keeps the machine's settings out
import os
import re
import unittest

SKILL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugins", "hub-base", "skills", "hub",
                     "SKILL.md")


def skill():
    with open(SKILL, encoding="utf-8") as f:
        return f.read()


def commands():
    """The lines of the skill's command block."""
    return re.search(r"## Commands\n\n```\n(.*?)```", skill(), re.S).group(1).splitlines()


class SkillWaits(unittest.TestCase):
    def test_the_waiting_paragraph_names_the_cores_ways(self):
        text = " ".join(skill().split())
        start = text.index("**Waiting for someone or something**")
        para = text[start:text.index("## Commands")]
        self.assertIn("don't poll its `.output` in a loop", para)
        self.assertIn("`hub run`", para)
        self.assertIn("not nohup, setsid, systemd-run or crontab", para)
        self.assertIn("`hub schedule add` with `--at`, not ScheduleWakeup", para)
        self.assertIn('`hub waiting "<it>"` and end the turn', para)
        self.assertIn("CI over ~10 min", para)

    def test_the_command_block_has_the_forms_sessions_looked_up(self):
        block = commands()
        for start in ("hub run --until 6h ", "hub wait \"", "hub schedule add --at \"YYYY-MM-DD HH:MM\" --prompt",
                      "hub shot <url>", "hub projects"):
            with self.subTest(start):
                self.assertTrue([line for line in block if line.startswith(start)], start)
        shot = next(line for line in block if line.startswith("hub shot"))
        self.assertIn("--steps", shot)

    def test_the_send_template_is_in_single_quotes(self):
        send = next(line for line in commands() if line.startswith("hub send <"))
        self.assertIn("'<text>'", send)
        self.assertNotIn('"<text>"', send)
        self.assertIn("backticks", send)
        self.assertIn("--file", send)


if __name__ == "__main__":
    unittest.main()
