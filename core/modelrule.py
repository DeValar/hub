"""Executor model and effort by kind of work (owner decision 2026-10-13: sessions name the kind, the model comes from settings).
A session that brings up an executor names only the kind — `--work normal|risky`; the model/effort pair is taken by the core from
`executors.<kind>` in hub.json (Settings → Main → Advanced → Executors). Empty — the flag is not passed, and claude uses the model of
its endpoint (for people with custom models behind their own address the opus alias may not be found). A session without --work is
refused with the rule (agent-dev run 2026-10-13: without a refusal, whoever did not read the help never learns the rule)."""
import os
import re
import time

from core import catalog, engines
from core.catalog import EFFORTS

MODELS = list(catalog.MODELS)
MODEL_ID = engines.MODEL_ID   # a Codex model name (also core/codexcli: model/list)
# kind, how it is labelled, when it applies; risky goes first and with "even a precise edit" (a point edit of a live
# session's permissions used to be counted as simple work). A reader gets them through the catalog (rule: risky_when)
LABELS = [
    ("risky", "risky work", "prod, money, clients, access, deleting data, architecture, editing instructions, "
                            "a non-obvious bug, long autonomous work, even an exact edit in them"),
    ("normal", "everything else", "the hub and the sessions' rules are checked on Opus with effort medium"),
]


def codex_only(cfg):
    """Codex (experimental): the hub is entirely on Codex (hub.json "host": "codex") — executor pairs are
    Codex ones: a model is codex/<model> or empty (the hub's Codex model, "codex.model"); Claude names do not apply.
    core/engines.only."""
    return engines.only(cfg, engines.CODEX)


def level_ok(effort):
    """A level of an executor pair in hub.json: a word of the levels' scale (core/modellist.ORDER) or one a listed model
    of either engine takes (modellist.known_levels) — a typo there (a hand edit) leaves the kind's level, not the
    engine's default (spec d3193556)."""
    from core import modellist, runtime
    if effort in modellist.ORDER:
        return True
    try:
        state = runtime.state_dir()
    except Exception:
        state = None
    return bool(state) and effort in modellist.known_levels(state)


def model_ok(model, cfg, engine=None):
    """Whether a pair may name this model on this hub (empty too: no model given) — core/engines.model_engine for a
    pair; engine: the pair of that engine's executors (spec d3155086 §5.1) — a model of another engine is not its own."""
    if model == "":
        return True
    named = engines.model_engine(model, engines.enabled(cfg)[1], pairs=True)
    return named is not None and (engine is None or named == engine)


def legacy_engine(cfg):
    """The engine the pairs without an engine (`executors.<kind>`, written before a hub had two engines) are for: a hub
    entirely on Codex — Codex, otherwise Claude (spec d3155086 §5.1)."""
    return engines.CODEX if codex_only(cfg) else engines.CLAUDE


def _setting(cfg, key, engine=None):
    """The owner's {model, effort} for a kind of work (normal, risky, economy) of one engine's executors: the pair
    without an engine when it is that engine's (legacy_engine: the page writes it there until it knows engines — its
    latest word), else `executors.<engine>.<key>`; {} — none."""
    every = (cfg or {}).get("executors")
    if not isinstance(every, dict):
        return {}
    engine = engine or legacy_engine(cfg)
    got = every.get(key) if engine == legacy_engine(cfg) else None
    if not isinstance(got, dict):
        mine = every.get(engine)
        got = mine.get(key) if isinstance(mine, dict) else None
    return got if isinstance(got, dict) else {}


def moved_under_engine(cfg):
    """hub.json the first time it gets "engines" (hub engines, the page): the pairs without an engine go under the engine
    they were written for (`executors.normal` -> `executors.claude.normal` on a Claude hub), so a later change of the
    main engine does not hand them to another one (spec d3155086 §5.1). A hub that has "engines" already — as it is."""
    every = (cfg or {}).get("executors")
    if "engines" in (cfg or {}) or not isinstance(every, dict):
        return cfg
    kinds = {k: every[k] for k in ("normal", "risky", "economy") if isinstance(every.get(k), dict)}
    if not kinds:
        return cfg
    engine = legacy_engine(cfg)
    own = every.get(engine) if isinstance(every.get(engine), dict) else {}
    rest = {k: v for k, v in every.items() if k not in kinds}
    return {**cfg, "executors": {**rest, engine: {**kinds, **own}}}


