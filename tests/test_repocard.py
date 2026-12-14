"""The card "make this folder a git repository" on a real git (core/repocard.py, hosts/worktree.make_repo, the daemon's
repo_make): the owner's «Yes» does `git init` and a first commit, the next folder check turns the session into a mini-hub,
and its executors get copies of the new repository; every refusal leaves the folder as it was and tells the owner why."""
import tests  # noqa: F401 — do not see the machine's settings
import contextlib
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

import platforms
from core import minihub
from core.daemon import Hub
from hosts import worktree
from modules.telegram import bot as tg
from tests.test_executor_folders import OWNER, git, repo


PRIVATE = "-----BEGIN " + "PRIVATE KEY-----\nMIIB\n-----END " + "PRIVATE KEY-----\n"   # (the scanners of keys in repos read a literal)
OPENSSH = "-----BEGIN OPENSSH " + "PRIVATE KEY-----\nb3Bl\n-----END OPENSSH " + "PRIVATE KEY-----\n"
PUBLIC = "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"


def plain(tmp, name="research", files=("a.txt", "sub/b.txt", ".hidden"), texts=None):
    """A folder that is not git, with some files (texts: what a file holds, by its path; else its own path)."""
    folder = os.path.join(tmp, name)
    for rel in files:
        path = os.path.join(folder, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write((texts or {}).get(rel, rel + "\n"))
    os.makedirs(folder, exist_ok=True)
    return folder


@contextlib.contextmanager
def author_env(**env):
    """The environment where git finds an author only in the files a test names: what a machine or a CI sets for it
    (GIT_AUTHOR_*, GIT_COMMITTER_*, EMAIL) is cleared first; env is then set."""
    with mock.patch.dict(os.environ):
        for key in [k for k in os.environ if k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_")) or k.upper() == "EMAIL"]:
            del os.environ[key]
        os.environ.update(env)
        yield


@contextlib.contextmanager
def case_sensitive_git():
    """The git of a case-sensitive disk (Linux), on any system: `git init` takes core.ignorecase from the disk, this overrides it."""
    with mock.patch.dict(os.environ, {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.ignorecase",
                                      "GIT_CONFIG_VALUE_0": "false"}):
        yield


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="repocard-"))
        self.addCleanup(platforms.current.rmtree, self.tmp)