def codex_listed(state_dir=None, fresh=False):
    """The ids of the hub's Codex models in Codex's order (model/list as core/codexcli keeps it for the page); [] — not
    read yet. fresh: also whether the list is younger than a codex update may make it (codexcli.MODELS_MAX_AGE)."""
    from core import codexcli
    if state_dir is None:
        from core.daemon import default_state_dir
        state_dir = default_state_dir()
    listed, ts = codexcli.models(state_dir)
    ids = [m["id"] for m in listed or []]
    return (ids, bool(ts) and time.time() - ts < codexcli.MODELS_MAX_AGE) if fresh else ids


# the Codex family for risky work, as opus is on Claude: model/list calls Astra "Frontier intelligence for the most
# demanding work", Sol (Codex's default) the workhorse; not its smaller variants
DEEP, SMALL = "astra", {"mini", "nano", "lite", "small"}


def deep(ids):
    """The first listed model of the DEEP family, or None."""
    return next((i for i in ids if DEEP in (w := set(i.lower().split("-"))) and not w & SMALL), None)


# words of a model id that name no model by themselves: its engine, its vendor, its family (gpt-9-astra is named by astra)
GENERIC = {"codex", "gpt", "chatgpt", "openai", "claude", "anthropic", "model", "latest", "preview"}
# the owner's own letters (Cyrillic) in Latin ones, by code point: a model's name typed in them, declined (opuse, astre);
# its kha (0x445) as h, for haiku. ks becomes x below (maks — max)
LATIN = {0x430 + i: v for i, v in enumerate(["a", "b", "v", "g", "d", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o",
                                              "p", "r", "s", "t", "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "",
                                              "e", "yu", "ya"])}
LATIN[0x451] = "e"


# level words: a model id may carry one (codex-max), it names a level, not the model
LEVELS = {"none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra"}
# levels that are also everyday words ("high priority", "max three reviewers"): named only next to the model or to a
# word about the level; another level (xhigh, ultra) — anywhere in his words
COMMON = {"none", "minimal", "low", "medium", "high", "max"}
# case endings of the owner's language in Latin letters (astra — astre, astroi; opus — opuse, opusom)
ENDINGS = ("", "a", "e", "i", "o", "u", "y", "om", "oi", "ei", "ov", "ami", "ah")
NEAR = 2   # the level within this many words after the model's name (opus max, opus with max), or right before it


def _flat(text):
    """Text for naming: lower case, Latin letters, ks as x."""
    return str(text or "").lower().translate(LATIN).replace("ks", "x")


def _words(text):
    """The words of a text for naming: letters apart from numbers, a number with its dots (opus 4.1, gpt-6.2)."""
    return re.findall(r"[a-z]+|\d+(?:\.\d+)*", _flat(text))


def _is(word, token):
    """word is token, or token of 4+ letters with a case ending (opus — opuse; a final vowel of 5+ letters gives way:
    astra — astre); a short one only as it is (sol is not solo)."""
    if word == token or len(token) < 4:
        return word == token
    stem = token[:-1] if len(token) >= 5 and token[-1] in "aeiouy" else token
    return any(word == stem + e for e in ENDINGS)


def _version_ok(words, i, versions):
    """No other version written with the name: «opus 4.1» does not name claude-opus-5-5. His version is the number
    right after the name, or right before it after a family word (gpt 6.2 astra) — not a count («2 opus executors»).
    versions — the id's numbers ([] — an alias, any version); his number fits when it is the start of one of them (5
    for 5.5)."""
    near = words[i + 1:i + 2] + (words[i - 1:i] if i >= 2 and words[i - 2] in GENERIC else [])
    return not versions or all(any(v.split(".")[:len(n.split("."))] == n.split(".") for v in versions)
                               for n in near if n[0].isdigit())


def _model_at(words, model):
    """Where in his words the model is named: the positions of each distinct word of its id (3+ letters, not GENERIC,
    not a level), with no other version next to it — [] if one of them is missing; an id of only generic words, levels
    and numbers (gpt-9, codex-max) — the id as written in his words (the position of its last word)."""
    bare = _flat(str(model).split("/", 1)[-1])
    tokens = [t for t in re.findall(r"[a-z]+", bare) if len(t) >= 3 and t not in GENERIC and t not in LEVELS]
    versions = [re.sub(r"-", ".", v) for v in re.findall(r"\d+(?:[.-]\d+)*", bare)]
    if not tokens:
        id_words = _words(bare)
        return [i + len(id_words) - 1 for i in range(len(words)) if id_words and words[i:i + len(id_words)] == id_words]
    found = {t: [i for i, w in enumerate(words) if _is(w, t) and _version_ok(words, i, versions)] for t in tokens}
    return [] if not all(found.values()) else sorted(i for at in found.values() for i in at)


def _level_named(words, effort, at):
    """The level is named: its word (max — maximum, maximal too), next to the model's name (at), or after a word about
    the level, before or after it (effort, level, reasoning; in the owner's language usilie, uroven); a level other than an everyday word —
    anywhere."""
    level = _words(effort)
    if not level:
        return False
    hits = [i for i in range(len(words)) if words[i:i + len(level)] == level
            or level == ["max"] and (words[i] in ("maximum", "maximal") or words[i].startswith("maximal"))]
    about = lambda w: w in ("effort", "level", "reasoning", "thinking") or w.startswith(("usili", "urov"))  # noqa: E731
    return any("".join(level) not in COMMON or any(0 < i - j <= NEAR or i == j - 1 for j in at)
               or any(about(w) for w in words[max(0, i - 2):i] + words[i + len(level):i + len(level) + 2])
               for i in hits)


def unnamed(text, model=None, effort=None):
    """What of an explicit executor pair the owner's words do not name: [] — both named (or not given), else "model",
    "effort". `hub task run … --model M --effort E --for mN` from a session (owner 08.12: raise it at once on the model
    he named): his message must name what the session typed, so the pair is his choice, not the session's."""
    words = _words(text)
    at = _model_at(words, model) if model else []
    out = ["model"] if model and not at else []
    if effort and not _level_named(words, effort, at):
        out.append("effort")
    return out


def _reread(state_dir, ids):
    """A model missing from a list young by age (codex_name): when the program changed after the list was read (a
    codex update; the standalone install moves its `current` link, so the real file behind it), the list may predate
    the model — it is read anew now, as the page does -> (ids, fresh). Only the program: the list's age and the
    sign-in's token refreshes (modellist.stale's other reasons) would start Codex for every typo. When it changed is
    the later of its mtime and ctime: an unpacked release keeps its build time as mtime (and npm its fixed 1985 one),
    the install shows in ctime. The program older — the list as it was; a reading that failed or came back empty — the
    list counts as old (the host refuses what Codex lacks), and that program is not read again (REREAD's stamp): a
    hanging app-server would hold every command."""
    from core import codexcli
    from hosts.codex import codex_bin
    if state_dir is None:
        from core.daemon import default_state_dir
        state_dir = default_state_dir()
    exe, ts = codex_bin(state_dir), codexcli.models(state_dir)[1]
    try:
        st = os.stat(os.path.realpath(exe))
        stamp = max(st.st_mtime, st.st_ctime)
    except OSError:
        stamp = None
    if not (os.path.isabs(exe) and ts and stamp and stamp > ts):   # no program where it is looked for, no list
        return ids, True
    mark = os.path.join(state_dir, REREAD)
    try:
        with open(mark, encoding="utf-8") as f:
            if f.read().strip() == repr(stamp):   # this program's reading failed already
                return ids, False
    except OSError:
        pass
    try:
        got = codexcli.fetch_models(state_dir)
    except Exception:   # noqa: BLE001 — no program, a broken install, a silent app-server: the command still answers
        got = []
    if got:
        return [m["id"] for m in got], True
    try:
        with open(mark, "w", encoding="utf-8") as f:
            f.write(repr(stamp))
    except OSError:
        pass
    return ids, False