class Make(Tmp):
    """worktree.make_repo: what the core does on «Yes», and what it refuses."""

    def test_the_folder_becomes_a_repository_with_one_commit_of_every_file(self):
        folder = plain(self.tmp)
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(git(folder, "rev-list", "--count", "HEAD"), "1")
        self.assertEqual(sorted(git(folder, "ls-files").split("\n")), [".hidden", "a.txt", "sub/b.txt"])
        self.assertEqual(git(folder, "status", "--short"), "")                  # nothing left over, nothing changed
        with open(os.path.join(folder, "a.txt")) as f:
            self.assertEqual(f.read(), "a.txt\n")
        self.assertEqual(worktree.folder(folder), ("ok", None))

    def test_an_empty_folder_gets_an_empty_first_commit(self):
        folder = os.path.join(self.tmp, "empty")
        os.makedirs(folder)
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(git(folder, "rev-list", "--count", "HEAD"), "1")

    def test_the_commit_is_the_owners_when_git_knows_who_he_is_and_the_hubs_when_it_does_not(self):
        bare = self.config("[user]\n\tuseConfigOnly = true\n", "bare")           # git may not guess an author from the machine
        with author_env(GIT_CONFIG_GLOBAL=bare, GIT_CONFIG_NOSYSTEM="1"):
            folder = plain(self.tmp, "one")
            worktree.make_repo(folder)
        self.assertEqual(git(folder, "log", "-1", "--format=%an <%ae>"), "Agents Hub <hub@localhost>")   # no identity here
        cfg = os.path.join(self.tmp, "gitconfig")
        with open(cfg, "w") as f:
            f.write("[user]\n\tname = Some Owner\n\temail = owner@example.test\n")
        with author_env(GIT_CONFIG_GLOBAL=cfg):
            folder = plain(self.tmp, "two")
            worktree.make_repo(folder)
        self.assertEqual(git(folder, "log", "-1", "--format=%an <%ae>"), "Some Owner <owner@example.test>")

    def test_a_folder_inside_a_repository_is_never_made_a_nested_one(self):
        parent = repo(self.tmp)
        sub = os.path.join(parent, "notes")
        os.makedirs(sub)
        how, top = worktree.make_repo(sub)
        # git names the top its own way (forward slashes on Windows): the same folder, not the same string
        self.assertEqual(how, "exists")
        self.assertTrue(os.path.samefile(top, parent), (top, parent))
        self.assertFalse(os.path.exists(os.path.join(sub, ".git")))
        self.assertEqual(worktree.make_repo(parent)[0], "exists")               # and a repo itself is left alone

    def test_a_big_folder_is_refused_before_anything_is_made(self):
        folder = plain(self.tmp, files=[f"f{i}.txt" for i in range(5)])
        with mock.patch.object(worktree, "REPO_FILES", 3):
            self.assertEqual(worktree.make_repo(folder)[0], "big")
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        folder = plain(self.tmp, "heavy", files=["x.bin"])
        with mock.patch.object(worktree, "REPO_BYTES", 1):
            self.assertEqual(worktree.make_repo(folder)[0], "big")              # by size too
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))

    def test_a_link_is_not_followed_in_the_count(self):
        folder = plain(self.tmp, files=["a.txt"])
        big = plain(self.tmp, "elsewhere", files=[f"f{i}.txt" for i in range(10)])
        try:
            os.symlink(big, os.path.join(folder, "link"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("no links here")
        with mock.patch.object(worktree, "REPO_FILES", 3):
            self.assertEqual(worktree.make_repo(folder)[0], "made")

    def test_a_refusal_of_git_is_gits_line_and_makes_nothing(self):
        folder = plain(self.tmp)
        real = worktree._git
        line = "fatal: detected dubious ownership in repository at '/srv/u/x'"

        def fake(cwd, *args, **kw):
            if args[:2] == ("rev-parse", "--show-toplevel"):
                return 128, "", "warning: something first\n" + line
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", fake):
            self.assertEqual(worktree.make_repo(folder), ("error", line))
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))

    def test_a_failed_commit_puts_the_folder_back(self):
        folder = plain(self.tmp)
        real = worktree._git
        line = "fatal: unable to auto-detect email address"

        def fake(cwd, *args, **kw):
            if "commit" in args:
                return 128, "", "hint: x\n" + line
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", fake):
            self.assertEqual(worktree.make_repo(folder), ("error", line))
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))          # the .git this call made is gone
        self.assertEqual(sorted(os.listdir(folder)), [".hidden", "a.txt", "sub"])   # and the files are as they were

    def test_a_git_that_does_not_answer_in_time_raises_and_puts_the_folder_back(self):
        folder = plain(self.tmp)
        real = worktree._git

        def fake(cwd, *args, **kw):
            if "add" in args:
                raise subprocess.TimeoutExpired(["git"], 1)
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", fake), self.assertRaises(subprocess.TimeoutExpired):
            worktree.make_repo(folder)
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))

    def test_a_missing_folder_is_an_error(self):
        self.assertEqual(worktree.make_repo(os.path.join(self.tmp, "gone"))[0], "error")

    def test_secrets_dependencies_and_litter_stay_out_of_the_first_commit(self):
        files = ["src/main.py", "README.md", ".claude/settings.json", ".env", ".env.local", "keys/id_ed25519",
                 "keys/id_rsa", "deploy/cert.pem", "deploy/tls.key", ".claude/settings.local.json",
                 "node_modules/dep/index.js", "web/node_modules/x.js", ".venv/pyvenv.cfg", ".venv/bin/python",
                 "pkg/__pycache__/m.pyc", ".DS_Store", "src/.DS_Store", ".claude/worktrees/copy/a.txt"]
        folder = plain(self.tmp, files=files, texts={"deploy/cert.pem": PRIVATE, "deploy/tls.key": PRIVATE})
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(sorted(git(folder, "ls-files").split("\n")), [".claude/settings.json", "README.md", "src/main.py"])
        self.assertEqual(git(folder, "status", "--short"), "")
        for rel in files:                                                       # nothing is removed from the folder
            self.assertTrue(os.path.exists(os.path.join(folder, *rel.split("/"))), rel)
        git(folder, "add", "-A")                                                # and the owner's own `git add` keeps them out too
        self.assertEqual(len(git(folder, "ls-files").split("\n")), 3)
        with open(os.path.join(folder, ".git", "info", "exclude"), encoding="utf-8") as f:
            self.assertIn(".[eE][nN][vV]*", f.read())
        self.assertFalse(os.path.exists(os.path.join(folder, ".git", worktree.REPO_MARK)))   # finished: no mark left

    def test_a_gitignore_of_the_folder_that_takes_a_secret_back_refuses_the_repository_and_names_the_path(self):
        cases = (("!.env\n", ".env", ".env"), ("!.env*\n", ".env.local", ".env.local"), ("!*.key\n", "server.key", "server.key"),
                 ("!*_ed25519\n", "id_ed25519", "id_ed25519"), ("!*.p12\n", "keys/cert.p12", "keys/cert.p12"))
        for i, (ignore, secret, path) in enumerate(cases):
            with self.subTest(ignore=ignore):
                folder = plain(self.tmp, f"folder{i}", files=[".gitignore", "a.txt", secret],
                               texts={".gitignore": ignore, "server.key": PRIVATE})
                self.assertEqual(worktree.make_repo(folder), ("taken", path))   # the folder's own rules beat .git/info/exclude
                self.assertFalse(os.path.exists(os.path.join(folder, ".git")))  # nothing is made, nothing is left half done
                self.assertEqual(sorted(os.listdir(folder)), sorted({".gitignore", "a.txt", secret.split("/")[0]}))

    def test_a_name_git_and_the_rules_read_by_different_case_is_refused_not_left_untracked(self):
        folder = plain(self.tmp, files=["a.txt", ".DS_STORE"])
        # the git of a case-sensitive disk (Linux): .DS_Store in the exclude file does not match .DS_STORE, so git adds it
        # (the credential names are written in any case and never come to this)
        with case_sensitive_git():
            self.assertEqual(worktree.make_repo(folder), ("taken", ".DS_STORE"))
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))          # not a repository with "?? .DS_STORE" for a stash

    def test_a_path_that_is_not_utf8_is_checked_like_any_other(self):
        folder = plain(self.tmp, files=[".gitignore", "a.txt"], texts={".gitignore": "!.env\n"})
        try:
            odd = os.path.join(os.fsencode(folder), b"caf\xe9")
            os.makedirs(odd)
            with open(os.path.join(odd, b".env"), "w") as f:
                f.write("x")
        except (OSError, UnicodeError):   # Windows: a bytes path is decoded as UTF-8 first, by join too (names are UTF-16)
            self.skipTest("this disk takes only UTF-8 names")
        self.assertEqual(worktree.make_repo(folder), ("taken", "caf�/.env"))
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))

    def test_the_index_is_read_as_bytes(self):
        folder = plain(self.tmp, files=["a.txt"])
        real = worktree._git
        seen = []

        def fake(cwd, *args, **kw):
            if "ls-files" in args:
                seen.append(kw.get("binary"))
                if kw.get("binary"):
                    return 0, b"a.txt\0caf\xe9/.env\0", ""
                return 0, "a.txt\0caf�/.env\0", ""                          # what a text reading made of it
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", fake):
            self.assertEqual(worktree.make_repo(folder), ("taken", "caf�/.env"))
        self.assertEqual(seen, [True])

    def test_a_pipe_named_like_a_key_is_never_opened(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("no named pipes here")
        folder = plain(self.tmp, files=["a.txt"])
        pipe = os.path.join(folder, "pipe.key")
        os.mkfifo(pipe)
        os.symlink(os.path.join(folder, "a.txt"), os.path.join(folder, "link.pem"))   # portable: POSIX only, no mkfifo = skipped above
        opened, real = [], open

        def watching(path, *a, **kw):
            opened.append(os.path.basename(str(path)))
            if os.path.basename(str(path)) == "pipe.key":
                raise OSError("a pipe would block the job here")
            return real(path, *a, **kw)
        with mock.patch("hosts.worktree.open", watching, create=True):
            self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertNotIn("pipe.key", opened)                                    # a pipe blocks the reader for good, under the job lock
        self.assertNotIn("link.pem", opened)                                    # a link is not followed

    def test_what_the_commit_leaves_out_is_narrow_secrets_and_dependencies_only(self):
        keep = ["Pitch.key", ".env.example", ".env.sample", ".env.template", "venv/notes.txt", "certs/public.pem",
                "certs/chain.pem", "docs/envs.md", "web/package.json", "tools/virtualenv.md", "Talk.key/Index/Slide.iwa"]
        out = [".env", ".envrc", "app/.env.production", ".env-prod", ".env_local", "private/server.pem", "deploy/tls.key", "keys/der.key",
               "keys/late.pem", "tools/venv/pyvenv.cfg", "tools/venv/lib/x.py", "tools/conda/conda-meta/history",
               "tools/conda/lib/y.py", "old/.venv/bin/activate", "old/.venv/bin/python", "node_modules/a.js"]
        texts = {"Pitch.key": "PK\x03\x04 a Keynote file\n", "certs/public.pem": PUBLIC, "certs/chain.pem": PUBLIC * 3,
                 "private/server.pem": PRIVATE, "deploy/tls.key": PRIVATE, "keys/der.key": "\x30\x82\x04\xa4 no header at all\n",
                 "keys/late.pem": PUBLIC * 400 + PRIVATE}                       # the key after more than 16 KB of certificates
        folder = plain(self.tmp, files=keep + out, texts=texts)
        self.assertGreater(len(texts["keys/late.pem"]), 16384)
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(sorted(git(folder, "ls-files").split("\n")), sorted(keep))
        self.assertEqual(git(folder, "status", "--short"), "")                  # and the rest is ignored, not left to look like news

    def test_the_usual_credential_files_stay_out_of_the_first_commit_and_their_public_halves_do_not(self):
        keep = ["id_rsa.pub", "keys/id_ed25519.pub", "keys/ID_RSA.PUB", "docs/credentials.md", "docs/npmrc.md",
                "src/netrc_parser.py", "src/id_rsa_parser.py", "id_rsa_dir/notes.txt", "README.md", ".env.example",
                ".Env.Sample", "images/id_card.png", "docs/id_rsa_howto.md"]
        # named like a credential file: out by the name alone
        named = [".netrc", "home/.pypirc", "credentials.json", "cloud/Credentials.JSON", "id_rsa", "id_dsa", "id_ecdsa",
                 "id_ed25519", "server_rsa", "backup/ID_RSA", "deploy_RSA", "ops/Deploy_ED25519", ".ENV", "app/.Env.local",
                 "ci/Cert.P12", "ci/KEY.PFX"]
        # named like a key's name with something after it: out when it holds a private key (what a person made of the name)
        copies = ["keys/id_rsa.bak", "keys/id_rsa.old", "keys/id_ecdsa.2024", "id_ed25519_sk", "id_ecdsa_sk", "id_rsa_old",
                  "id_rsa-backup", "id_rsa2", "id_rsa~", "keys/ID_RSA_OLD", "backup/Id_Ed25519.BAK"]
        out = named + copies
        texts = {rel: OPENSSH if rel.endswith("2") else PRIVATE for rel in copies}
        texts.update({"docs/id_rsa_howto.md": "Make a key with ssh-keygen -t rsa; never commit the file it writes.\n",
                      "keys/id_ed25519.pub": "ssh-ed25519 AAAAC3Nza owner@example.com\n"})
        for sensitive in (False, True):   # and on a disk that tells case apart, as on Linux: ID_RSA is as secret as id_rsa
            with self.subTest(case_sensitive=sensitive), contextlib.ExitStack() as stack:
                if sensitive:
                    stack.enter_context(case_sensitive_git())
                folder = plain(self.tmp, f"cred{sensitive}", files=keep + out, texts=texts)
                self.assertEqual(worktree.make_repo(folder), ("made", None))
                self.assertEqual(sorted(git(folder, "ls-files").split("\n")), sorted(keep))
                self.assertEqual(git(folder, "status", "--short"), "")

    def test_a_key_saved_in_utf16_stays_out_by_the_name_ssh_keygen_gives_it(self):
        # what `type key > id_rsa.bak` writes in a Windows PowerShell: the content check looks for ASCII and cannot read it
        keys = ["id_rsa.bak", "id_ed25519_sk", "keys/ID_RSA.BAK", "keys/id_ecdsa_sk.old", "backup/Id_Dsa", "id_ed25519.2024"]
        keep = ["id_rsa.pub", "keys/ID_RSA.PUB", "src/id_rsa_parser.py", "images/id_card.png", "id_rsa_notes.txt"]
        for sensitive in (False, True):
            with self.subTest(case_sensitive=sensitive), contextlib.ExitStack() as stack:
                if sensitive:
                    stack.enter_context(case_sensitive_git())
                folder = plain(self.tmp, f"wide{sensitive}", files=["a.txt"])
                for rel in keys + keep:
                    os.makedirs(os.path.join(folder, os.path.dirname(rel)), exist_ok=True)
                    with open(os.path.join(folder, *rel.split("/")), "wb") as f:
                        f.write(PRIVATE.encode("utf-16") if rel in keys else b"not a key\n")
                with open(os.path.join(folder, "id_rsa.bak"), "rb") as f:
                    self.assertNotIn(b"PRIVATE KEY", f.read())                 # a content check sees nothing here
                self.assertEqual(worktree.make_repo(folder), ("made", None))
                self.assertEqual(sorted(git(folder, "ls-files").split("\n")), sorted(["a.txt"] + keep))
                self.assertEqual(git(folder, "status", "--short"), "")

    def test_a_file_too_big_to_read_whole_is_a_secret_for_every_content_check_and_one_at_the_limit_is_not(self):
        limit = 1048576                                                         # 1 MiB, written out: the test does not read the code's constant
        pad = b"x" * 99 + b"\n"
        cases = {"keys/id_rsa.bak": (pad * (limit // 100 + 1) + PRIVATE.encode(), True),   # the key comes after the first MiB
                 "keys/id_rsa_big": (b"y" * (limit + 1), True),                 # too big to read, no key seen
                 "keys/id_rsa_edge": (b"y" * limit, False),                     # exactly the limit and no key: a work file
                 "keys/id_rsa_small": (b"y" * 100, False),
                 "certs/big.pem": (PUBLIC.encode() * (limit // 50), True),      # a pile of certificates, more than the limit
                 "web/.npmrc": (b"save-exact=true\n" * (limit // 15 + 1) + b"_auth=abc\n", True)}
        folder = plain(self.tmp, files=["a.txt"])
        for rel, (body, _) in cases.items():
            os.makedirs(os.path.join(folder, os.path.dirname(rel)), exist_ok=True)
            with open(os.path.join(folder, *rel.split("/")), "wb") as f:
                f.write(body)
        self.assertGreater(len(cases["keys/id_rsa.bak"][0]), limit + 1)
        self.assertGreater(len(cases["certs/big.pem"][0]), limit)
        self.assertGreater(len(cases["web/.npmrc"][0]), limit)
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(sorted(git(folder, "ls-files").split("\n")),
                         sorted(["a.txt"] + [rel for rel, (_, out) in cases.items() if not out]))

    def test_an_npmrc_is_left_out_when_it_holds_a_token_or_a_password_and_only_then(self):
        texts = {".npmrc": "//registry.example.com/:_authToken=${NPM_TOKEN}\n", "web/.npmrc": "_auth=abc\nregistry=x\n",
                 "api/.npmrc": "  //r.example.com/:_password=abc\n", "ci/.NPMRC": "registry=https://r.example.com/\n_AUTHTOKEN=1\n",
                 "lib/.npmrc": "registry=https://registry.example.com/\n@scope:registry=https://r.example.com/\n",
                 "docs/.npmrc": "# the token goes to the user's file: _authToken, _auth, _password\nsave-exact=true\n"}
        folder = plain(self.tmp, files=list(texts), texts=texts)
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(sorted(git(folder, "ls-files").split("\n")), ["docs/.npmrc", "lib/.npmrc"])
        self.assertEqual(git(folder, "status", "--short"), "")

    def test_a_gitignore_that_takes_back_a_credential_file_refuses_the_repository_too(self):
        secret_npmrc = "//registry.example.com/:_authToken=abc\n"
        cases = (("!.npmrc\n", ".npmrc", secret_npmrc), ("!.netrc\n", "home/.netrc", None), ("!.pypirc\n", ".pypirc", None),
                 ("!credentials.json\n", "credentials.json", None), ("!id_rsa*\n", "keys/id_rsa.bak", PRIVATE),
                 ("!id_rsa*\n", "keys/id_rsa_old", OPENSSH), ("!ID_RSA\n", "backup/ID_RSA", None),
                 ("!Credentials.JSON\n", "cloud/Credentials.JSON", None), ("!*_RSA\n", "ops/deploy_RSA", None))
        for sensitive in (False, True):
            for i, (ignore, secret, text) in enumerate(cases):
                with self.subTest(ignore=ignore, case_sensitive=sensitive), contextlib.ExitStack() as stack:
                    if sensitive:
                        stack.enter_context(case_sensitive_git())
                    folder = plain(self.tmp, f"back{sensitive}{i}", files=[".gitignore", "a.txt", secret],
                                   texts={".gitignore": ignore, secret: text or secret + "\n"})
                    self.assertEqual(worktree.make_repo(folder), ("taken", secret))
                    self.assertFalse(os.path.exists(os.path.join(folder, ".git")))

    def test_a_gitignore_that_takes_back_an_npmrc_without_a_token_refuses_nothing(self):
        folder = plain(self.tmp, files=[".gitignore", ".npmrc"], texts={".gitignore": "!.npmrc\n", ".npmrc": "registry=https://r.example.com/\n"})
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(sorted(git(folder, "ls-files").split("\n")), [".gitignore", ".npmrc"])

    def test_a_byte_order_mark_does_not_hide_a_token_on_the_first_line_of_an_npmrc(self):
        folder = plain(self.tmp, files=["a.txt"])
        mark = b"\xef\xbb\xbf"                                                   # what an editor on Windows writes first
        for rel, body in (("web/.npmrc", b"//registry.example.com/:_authToken=abc\n"), ("api/.npmrc", b"_auth=abc\n"),
                          ("lib/.npmrc", b"registry=https://registry.example.com/\n")):
            os.makedirs(os.path.join(folder, os.path.dirname(rel)), exist_ok=True)
            with open(os.path.join(folder, *rel.split("/")), "wb") as f:
                f.write(mark + body)
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(sorted(git(folder, "ls-files").split("\n")), ["a.txt", "lib/.npmrc"])

    def config(self, text, name):
        path = os.path.join(self.tmp, "gitconfig-" + name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_a_git_that_cannot_name_an_author_gets_the_half_its_config_lacks_for_this_commit(self):
        only = "[user]\n\tuseConfigOnly = true\n"                               # git does not guess a half from the machine
        for i, (config, want) in enumerate(((only + "\tname = Some Owner\n", "Some Owner <hub@localhost>"),
                                            (only + "\temail = dev@example.com\n", "Agents Hub <dev@example.com>"))):
            with self.subTest(config=config):
                with author_env(GIT_CONFIG_GLOBAL=self.config(config, f"half{i}"), GIT_CONFIG_NOSYSTEM="1"):
                    folder = plain(self.tmp, f"half{i}")
                    self.assertEqual(worktree.make_repo(folder), ("made", None))
                self.assertEqual(git(folder, "log", "-1", "--format=%an <%ae>"), want)
                with open(os.path.join(folder, ".git", "config"), encoding="utf-8") as f:
                    self.assertNotIn("[user]", f.read())                        # nothing is written to the owner's config

    def test_a_git_that_names_an_author_by_itself_is_given_nothing(self):
        # an address in the config and a name that git finds by itself (here: the environment, as the machine's own user
        # name would be): the owner's name stays, the hub gives no half
        cfg = self.config("[user]\n\temail = dev@example.com\n", "mixed")
        env = {"GIT_CONFIG_GLOBAL": cfg, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "Machine User",
               "GIT_COMMITTER_NAME": "Machine User"}
        calls = []
        real = worktree._git

        def spy(cwd, *args, **kw):
            calls.append(args)
            return real(cwd, *args, **kw)
        with author_env(**env), mock.patch.object(worktree, "_git", spy):
            folder = plain(self.tmp, "mixed")
            self.assertEqual(worktree.make_repo(folder), ("made", None))
        (commit,) = [a for a in calls if "commit" in a]
        self.assertEqual([a for a in commit if a.startswith("user.")], [])      # the commit carries no identity of the hub's
        self.assertEqual(git(folder, "log", "-1", "--format=%an|%ae").split("|"),
                         ["Machine User", git(folder, "config", "-f", cfg, "user.email")])   # the owner's address, git's own name

    def test_an_address_git_would_only_guess_from_the_machine_is_not_the_commits(self):
        # no author anywhere: git (without useConfigOnly) would take user@host from the machine, and that address would go
        # out with the first push. The hub's own is given instead.
        with author_env(GIT_CONFIG_GLOBAL=self.config("", "empty"), GIT_CONFIG_NOSYSTEM="1"):
            guess = subprocess.run(["git", "var", "GIT_AUTHOR_IDENT"], capture_output=True, text=True)
            folder = plain(self.tmp, "guess")
            self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(git(folder, "log", "-1", "--format=%an <%ae>"), "Agents Hub <hub@localhost>",
                         f"git guessed: {guess.stdout.strip() or guess.stderr.strip()}")

    def test_an_address_only_the_environment_gives_is_the_commits_not_the_hubs(self):
        # EMAIL is the owner's address, but git does not take it with useConfigOnly, and a config address beats it: the
        # hub's address, given for what git cannot name, must not shadow it
        for i, (config, name) in enumerate((("", "Agents Hub"), ("[user]\n\tname = Some Owner\n", "Some Owner"))):
            with self.subTest(config=config):
                with author_env(GIT_CONFIG_GLOBAL=self.config(config, f"mail{i}"), GIT_CONFIG_NOSYSTEM="1", EMAIL="owner@example.com"):
                    folder = plain(self.tmp, f"mail{i}")
                    self.assertEqual(worktree.make_repo(folder), ("made", None))
                self.assertEqual(git(folder, "log", "-1", "--format=%an <%ae>|%cn <%ce>"),
                                 f"{name} <owner@example.com>|{name} <owner@example.com>")

    def test_the_address_in_a_whole_mailbox_of_the_environment_is_the_commits_address(self):
        # EMAIL may be "Some Owner <me@example.org>": the address is what stands inside the brackets
        for i, (mail, want) in enumerate((("Some Owner <me@example.org>", "me@example.org"), ("  <me@example.org>  ", "me@example.org"),
                                          ("me@example.org", "me@example.org"), ("Some Owner <>", "hub@localhost"))):
            with self.subTest(mail=mail):
                with author_env(GIT_CONFIG_GLOBAL=self.config("", f"box{i}"), GIT_CONFIG_NOSYSTEM="1", EMAIL=mail):
                    folder = plain(self.tmp, f"box{i}")
                    self.assertEqual(worktree.make_repo(folder), ("made", None))
                self.assertEqual(git(folder, "log", "-1", "--format=%ae|%ce"), f"{want}|{want}")

    def test_an_author_the_config_gives_by_the_folders_git_dir_is_the_commits(self):
        # includeIf "gitdir:" holds only inside a repository: asked before `git init`, git saw no author and the hub's was given
        folder = plain(self.tmp, "work")
        owner = self.config("[user]\n\tname = Work Owner\n\temail = work@example.com\n", "work")
        cfg = self.config("[user]\n\tuseConfigOnly = true\n[includeIf \"gitdir:" + pathlib.Path(folder).as_posix()
                          + "/\"]\n\tpath = " + pathlib.Path(owner).as_posix() + "\n", "include")
        with author_env(GIT_CONFIG_GLOBAL=cfg, GIT_CONFIG_NOSYSTEM="1"):
            self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(git(folder, "log", "-1", "--format=%an <%ae>"), "Work Owner <work@example.com>")

    def test_a_folder_with_another_repository_inside_is_refused_and_nothing_is_made(self):
        folder = plain(self.tmp, files=["a.txt"])
        inner = os.path.join(folder, "vendor", "lib")
        os.makedirs(inner)
        git(inner, "init", "-q")
        self.assertEqual(worktree.make_repo(folder), ("nested", "vendor/lib/.git"))   # git would take it as an empty gitlink
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        linked = plain(self.tmp, "two", files=["a.txt", "mod/.git"])            # a file named .git (a worktree, a submodule)
        self.assertEqual(worktree.make_repo(linked), ("nested", "mod/.git"))
        self.assertFalse(os.path.exists(os.path.join(linked, ".git")))

    def test_a_repository_inside_what_the_commit_leaves_out_does_not_count(self):
        folder = plain(self.tmp, files=["a.txt", "node_modules/dep/.git/HEAD", ".claude/worktrees/x/.git"])
        self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(git(folder, "ls-files"), "a.txt")

    def test_the_hubs_own_folders_are_refused(self):
        state = os.path.join(self.tmp, "state")
        sandbox = plain(state, "sandbox")
        home = plain(self.tmp, "hub-home", files=["CLAUDE.md"])
        inside_home = plain(home, "notes")
        hub = (state, home)
        for folder in (sandbox, state, home, self.tmp):                         # in the state, the state, the home, a folder holding both
            self.assertEqual(worktree.make_repo(folder, hub=hub), ("hub", None), folder)
            self.assertFalse(os.path.exists(os.path.join(folder, ".git")), folder)
        self.assertEqual(worktree.make_repo(inside_home, hub=hub)[0], "made")   # a folder some hub session picked inside home
        self.assertEqual(worktree.make_repo(plain(self.tmp, "mine"), hub=hub)[0], "made")

    def test_the_owners_global_hooks_templates_and_signing_do_not_run_in_the_background_job(self):
        if sys.platform == "win32":
            self.skipTest("the hooks and the signing program below are POSIX scripts")
        marks = os.path.join(self.tmp, "marks")
        os.makedirs(marks)

        def script(path, body):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(path, 0o755)
        hooks, template, gpg = (os.path.join(self.tmp, x) for x in ("hooks", "template", "gpg.sh"))
        for hook in ("pre-commit", "commit-msg", "post-commit"):
            script(os.path.join(hooks, hook), f"touch '{marks}/{hook}'")        # the owner's global core.hooksPath
        script(os.path.join(template, "hooks", "post-commit"), f"touch '{marks}/template'")   # init.templateDir
        script(gpg, f"touch '{marks}/gpg'\nexit 1")                             # the signing a background job cannot answer
        cfg = os.path.join(self.tmp, "gitconfig")
        with open(cfg, "w") as f:
            f.write(f"[user]\n\tname = Some Owner\n\temail = owner@example.test\n[core]\n\thooksPath = {hooks}\n"
                    f"[init]\n\ttemplateDir = {template}\n[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = {gpg}\n")
        folder = plain(self.tmp)
        with author_env(GIT_CONFIG_GLOBAL=cfg):
            self.assertEqual(worktree.make_repo(folder), ("made", None))
        self.assertEqual(os.listdir(marks), [])                                 # no hook, no signing program ran
        self.assertNotIn("gpgsig", git(folder, "cat-file", "-p", "HEAD"))
        self.assertEqual(git(folder, "log", "-1", "--format=%an"), "Some Owner")   # but the commit is the owner's

    def test_a_repository_the_hub_was_making_when_it_stopped_goes_and_a_made_one_stays(self):
        folder = plain(self.tmp)
        git(folder, "init", "-q")                                               # what a hub killed in the middle of `git add` leaves
        with open(os.path.join(folder, ".git", worktree.REPO_MARK), "w") as f:
            f.write("x")
        self.assertEqual(worktree.repo_unfinished(folder), "removed")
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        self.assertEqual(sorted(os.listdir(folder)), [".hidden", "a.txt", "sub"])
        done = plain(self.tmp, "done")
        worktree.make_repo(done)
        mark = os.path.join(done, ".git", worktree.REPO_MARK)
        with open(mark, "w") as f:                                              # killed between the commit and the mark's removal
            f.write("x")
        self.assertIsNone(worktree.repo_unfinished(done))
        self.assertTrue(os.path.isdir(os.path.join(done, ".git")))
        self.assertFalse(os.path.exists(mark))
        mine = plain(self.tmp, "mine")
        git(mine, "init", "-q")                                                 # the owner's own empty repository: not ours
        self.assertIsNone(worktree.repo_unfinished(mine))
        self.assertTrue(os.path.isdir(os.path.join(mine, ".git")))

    def test_a_repository_with_commits_that_git_cannot_read_keeps_its_history_whatever_the_mark_says(self):
        folder = plain(self.tmp, files=["a.txt"])
        git(folder, "init", "-q")
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "one")
        git(folder, "commit", "-q", "--allow-empty", "-m", "two")
        with open(os.path.join(folder, ".git", worktree.REPO_MARK), "w") as f:   # killed between the commit and the mark's removal
            f.write("x")
        with open(os.path.join(folder, ".git", "config"), "a") as f:
            f.write("[core]\n\trepositoryformatversion = 1\n[extensions]\n\tfromafuturegit = true\n")   # this git cannot read it
        self.assertNotEqual(worktree._git(folder, "rev-parse", "HEAD")[0], 0, "the repository is meant to be unreadable")
        self.assertEqual(worktree.repo_unfinished(folder), "kept")              # not "removed": said, and left as it is
        self.assertTrue(os.path.isdir(os.path.join(folder, ".git", "objects")))
        self.assertFalse(os.path.isfile(os.path.join(folder, ".git", worktree.REPO_MARK)))   # said once: the mark goes
        self.assertIsNone(worktree.repo_unfinished(folder))                     # the next start finds nothing of ours there

    def test_a_warning_on_gits_stderr_is_not_a_refusal_the_return_code_decides(self):
        folder = plain(self.tmp)
        git(folder, "init", "-q")
        with open(os.path.join(folder, ".git", worktree.REPO_MARK), "w") as f:
            f.write("x")
        real = worktree._git

        def fake(cwd, *args, **kw):
            code, out, err = real(cwd, *args, **kw)
            return code, out, "warning: some setting of the owner's config is deprecated\n" + err
        with mock.patch.object(worktree, "_git", fake):
            self.assertEqual(worktree.repo_unfinished(folder), "removed")       # git said plainly: no commit
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))

    def test_a_dot_git_git_cannot_read_is_left_as_it_is(self):
        folder = plain(self.tmp, files=["a.txt"])
        os.makedirs(os.path.join(folder, ".git"))                               # a .git that is no repository (git skips it)
        self.assertEqual(worktree.make_repo(folder), ("broken", None))
        self.assertTrue(os.path.isdir(os.path.join(folder, ".git")))            # not ours to build on or to remove


class Flow(Tmp):
    """The card through the daemon: asked on a number, done on «Yes», a mini-hub afterwards."""

    def setUp(self):
        super().setUp()
        self.h = Hub(os.path.join(self.tmp, "state"), types.SimpleNamespace())
        self.actions = []
        self.h.execute = self.actions.append                                    # the core's actions are run by the test
        self.rec = self.h.record
        self.home = os.path.join(self.tmp, "hub-home")                          # the hub session's own folder
        os.makedirs(self.home)
        self.rec("session.requested", "hub", {"cwd": self.home, "session_id": "s-h", "kind": "hub", **OWNER})
        self.rec("owner.settings", None, {"parallel": 2, "channel": "core"})

    def session(self, folder, name="design"):
        self.rec("session.requested", name, {"cwd": folder, "session_id": f"s-{name}", "role": "agent", **OWNER})
        self.rec("session.started", name, {})
        self.h.check_folders()

    def sess(self, name="design"):
        return self.h.state["sessions"][name]

    def cards(self):
        return [a for s in self.h.state["sessions"].values() for a in s.get("asks") or []
                if (a.get("hubbus") or {}).get("kind") == "repo"]

    def press(self, key):
        self.assertEqual(len(self.cards()), 1, "the number opened no card")
        (card,) = self.cards()
        q = card["input"]["questions"][0]["question"]
        holder = next(n for n, s in self.h.state["sessions"].items() if card in (s.get("asks") or []))
        self.rec("permission.answered", holder, {"request_id": card["request_id"], "behavior": "allow",
                                                 "answers": {q: card["hubbus"]["labels"][key]},
                                                 "channel": "web", "owner": True})

    def settle(self):
        """What the daemon does with the core's actions: the background git, its result, the folder check."""
        for a in [a for a in self.actions if a["do"] == "repo_make"]:
            self.actions.remove(a)
            self.h.repo_make(a)
        for job in list(self.h.repo_jobs):
            job["thread"].join(60)
        self.h.repo_done()
        self.h.check_folders()

    def notices(self):
        return [a for a in self.actions if a["do"] == "owner_notice"]

    def raise_(self, name):
        self.rec("task.run_requested", name, {"task": "do it", "channel": "session", "owner": False,
                                              "sender": "design"})
        if name not in (self.h.state.get("runs") or {}):
            return None
        import time
        until = time.monotonic() + 60                                           # a copy is checked out in the background
        while True:
            self.h.run_tasks()
            if name in self.h.state["sessions"] or name not in (self.h.state.get("runs") or {}) \
                    or time.monotonic() > until:
                return self.h.state["sessions"].get(name)
            job = self.h.preparing.get(name)
            if job:
                job["done"].wait(1)

    def test_yes_makes_the_repository_and_the_executors_get_copies_of_it(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.assertEqual(self.sess()["solo_auto"], "the folder is not git")
        self.assertIsNone(self.raise_("design-a"))                              # solo: no executor now
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.assertEqual(len(self.cards()), 1)
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))          # asked, not done
        self.press("yes")
        self.assertEqual(self.cards(), [])
        self.settle()
        self.assertEqual(git(folder, "rev-list", "--count", "HEAD"), "1")
        self.assertNotIn("solo_auto", self.sess())                              # the next check saw a repository
        self.assertTrue(minihub.want(self.h.state, self.sess()))
        x = self.raise_("design-a")
        self.assertIsNotNone(x)
        self.assertEqual(x["worktree"]["repo"], folder)                         # an ordinary copy of the new repository
        self.assertNotEqual(x["cwd"], folder)
        self.assertIn("task/design-a", git(folder, "branch", "--list"))
        self.assertEqual(self.notices(), [])

    def test_no_leaves_the_folder_as_it_was_and_the_session_alone(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("no")
        self.settle()
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        self.assertEqual(self.sess()["solo_auto"], "the folder is not git")
        self.assertIsNone(self.raise_("design-a"))
        self.rec("session.parallel_set", "design", {"n": 3, **OWNER})           # and the owner can change his mind
        self.press("yes")
        self.settle()
        self.assertTrue(os.path.isdir(os.path.join(folder, ".git")))

    def test_a_folder_inside_a_repository_is_a_mini_hub_with_no_card_and_gets_no_nested_repo(self):
        parent = repo(self.tmp)
        sub = os.path.join(parent, "notes")
        os.makedirs(sub)
        self.session(sub)
        self.assertNotIn("solo_auto", self.sess())                              # git sees the parent: copies of that repo
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.assertEqual(self.cards(), [])
        x = self.raise_("design-a")
        self.assertEqual(x["worktree"]["repo"], parent)
        self.assertFalse(os.path.exists(os.path.join(sub, ".git")))

    def test_a_repository_made_by_the_owner_while_the_card_waits_takes_the_card_back(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.assertEqual(len(self.cards()), 1)
        git(folder, "init", "-q", "-b", "main")
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "mine")
        self.sess()                                                             # (the folder check runs on a timer)
        self.h.folders_at = {}
        self.h.check_folders()
        self.assertEqual(self.cards(), [])
        self.assertNotIn("solo_auto", self.sess())

    def test_a_big_folder_is_refused_and_the_owner_is_told_how_to_do_it_himself(self):
        folder = plain(self.tmp, files=[f"f{i}.txt" for i in range(5)])
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        with mock.patch.object(worktree, "REPO_FILES", 3):
            self.settle()
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        self.assertEqual(self.sess()["solo_auto"], "the folder is not git")
        (note,) = self.notices()
        self.assertIn("too big", note["text"])
        self.assertIn("more than 3 files", note["text"])
        self.assertIn("design stays solo", note["text"])
        self.assertIn("git init", note["text"])

    def test_a_failure_of_git_is_told_with_gits_line_and_the_folder_is_as_it_was(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        real = worktree._git
        line = "fatal: unable to auto-detect email address"

        def fake(cwd, *args, **kw):
            return (128, "", line) if "commit" in args else real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", fake):
            self.settle()
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        (note,) = self.notices()
        self.assertIn(line, note["text"])
        self.assertEqual(self.sess()["solo_auto"], "the folder is not git")
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})           # the owner can try again: a new card
        self.assertEqual(len(self.cards()), 1)

    def test_a_git_that_does_not_answer_is_told_in_the_owners_words(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        real = worktree._git

        def fake(cwd, *args, **kw):
            if "add" in args:   # the command as the core runs it: global settings first, then the folder, then the word
                raise subprocess.TimeoutExpired(["git", "-c", "core.longpaths=true", "-C", "/srv/u/x", *args], 1)
            return real(cwd, *args, **kw)
        with mock.patch.object(worktree, "_git", fake):
            self.settle()
        (note,) = self.notices()
        self.assertIn("design stays solo", note["text"])
        self.assertIn("git add", note["text"])                                  # the action, not "git -c"
        self.assertNotIn("git -c", note["text"])
        self.assertNotIn("/srv/u/x", note["text"])
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))

    def test_a_second_yes_while_the_first_job_runs_is_one_job(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        (a,) = [a for a in self.actions if a["do"] == "repo_make"]
        self.h.repo_make(a)
        self.h.repo_make(a)
        self.assertEqual(len(self.h.repo_jobs), 1)
        self.actions.remove(a)
        self.settle()
        self.assertEqual(git(folder, "rev-list", "--count", "HEAD"), "1")

    def test_the_hubs_own_folders_are_offered_no_card(self):
        sandbox = plain(os.path.join(self.tmp, "state"), "sandbox")            # <state>/sandbox: other people's secret files
        for where, name in ((sandbox, "tool"), (self.home, "homebody"), (self.tmp, "wide")):
            self.session(where, name)                                           # (wide: a folder that holds the state)
            self.rec("session.parallel_set", name, {"n": 2, **OWNER})
            self.assertEqual(self.cards(), [], where)
            self.assertTrue(self.sess(name)["hub_folder"], where)
            self.assertFalse(os.path.exists(os.path.join(where, ".git")), where)
        self.assertIsNone(self.raise_("tool-a"))                                # and solo, as before

    def test_a_yes_that_arrives_when_the_folder_is_the_hubs_makes_nothing_and_says_so(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        self.h.state_dir = self.tmp                                             # (the card was asked before the hub knew)
        self.settle()
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        (note,) = self.notices()
        self.assertIn("belongs to the hub itself", note["text"])
        self.assertIn("design stays solo", note["text"])

    def test_a_folder_with_another_repository_inside_is_refused_with_the_path_and_a_way_out(self):
        folder = plain(self.tmp)
        inner = os.path.join(folder, "vendor", "lib")
        os.makedirs(inner)
        git(inner, "init", "-q")
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        self.settle()
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        (note,) = self.notices()
        self.assertIn("vendor/lib/.git", note["text"])
        self.assertIn("make the repository yourself", note["text"])

    def test_a_number_set_before_the_first_check_of_the_folder_asks_at_the_check(self):
        folder = plain(self.tmp)
        self.rec("session.requested", "design", {"cwd": folder, "session_id": "s-design", "role": "agent", **OWNER})
        self.rec("session.started", "design", {})
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})           # the daemon has not looked at the folder yet
        self.assertEqual(self.cards(), [])
        self.h.check_folders()
        self.assertEqual(len(self.cards()), 1)
        self.press("yes")
        self.settle()
        self.assertEqual(git(folder, "rev-list", "--count", "HEAD"), "1")

    def test_a_repository_the_hub_was_making_when_it_stopped_is_taken_and_the_owner_told(self):
        folder = plain(self.tmp)
        git(folder, "init", "-q")                                               # a hub killed in the middle of `git add` leaves this
        with open(os.path.join(folder, ".git", "hub-making"), "w") as f:
            f.write("x")
        self.session(folder)                                                    # the first check of the hub that starts now
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        (note,) = self.notices()
        self.assertIn("stopped before the first commit", note["text"])
        self.assertIn("design stays solo", note["text"])
        self.assertEqual(self.sess()["solo_auto"], "the folder is not git")     # at once, not "the repo has no commits"
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})           # and the number asks again
        self.assertEqual(len(self.cards()), 1)

    def hold(self, how=("error", "boom")):
        """A make_repo that stops half way (a .git with no commit, as git leaves it) until the test lets it go: -> (the
        patch, a function that lets it go)."""
        started, go = threading.Event(), threading.Event()
        real = worktree.make_repo

        def slow(cwd, **kw):
            git(cwd, "init", "-q")
            with open(os.path.join(cwd, ".git", worktree.REPO_MARK), "w") as f:
                f.write("x")
            started.set()
            go.wait(60)
            platforms.current.rmtree(os.path.join(cwd, ".git"))
            return how
        self.addCleanup(go.set)
        return mock.patch.object(worktree, "make_repo", slow), started, go, real

    def test_a_failed_yes_does_not_bring_the_card_back_when_the_folder_is_looked_at_while_git_works(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        patch, started, go, _ = self.hold()
        with patch:
            (a,) = [a for a in self.actions if a["do"] == "repo_make"]
            self.actions.remove(a)
            self.h.repo_make(a)
            self.assertTrue(started.wait(60))
            self.h.folders_at = {}                                              # the timer fires: the folder has a .git, no commit
            self.h.check_folders()
            go.set()
            for job in list(self.h.repo_jobs):
                job["thread"].join(60)
            self.h.repo_done()
            self.h.check_folders()
        self.assertEqual(len(self.notices()), 1)                                # it failed, the owner is told
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        self.assertEqual(self.cards(), [], "the card came back by itself, against «set the number again»")
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})           # only the owner's number asks again
        self.assertEqual(len(self.cards()), 1)

    def test_a_repository_without_commits_turning_back_into_no_repository_is_not_a_new_reason_to_ask(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        self.rec("session.folder", "design", {"channel": "core", "git": "empty"})   # a check that came while git worked
        self.rec("session.folder", "design", {"channel": "core", "git": "none"})    # the work failed: not git again
        self.assertEqual(self.cards(), [])
        self.rec("session.folder", "design", {"channel": "core", "git": "gone"})    # the folder went and came back: it is news
        self.rec("session.folder", "design", {"channel": "core", "git": "none"})
        self.assertEqual(len(self.cards()), 1)

    def test_a_stop_in_the_middle_does_not_ask_again_after_the_restart_either(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        git(folder, "init", "-q")                                               # the hub stopped half way; a check saw this
        with open(os.path.join(folder, ".git", worktree.REPO_MARK), "w") as f:
            f.write("x")
        self.h.folders_at = {}
        self.rec("session.folder", "design", {"channel": "core", "git": "empty"})
        self.h.repo_swept = False                                               # the hub that starts now
        self.h.check_folders()
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        self.assertEqual(len(self.notices()), 1)
        self.assertEqual(self.cards(), [], "the card came back by itself after the restart")

    def test_the_sweep_leaves_a_repository_git_cannot_read_and_says_so(self):
        folder = plain(self.tmp, files=["a.txt"])
        git(folder, "init", "-q")
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "one")
        with open(os.path.join(folder, ".git", worktree.REPO_MARK), "w") as f:
            f.write("x")
        with open(os.path.join(folder, ".git", "config"), "a") as f:
            f.write("[core]\n\trepositoryformatversion = 1\n[extensions]\n\tfromafuturegit = true\n")
        self.session(folder)                                                    # the first check of the hub that starts now
        self.assertTrue(os.path.isdir(os.path.join(folder, ".git", "objects")), "the history went")
        (note,) = self.notices()
        self.assertIn("git cannot read", note["text"])

    def test_an_unreadable_repository_is_told_once_not_at_every_start_and_in_the_owners_language(self):
        from core import i18n
        folder = plain(self.tmp, files=["a.txt"])
        git(folder, "init", "-q")
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "one")
        with open(os.path.join(folder, ".git", worktree.REPO_MARK), "w") as f:
            f.write("x")
        with open(os.path.join(folder, ".git", "config"), "a") as f:
            f.write("[core]\n\trepositoryformatversion = 1\n[extensions]\n\tfromafuturegit = true\n")
        with mock.patch.dict(os.environ, {"HUB_LANG": "ru"}):
            self.session(folder)
        (note,) = self.notices()
        self.assertIn(i18n.tr("ru", "core.minihub.repo_broken"), note["text"])
        self.assertNotIn(i18n.tr("en", "core.minihub.repo_broken"), note["text"])
        self.h.repo_swept = False                                               # the hub starts again, and again
        self.h.folders_at = {}
        self.h.check_folders()
        self.assertEqual(len(self.notices()), 1, "the same notice came again at the next start")

    def test_the_sweep_comes_back_to_a_folder_it_had_to_skip(self):
        folder = plain(self.tmp)
        git(folder, "init", "-q")                                               # what the hub that stopped left in the middle
        with open(os.path.join(folder, ".git", worktree.REPO_MARK), "w") as f:
            f.write("x")
        alive = types.SimpleNamespace(is_alive=lambda: True)
        self.h.repo_jobs.append({"name": "design", "cwd": folder, "of": 1, "result": None, "thread": alive})
        self.session(folder)                                                    # the first tick: a job is at work there
        self.assertTrue(os.path.isdir(os.path.join(folder, ".git")))
        self.h.repo_jobs.clear()                                                # the job is over
        self.h.check_folders()
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")), "the half-made .git stayed for good")
        (note,) = self.notices()
        self.assertIn("stopped before the first commit", note["text"])

    def test_a_repository_the_owner_removes_after_he_said_no_is_a_new_question(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("no")
        git(folder, "init", "-q")                                               # he starts a repository of his own, no commit yet
        self.h.folders_at = {}
        self.h.check_folders()
        self.assertEqual(self.sess()["solo_auto"], "the repo has no commits")
        platforms.current.rmtree(os.path.join(folder, ".git"))                  # and removes the .git again
        self.h.folders_at = {}
        self.h.check_folders()
        self.assertEqual(len(self.cards()), 1)

    def test_the_sweep_waits_for_a_job_that_is_making_a_repository(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("yes")
        patch, started, go, _ = self.hold(("made", None))
        with patch:
            (a,) = [a for a in self.actions if a["do"] == "repo_make"]
            self.actions.remove(a)
            self.h.repo_make(a)
            self.assertTrue(started.wait(60))
            self.h.repo_swept = False                                           # the first tick of a hub that has just started
            self.h.check_folders()
            self.assertTrue(os.path.isfile(os.path.join(folder, ".git", worktree.REPO_MARK)),
                            "the sweep took the repository a job was making")
            go.set()
            for job in list(self.h.repo_jobs):
                job["thread"].join(60)
        self.assertEqual(self.notices(), [])

    def test_a_session_that_moves_to_another_folder_that_is_not_git_gets_the_card_for_it(self):
        folder, other = plain(self.tmp), plain(self.tmp, "other")
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.press("no")
        self.rec("session.cwd_set", "design", {"cwd": other, **OWNER})
        self.assertEqual(self.sess().get("solo_auto"), "the folder is not checked yet")   # nothing is known of the new one
        self.h.check_folders()
        (card,) = self.cards()
        self.assertIn(other, card["input"]["questions"][0]["question"])

    def test_a_session_that_moved_is_solo_until_its_new_folder_is_checked(self):
        folder, other = repo(self.tmp), plain(self.tmp, "other")
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        self.assertIsNotNone(self.raise_("design-a"))                           # a mini-hub in the repository it was in
        self.rec("session.cwd_set", "design", {"cwd": other, **OWNER})
        self.assertIsNone(self.raise_("design-b"), "an executor was raised into a folder nobody has looked at yet")
        self.assertIn("not checked yet", minihub.alone(self.h.state, self.sess()))   # the refusal says why, in words that are true
        self.h.check_folders()                                                # the daemon looks: not git, and a number is set
        self.assertEqual(len(self.cards()), 1)
        self.assertEqual(self.sess()["solo_auto"], "the folder is not git")

    def test_the_card_does_not_name_a_dozen_patterns_and_says_what_stays_out_in_words(self):
        folder = plain(self.tmp)
        self.session(folder)
        self.rec("session.parallel_set", "design", {"n": 2, **OWNER})
        (card,) = self.cards()
        yes = card["input"]["questions"][0]["options"][0]["description"]
        self.assertIn("node_modules", yes)
        self.assertIn(".env", yes)
        for jargon in ("__pycache__", "*.pem", "_ed25519", ".DS_Store", "settings.local"):
            self.assertNotIn(jargon, yes)
        self.assertNotIn("`", yes)                                              # a pattern in code marks would be drawn as one

    def test_two_yes_for_two_sessions_in_one_folder_make_one_repository_one_after_the_other(self):
        folder = plain(self.tmp)
        self.session(folder, "design")
        self.session(folder, "helper")
        for name in ("design", "helper"):
            self.rec("session.parallel_set", name, {"n": 2, **OWNER})
        cards = self.cards()
        self.assertEqual(len(cards), 2)
        for card in cards:
            holder = next(n for n, s in self.h.state["sessions"].items() if card in (s.get("asks") or []))
            self.rec("permission.answered", holder, {"request_id": card["request_id"], "behavior": "allow",
                                                     "answers": {card["input"]["questions"][0]["question"]:
                                                                 card["hubbus"]["labels"]["yes"]},
                                                     "channel": "web", "owner": True})
        real, held = worktree.make_repo, []

        def watching(cwd, **kw):
            lock = getattr(self.h, "repo_lock", None)                           # each job runs holding the daemon's one lock
            held.append(bool(lock and lock.locked()))
            return real(cwd, **kw)
        with mock.patch.object(worktree, "make_repo", watching):
            self.settle()
        self.assertEqual(held, [True, True])
        self.assertEqual(git(folder, "rev-list", "--count", "HEAD"), "1")       # the second found the first one's repository
        self.assertEqual(self.notices(), [])
        for name in ("design", "helper"):
            self.assertNotIn("solo_auto", self.sess(name))


class Cli(unittest.TestCase):
    """`hub session parallel` for a session the card is not for says why, in words that are true."""

    def say(self, sess):
        import contextlib
        import io
        from tests import cliprobe
        with tempfile.TemporaryDirectory(prefix="repocard-cli-") as state, mock.patch.dict(os.environ):
            hub = cliprobe.load(state)
            hub.ME = None
            hub.current = lambda: {"sessions": {"design": {"name": "design", "role": "agent", "state": "asleep",
                                                           "cwd": "/srv/u/design", "solo_auto": "the folder is not git", **sess}}}
            hub.put = lambda *a, **k: 7
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                hub.main(["session", "parallel", "design", "2"])
            return out.getvalue()

    def test_the_hubs_own_folder_is_not_promised_a_card(self):
        said = self.say({"hub_folder": True})
        self.assertNotIn("card", said)
        self.assertIn("belongs to the hub", said)
        self.assertIn("still works by itself", said)

    def test_another_folder_that_is_not_git_is_promised_the_card(self):
        self.assertIn("card", self.say({}))


class Catalogs(unittest.TestCase):
    def test_a_line_of_a_catalog_keeps_the_catalogs_form(self):
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "i18n")
        for name in sorted(os.listdir(root)):
            if not name.endswith(".json") or name in ("glossary.json", "pending.json", "stage.json", "sync.json"):
                continue
            with open(os.path.join(root, name), encoding="utf-8") as f:
                for line in f:
                    if line.startswith(' "core.minihub.repo_'):
                        self.assertRegex(line, r'^ "[^"]+": ', f"{name}: {line.strip()[:60]}")


class Telegram(unittest.TestCase):
    """The card reaches the owner's Telegram: by the number of the fact that opened it."""

    def test_the_bot_takes_the_repo_card_of_the_fact_that_opened_it(self):
        form = {"questions": [{"question": "Q", "header": "H", "multiSelect": False, "options": [{"label": "Yes"}]}]}
        st = {"sessions": {"hub": {"asks": [{"id": "q5", "request_id": "repo:design:5", "input": form,
                                             "hubbus": {"kind": "repo", "session": "design"}}]},
                           "design": {"asks": []}}}
        got = tg.Bot.repo_card(st, {"seq": 5})
        self.assertEqual(got[0], "hub")
        self.assertEqual((got[1]["request_id"], got[1]["input"], got[1]["interactive"]), ("repo:design:5", form, True))
        self.assertIsNone(tg.Bot.repo_card(st, {"seq": 6}))                     # another fact: no card
        st["sessions"]["hub"]["asks"][0]["hubbus"]["kind"] = "out"
        self.assertIsNone(tg.Bot.repo_card(st, {"seq": 5}))                     # a card of the bus is not this one


if __name__ == "__main__":
    unittest.main()