REREAD = "codex-models.reread"   # in the state folder: the stamp of the program whose list a command failed to read


def codex_name(model, cfg, state_dir=None, host=None):
    """`hub session model`, `--model` on a hub with the Codex host -> (the model for the core, None) or (None, refusal).
    The host takes only codex/<id>: a bare id of a listed model gets the prefix (the help used to name only Claude's
    models, and a session that typed the bare id was refused). On a hub entirely on Codex a Claude name is refused too,
    the list read or not: the host would silently run the hub's model. codex/<id> not in a list older than
    codexcli.MODELS_MAX_AGE goes as typed (a codex update may have brought the model), and a bare one gets the prefix;
    a younger list the program changed after is read anew first (_reread); a malformed one never. Until model/list is
    read — a bare id as typed, the core checks the form. A Claude hub — as typed. host: whether the hub has the Codex
    host (the core's mark codex.host; None — by hub.json and HUB_CODEX)."""
    cfg = cfg or {}
    if not (catalog.codex_host(cfg) if host is None else host) or model in ("", "default"):
        return model, None
    own = (cfg.get("codex") or {}).get("model") if isinstance(cfg.get("codex"), dict) else None
    bare = model[len("codex/"):] if model.startswith("codex/") else model
    ids, fresh = codex_listed(state_dir, fresh=True)
    if fresh and bare not in ids and bare != own and MODEL_ID.match(bare) and \
            not catalog.known_model(bare):   # a Claude name (codex/opus too) is never on Codex's list
        ids, fresh = _reread(state_dir, ids)
    ids += [own] if isinstance(own, str) and MODEL_ID.match(own) and own not in ids else []
    if bare in ids:
        return f"codex/{bare}", None
    claude = catalog.known_model(model) and not model.startswith("codex/")
    if claude and not codex_only(cfg):   # Claude's sessions next to Codex's (HUB_CODEX=1)
        return model, None
    formed = bool(MODEL_ID.match(bare))
    if not claude and formed and ids and not fresh:   # the list may predate the model: the host refuses what Codex lacks
        return f"codex/{bare}", None
    if not claude and not ids and (formed or not model.startswith("codex/")):   # nothing to compare with: the core decides
        return model, None
    from core import i18n
    examples = ", ".join([f"codex/{i}" for i in ids[:3]] or ["codex/<id>"])
    examples += "" if codex_only(cfg) else f" (Claude: {', '.join(catalog.MODELS)})"
    return None, i18n.t("cli.model.codex_unknown", model=model, examples=examples)


def DEFAULTS(cfg=None, ids=None, engine=None):   # noqa: N802 — read on every access: the hub environment may change
    """Default pairs: own endpoint (ANTHROPIC_BASE_URL, except the account gateway into the API) or model (ANTHROPIC_MODEL) — empty, otherwise normal sonnet/high, risky opus/medium
    (owner decision 2026-10-13). The environment is the same as that of the sessions' claude: its own plus the Claude Code settings env (catalog.user_env) —
    otherwise the page and the owner's terminal would compute by one, and the sessions by another (review 2026-10-13).
    A hub entirely on Codex: normal — the hub's Codex model with medium; risky — high on the deep family of its
    model/list (ids, read when not given), as opus on Claude: the hub's model is Codex's workhorse by default, and
    risky work got it too (18.11); none listed — the hub's model. engine: the pairs of that engine's executors (a hub
    with two engines, spec d3155086 §5.1); none — the engine of the pairs without one (legacy_engine)."""
    if (engine or legacy_engine(cfg)) == engines.CODEX:
        top = deep(codex_listed() if ids is None else ids)
        return {"normal": ("", "medium"), "risky": (f"codex/{top}" if top else "", "high")}
    env = {**os.environ, **catalog.user_env()}
    own = env.get("ANTHROPIC_BASE_URL") and not _gateway_to_api(env)
    if own or env.get("ANTHROPIC_MODEL"):   # the person's own model — leave it alone
        return {"normal": ("", ""), "risky": ("", "")}
    return {"normal": ("sonnet", "high"), "risky": ("opus", "medium")}


def own_endpoint(env):
    """The environment has an own ANTHROPIC_BASE_URL: not the hub's account gateway into the API — the test DEFAULTS
    makes inline (core/catalog.own_provider for the core's own model calls)."""
    return bool(env.get("ANTHROPIC_BASE_URL")) and not _gateway_to_api(env)


def _gateway_to_api(env):
    """ANTHROPIC_BASE_URL is the hub's account gateway (built-in or from a login module: the session environment is one,
    core/profiles through), and it sends to the Anthropic API: this is not the person's own endpoint (23.10: normal
    executors from sessions on the gateway went to the session's model). Recognised by the mark that through sets along
    with the address; an address from Claude Code settings that overrode the gateway address is the person's own."""
    from core import profiles
    on = (env.get("ANTHROPIC_BASE_URL") == os.environ.get("ANTHROPIC_BASE_URL") and
          profiles.SECRET_HEADER in os.environ.get("ANTHROPIC_CUSTOM_HEADERS", ""))
    return on and os.environ.get(profiles.UPSTREAM_ENV, "").rstrip("/") == profiles.UPSTREAM


def pair(work, cfg, engine=None):
    """(model, effort) for a kind of work: as set in settings (empty is also an answer: do not pass), otherwise the
    default; engine — of that engine's executors (none: legacy_engine)."""
    own = _setting(cfg, work, engine)
    model, effort = DEFAULTS(cfg, engine=engine)[work]
    if "model" in own and model_ok(own["model"], cfg, engine):   # and the full claude-… id
        model = own["model"]
    if "effort" in own and (level_ok(own["effort"]) or own["effort"] == ""):
        effort = own["effort"]
    return model, effort


def any_pairs(cfg):
    """Whether any agent has its own pair (`executors.agents` holds anything): without it nothing below is looked up."""
    every = (cfg or {}).get("executors")
    held = every.get("agents") if isinstance(every, dict) else None
    return bool(held) and isinstance(held, dict)


def own(raiser, cfg):
    """The pair of the executors of one agent: `executors.agents.<agent>` in hub.json, e.g. {"model": "opus", "effort":
    "high"}. It outranks the kind of work (an agent whose executors should always run on one pair). None: not set."""
    every = (cfg or {}).get("executors")
    agents = every.get("agents") if isinstance(every, dict) else None
    mine = agents.get(raiser) if isinstance(agents, dict) and raiser else None
    if not isinstance(mine, dict):
        return None
    model, effort = mine.get("model") or "", mine.get("effort") or ""
    model = model if model_ok(model, cfg) else ""
    effort = effort if level_ok(effort) else ""
    return {**({"model": model} if model else {}), **({"effort": effort} if effort else {})} or None


def agent_of(st, name):
    """Whose executors the session `name` raises with hub task run — the key of own(): the session itself, or, when it
    is an executor (role executor without a backlog), the lead on top of its chain (raised_by up to an agent, a
    direction or the hub). The owner (name None) and an executor the owner raised are the hub's. A chain that breaks (a
    raiser gone or removed) or loops stops at `name` itself."""
    from core import minihub   # lazily: the pair rules do not pull the mini-hub module in for everyone who imports them
    sessions = (st or {}).get("sessions") or {}
    hub = next((n for n, x in sessions.items()   # as reducer._hub
                if x.get("kind") == "hub" and x.get("state") not in ("closed", "failed")), None)
    if not name:
        return hub
    seen, at = {name}, name
    while True:
        sess = sessions.get(at)
        if not minihub.runner(sess):
            return at
        up = sess.get("raised_by")
        if not up:
            return hub or name
        if up in seen or (sessions.get(up) or {}).get("state", "removed") == "removed":
            return name
        seen.add(up)
        at = up


def _rank(model, effort):
    """Price of a pair for comparison: model family, then effort; empty (endpoint model, Claude Code effort) — the most expensive."""
    m = str(model or "")
    family = next((i for i, f in enumerate(("haiku", "sonnet", "opus", "fable")) if f in m), 9)
    return family, EFFORTS.index(effort) if effort in EFFORTS else len(EFFORTS)


def economy(cfg, mine=None, engine=None):
    """Limit-saving pair for `--work normal` (spec "mini-hub", §4; owner decision 2026-10-15) — {model, effort} or
    None: no downgrade. From "Settings → Main → Advanced → Executors" (executors.economy), sonnet/medium by default; own endpoint
    or model — empty (the sonnet alias may not exist there), only the queue. If the normal pair is already no more expensive, it stays.
    mine is the agent's own pair (own()): what it sets is the agent's choice and is not lowered, the rest is. engine —
    of that engine's executors (none: legacy_engine)."""
    own = _setting(cfg, "economy", engine)
    model, effort = ECONOMY(cfg, engine)
    if "model" in own and model_ok(own["model"], cfg, engine):
        model = own["model"]
    if "effort" in own and (level_ok(own["effort"]) or own["effort"] == ""):
        effort = own["effort"]
    if not (model or effort) or _rank(model, effort) >= _rank(*pair("normal", cfg, engine)):
        return None
    mine = mine or {}
    return {**({"model": model} if model and "model" not in mine else {}),
            **({"effort": effort} if effort and "effort" not in mine else {})} or None


def ECONOMY(cfg=None, engine=None):   # noqa: N802 — like DEFAULTS: the hub environment may change
    """Default saving pair: own endpoint or model — empty (no downgrade), otherwise sonnet/medium. Codex's executors
    (a hub entirely on Codex, or engine codex) — empty: only what "Settings" name (the Claude pair does not apply)."""
    codex = (engine or legacy_engine(cfg)) == engines.CODEX
    return ("", "") if codex or DEFAULTS(engine=engines.CLAUDE)["normal"] == ("", "") else ("sonnet", "medium")


def pin(work, cfg, mine=None, task=None, engine=None):
    """`--work` → the executor's model and effort (empty is not passed); an unknown kind — None. mine is the raiser's
    own pair (own()): what it sets replaces the kind's, and what it lacks (or has wrong) stays from the kind. Without
    --work the base is the pair the task already has (task: a risky task keeps its opus), else the kind the task has
    (its pair may be empty), `normal` if it has none."""
    if work is not None and work not in ("normal", "risky"):
        return None   # a typo is refused for an agent with its own pair too
    named = work is None and any((task or {}).get(k) for k in ("model", "effort"))
    had = (task or {}).get("work")
    had = had if had in ("normal", "risky") else None   # the kind a task was raised with, when --work is not given
    if work is None and not mine and (named or not had):
        return {} if named else None   # the task already names its pair: nothing to add; no pair and no kind: refused
    model, effort = ((task or {}).get("model") or "", (task or {}).get("effort") or "") if named else \
        pair(work or had or "normal", cfg, engine)
    model, effort = (mine or {}).get("model", model), (mine or {}).get("effort", effort)
    return {**({"model": model} if model else {}), **({"effort": effort} if effort else {})}


def rule(cfg, width=118, engine=None):
    """The rule as one paragraph wrapped by words; risky goes first. In the reader's language (`hub task run` help and
    refusal: a session's process reads English, the owner's terminal his language). engine — the pairs of the
    executors this reader raises (its own engine)."""
    from core import i18n

    def show(work):
        return ", ".join(x for x in pair(work, cfg, engine) if x) or i18n.t("core.modelrule.same")
    text = i18n.t("core.modelrule.rule", risky=i18n.t("core.modelrule.risky_when"), risky_pair=show("risky"),
                  normal_pair=show("normal"))
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = ""
        line = f"{line} {word}" if line else word
    return "\n".join(lines + [line])
