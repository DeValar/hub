// Voice control of the page (spec d4041261): the person speaks, the hub opens, searches, scrolls and puts words into a
// field, and a strip over the page shows every moment who is in control. Experimental: off until turned on in
// Settings → Plugins (default_off), and only in a build that has the ears (GET /api/dive); the microphone is turned on only by the person's press.
//
// What was heard goes: the first sound → everything freezes (and a send is cancelled); the live words → "stop"; the finished
// phrase → the page's own phrases, then the parts attached (remarks with pictures), then the small model: it looks at the page
// and reads the hub, does what was asked step by step and answers (loop.js). What it reads for an answer goes to OpenAI with
// the phrase: the end of the feed of the session asked about, the list's lines, the words on the screen; never the secrets.
import { acts, fieldFree } from "/static/js/pageacts.js";
import { go } from "/static/js/dialogs.js";
import { ago } from "/static/js/dom.js";
import { shortEngine } from "/static/js/engines.js";
import { S } from "/static/js/state.js";
import { setLiveKey } from "/static/js/livekey.js";
import { createBook } from "./book.js";
import { createCloud } from "./cloud.js";
import { createEars } from "./ears.js";
import { release } from "./controls.js";
import { settled } from "./look.js";
import { after, called, context, here, obey, places, pressable, spoken, theirs } from "./intents.js";
import { createLoop, meant } from "./loop.js";
import { createPhrases, plain, without } from "./phrases.js";
import { createRunner } from "./plan.js";
import { createQuick } from "./quick.js";
import { headline, known, reads } from "./reads.js";
import { attachSend } from "./send.js";
import { attach as remarks } from "./shots.js";
import { createSoon } from "./soon.js";
import { createSounds } from "./sounds.js";
import { NAME, said, undone, unheard, which } from "./words.js";
import { trouble } from "./why.js";

const TOUCH = matchMedia("(pointer: coarse)");
const MODIFIERS = new Set(["Shift", "Control", "Alt", "Meta", "CapsLock", "Fn"]);
const LOOK = 150;            // ms the light stands on the target before the step, so that the eye finds it
const SILENT = 3000;         // ms after the person fell silent: no text came of that sound
const VOICE = 250;           // ms: a shorter sound is a knock, not a word that was not made out
const DEAF = 3;              // sounds in a row with no text for any: the words do not come through at all
const HOLD = 2000;           // ms a plan stands still while somebody speaks: a "stop" is heard by then, talk nearby may go on for long
const SETTLED = 900;         // ms the live words stay the same: they are being worked on, and the plate says so
const STEADY = 3500;         // ms: the finished text is not coming (a noise with no end to it), the live words are the phrase
const MISS = 5000, OFFER = 9000;   // ms the plate says that nothing was made out; that it was taken for a talk nearby, with the press
const TYPING = 2000;         // ms since the last key: the person is typing, the page is not theirs to lose
const TAIL = 8000;           // ms after the person fell silent: the text of those words may still come
const SOON = 600;            // ms: no text comes sooner than this after its words, so it is not of the words that ended just now
const PLAN = 12_000;         // ms the small model may be silent about a phrase
const WHOLE = 90_000;        // ms for all its rounds about one
const ANSWER = 60_000;       // ms the strip's own question waits for a "yes": a later one is not about it
const FRESH = 60_000;        // ms an answer or a place is still what "it" and "more" are about
const IDLE = 5 * 60_000;     // ms with nothing said to the hub: the microphone goes off by itself

export function createDive(hub, { ears = createEars, parts = [attachSend], changed = () => {} } = {}) {
  const t = hub.t, words = createPhrases(t), quick = createQuick(t, createSounds(t));
  let on = false, first = true, heard = "", note = null, shown = null;
  let no = 0, closed = 0, starts = 0, stopped = 0;   // phrases and beginnings of speech; those up to the last stop are closed
  let begun = [];              // stretches of speech whose text has not come yet: { from, to } (to 0 — still going on)
  let doubt = "", stoppedAt = 0;   // after a stop: "tail" — text of the words before it may still come, "word" — of the stop word itself
  let talking = false, soundFrom = 0, quiet = 0, silent = 0, idle = 0, typed = 0, hands = 0, saidFrom = 0, round = 0;
  const asked = new Map();     // phrase number → what the model is doing about it: { no, text, ahead, then, acted, doing, plan }
  const ends = [];             // who waits for the end of a plan: { no, ok }
  let led = null;              // the place a longer request began with, opened ahead: { id, plan }
  let held = null;             // an answer that waits for what a newer phrase turns out to be
  let latest = 0;              // the newest phrase answered on the plate
  let spoke = 0;               // when the hub last said or did something for the person
  let before = [];             // the last phrases and the sessions they were about: "open it", "ask him"
  let ahead = false;           // a request is done by its live words: the person has fallen silent already
  let question = null;         // { yes(), names?: (name) → void }
  let missed = null;           // a line about a phrase nothing was done for: { line, press, label }; it stands beside an answer, not over it
  let voiced = "", settledAt = 0, stood = null;   // the live words since the last finished text; when they stopped changing; the ones taken for the phrase
  let turnOf = 0;              // when the plate last had something new to say
  let focus = "", draft = null;   // the session last spoken of; the draft put by voice: { name, text, files? }
  const named = (name) => NAME + name + NAME;

  // the light and the pointer on what the step is about to touch
  async function near(step) {
    const target = step.target?.();
    if (!target || step.swift) return cloud.aim(null);   // a plain request: what it opens is the answer by itself
    target.scrollIntoView?.({ block: "nearest" });
    await cloud.aim(target);
    await new Promise((r) => setTimeout(r, LOOK));
  }
  let cold = 0;
  const runner = createRunner({
    async approach(step) {
      await near(step);
      await step.hold?.();
    },
    changed(st) {
      clearTimeout(cold);
      // what was said against it may be with the model: then it waits for the answer
      if (st.mode === "frozen") cold = setTimeout(function go() { if (weighed()) cold = setTimeout(go, HOLD); else runner.thaw(); }, HOLD);
      if (["done", "stopped"].includes(st.mode)) turnOf = Date.now();
      for (const e of ends.filter((x) => st.no > x.no || (st.no === x.no && ["done", "stopped", "idle"].includes(st.mode)))) { ends.splice(ends.indexOf(e), 1); e.ok(st); }
      if (!on) return;
      if (st.mode === "done" || st.mode === "stopped") first = false;
      if (st.mode === "done" || st.mode === "stopped") note = null;
      draw();
      if (st.mode === "done") spoke = Date.now();
      const end = st.mode === "done" && st.results.at(-1), no = st.mode === "stopped" && st.results.find((r) => r.step.refused);
      if (no) return say({ line: t("web.dive.press_only"), aim: no.step.target?.() });
      if (end?.id === "collect") draft = { name: end.step.name, text: S.drafts[end.step.name], files: [...(S.pending[end.step.name] || [])] };   // the remarks put into a field
      if (end && draft && ["write", "collect"].includes(end.id)) say({ line: t("web.dive.send_ready", { name: named(draft.name) }), more: t(sendable() ? "web.dive.send_how" : "web.dive.send_press"), stay: true });
    },
  });
  const cloud = createCloud({ el: hub.el, t, onStop: stop, onClose: shut, onName: pick, onRead: read });
  const mic = ears({ speech, live, final, call: (e) => loop.call(asked.get(e.no), e), part: (e) => loop.part(asked.get(e.no), e.text), answer: (e) => loop.answer(asked.get(e.no), e), over: (why) => turn(false, why), names: spoken, level: (v) => cloud.level(v) });
  const loop = createLoop({ reads, act, end, reply: (id, text, ok) => mic.tell?.(id, text, ok), busy: (a, words) => (words && asked.has(a.no) && a.no === no ? show(a, words) : draw()) });
  const book = createBook({ log: (line) => mic.log?.(line), quiet: (e) => idling() && turnOf < e.came, silent: (e) => miss(unheard(t, e.text).line, e) });
  // the finished text is written a little otherwise: "DevOps" and "Dev Ops?" are the same words
  const same = (a, b) => plain(a).replaceAll(" ", "") === plain(b).replaceAll(" ", "");
  // a plain request by the live words, and any other sent to the model ahead of its finished text
  const soon = createSoon({ quiet: mic.quiet,
    read(text) {
      if (question || doubt || starts <= stopped) return null;
      if (words.kind(text) === "undo") return { do: "undo", key: "undo", sure: true, brief: true };
      return words.kind(text) || words.undoing(text) ? null : request(text);
    },
    act(got) {
      const was = runner.state().no;
      awake(); closed = no; forget(); ahead = true;
      try { obeyed(got, heard); } finally { ahead = false; }
      return runner.state().no === was ? 0 : runner.state().no;   // an answer or a question has begun no plan: nothing to take back
    },
    ask: (text) => (question || doubt || words.kind(text) || starts <= stopped || plain(text).split(" ").length < 2 || quick.begun(text) || quick.retold(text) || attached.some((p) => p.notes?.()) ? 0 : inquire(text, true, aboutOne(text))),
    drop, same });
  // somebody is speaking: a plan goes on only after the end of these words
  const thaw = () => { if (!talking) runner.thaw(); };
  const sendable = () => attached.some((p) => p.send && p.ready());

  // --- what the strip shows: the runner's state, else a line of our own, else what is being heard
  function draw() {
    if (!on) return;
    const st = runner.state();
    const quiet = { mode: "listening", word: t("web.dive.listening"), sign: "wave", line: "", more: "" };
    // what is being said is not printed: the wave shows that it is heard
    const view = () => {
      const own = st.mode === "stopped" && st.no === seenStop ? null : said(t, st, { first, touch: TOUCH.matches });
      const at = question ? null : [...asked.values()].findLast((a) => !a.ahead && !a.over && note?.no !== a.no);
      const hearing = !question && { mode: "thinking", word: t("web.dive.hearing"), sign: "dots", line: "", more: "" };
      const thinking = at && { mode: "thinking", word: t("web.dive.thinking"), sign: "dots", line: looking(at.doing), more: "", act: true };
      const now = (own?.act && own) || (!note && own?.stay && own) || thinking || (made() && hearing) || note || own || (sounded() && hearing) || quiet;
      if (!missed || now.act || now === hearing) return now;
      if (now === quiet) return { ...quiet, mode: "answer", stay: true, ...missed };
      // the names to choose from and the press of an answer stay
      if (now.press && !now.label) return { ...now, line: `${missed.line}. ${now.line}` };
      if (now.mode === "ask" && !now.press) return { ...now, more: [missed.line, now.more].filter(Boolean).join(". "), press: missed.press, label: missed.label };
      return now.mode === "ask" || !missed.press ? { ...now, more: [missed.line, now.more].filter(Boolean).join(". ") } : { ...now, more: missed.line, press: missed.press, label: missed.label };
    };
    const now = view();
    cloud.show(now);
    for (const p of attached) p.show?.(now);
    if (["answer", "ask", "stopped"].includes(now.mode)) for (const e of book.open) if (turnOf >= e.came) book.close(e, (!runner.busy() && note?.how) || now.mode);
  }
  // the words have been said and are being made out: the finished text is still to come
  const made = () => !doubt && !!voiced && settledAt > 0;
  const unsaid = () => begun.filter((b) => b.to && !b.told && b.ms >= VOICE);   // sounds like a voice whose text has not come
  const sounded = () => !doubt && !talking && unsaid().length > 0;
  // a phrase said while a plan was going on is still with the model
  const weighed = () => [...asked.values()].some((a) => !a.ahead && a.then !== "answer" && a.held && a.held === runner.state().no);   // a question is not against it
  // nobody works on anything and the plate has nothing of its own to say
  const idling = () => !runner.busy() && !question && ![...asked.values()].some((a) => !a.ahead);
  // an answer has been on the plate for its time: it does not come back with the next line
  function read() {
    if (note?.mode === "answer") note = null;
    const st = runner.state();
    if (st.mode === "stopped") seenStop = st.no;   // it may be gone on with, but its line does not come back
    else if (idling()) runner.rest();
  }
  // nothing was done for what was said: the plate says so, and why
  function miss(line, e = null, press = null, label = "") {
    clearTimeout(missing);
    const mine = missed = { line, more: "", press, label };
    missing = setTimeout(function go() { if (missed !== mine) return; if (cloud.held?.()) { missing = setTimeout(go, 1000); return; } missed = null; draw(); }, press ? OFFER : MISS);
    if (e) book.close(e, press ? "not_mine" : "unheard");
    draw();
  }
  let seenStop = 0, missing = 0, torn = false;   // torn — the live words of the phrase being said have lost their beginning
  const seenIt = () => { clearTimeout(missing); missed = null; };
  // it was taken for people talking to each other; one press does it after all
  function notMine(text, e, rule) {
    if (e) e.rule = rule;
    miss(t("web.dive.not_mine"), e, () => insist(text), t("web.dive.do_it"));
  }
  function insist(text) {
    seenIt(); awake(); book.text(text, "insisted");
    inquire(text, false, { ...aboutOne(text), mine: true });
  }
  // what the model is at while the person waits
  function looking(doing) {
    if (!doing) return "";
    return doing.id ? t("web.dive.reading", { name: named(doing.id) }) : t(doing.tool === "read" ? "web.dive.reading_screen" : "web.dive.reading_hub");
  }
  // a line of the strip: an answer goes out by itself, `stay` — it stands until the next request; press — the second line is
  // a button; aside — nobody asked for it now: it does not cover a question or the outcome of a stop
  function say({ line, more = "", stay = false, long = false, mode = "answer", how = "", aim = null, press = null, label = "", aside = false, from = null }) {
    if (aside && (question || ["acting", "frozen", "stopped"].includes(runner.state().mode)) && !(runner.state().mode === "stopped" && runner.state().no === seenStop && !question)) return;
    shown = { line, more, stay, long, mode, press, label }; spoke = turnOf = Date.now();
    if (!aside) seenIt();
    note = { mode, word: t(mode === "ask" ? "web.dive.ask" : "web.dive.answer"), sign: "wave", line, more, stay, long, press, label, no, from, how };
    draw();
    if (aim) cloud.aim(aim);
  }
  // why the voice went off or did not answer; a code without words of its own is a lost connection
  const reason = (code) => { const key = `web.dive.why_${code}`, line = t(key); return line === key ? t("web.dive.why_network") : line; };
  const tell = (key, args = {}) => say({ line: t(`web.dive.${key}`, { ...args, ...(args.name ? { name: named(args.name) } : {}) }) });
  function ask(line, more, yes, names) {
    say({ line, more, mode: "ask", stay: true });
    const q = question = { yes, names };
    if (yes) setTimeout(() => { if (question === q) { question = null; note = null; q.no?.(); draw(); } }, ANSWER);
  }
  // which of the names said about as clearly: the answer is a name, said or pressed
  function choose(ids, go) {
    const all = places(), near = ids.map((id) => all.find((p) => p.id === id)).filter(Boolean);
    if (!near.length) return say(unheard(t, heard));
    const by = (title) => near.find((p) => p.title === title);
    ask(which(t, near.map((p) => p.title)), t("web.dive.which_more"), null, (title) => { if (by(title)) go(by(title).id); });
    question.said = (text) => { const id = quick.name(text, near); return near.find((p) => p.id === id)?.title || ""; };
    thaw();
  }
  function pick(name) {
    if (question?.names) { const q = question; question = null; note = null; q.names(name); } else go(name);
  }
  // the phrase is a name and nothing else: "billing", "to billing", also one the list writes in other letters; not a request
  // of its own ("open billing") and not a refusal ("not billing")
  const nots = new Set(["not", "don", "no", "without", ...t("web.dive.shot_say_not").split(",").map(plain)]);
  function bare(text, name) {
    const said = plain(text), own = plain(name), at = ` ${said} `.indexOf(` ${own} `);
    const words = (at < 0 ? said.split(" ").slice(0, -1) : ` ${said} `.replace(` ${own} `, " ").trim().split(" ")).filter(Boolean);
    return words.length < 2 && words.every((w) => w.length < 4 && !nots.has(w));
  }

  // --- stopping
  // words whose text has not come; what is older than TAIL was no speech
  function owed() {
    const old = Date.now() - TAIL;
    begun = begun.filter((b) => !b.to || b.to > old);
    return begun.some((b) => !b.told);
  }
  // a text has come: it is of the first words, and of all that ended early enough to be a part of the same phrase
  function came() {
    owed();
    const first = begun[0], cut = Date.now() - SOON, left = begun.filter((b) => !b.to || (b !== first && b.to > cut));
    saidFrom = begun.filter((b) => !left.includes(b)).at(-1)?.from || Date.now();
    begun = left;
  }
  function stop() {
    // what was said before the stop and has not come as text yet may come later and look like the next phrase
    if (!doubt && owed()) doubt = "tail";
    begun = talking ? begun.slice(-1) : [];
    const was = question || [...asked.values()].some((a) => !a.ahead);
    closed = no; stopped = starts; stoppedAt = Date.now(); forget(); held = null; question = null; heard = ""; hushed();
    note = null; seenIt(); soon.reset();
    if (!runner.stop()) { if (was) say({ line: t("web.dive.stopped") }); else draw(); }
  }
  // the word "stop" itself: with nothing to stop it is answered too
  function halted(entry, now = true) {
    book.close(entry, "stopped", "stop");
    if (now) stop();
    if (runner.state().mode !== "stopped") say({ line: t("web.dive.stopped") }); else draw();
  }
  const hushed = () => { clearTimeout(still); voiced = ""; settledAt = 0; torn = false; };
  let still = 0;

  // nobody waits for the model about this phrase, about any phrase up to this one
  function drop(n) { const a = asked.get(n); if (!a) return; if (a.ahead && note?.from === a) note = null; asked.delete(n); loop.drop(a); mic.drop?.(n); book.close(a.entry, a.no <= closed ? "stopped" : "newer"); }
  function late() { const h = held; held = null; if (h && h.a.no >= latest) show(h.a, h.words); }
  function forget(upTo = no) { for (const n of [...asked.keys()]) if (n <= upTo) drop(n); }

  const recent = () => (Date.now() - spoke < FRESH ? focus : "");   // what "it" and "more" are about

  // --- hearing
  // ms — how long the sound was, without the silence it was ended by
  function speech(start, ms = Date.now() - soundFrom) {
    clearTimeout(silent);
    if (start) {
      if (doubt && !talking && Date.now() - Math.max(stoppedAt, quiet) > TAIL) doubt = "";   // the text it waited for never came
      talking = true; soundFrom = Date.now(); starts += 1; heard = "";
      begun.push({ from: Date.now(), to: 0 });
      if (!voiced) torn = false;
      soon.next(); runner.freeze(); for (const p of attached) p.speech?.(true);
      return;
    }
    talking = false; quiet = Date.now(); book.sound(false);
    if (begun.length) Object.assign(begun.at(-1), { to: Date.now(), ms, typed: typed > soundFrom });
    for (const p of attached) p.speech?.(false);
    // a sound with no words in it: a cough, a door, a chair. It takes nothing away from what was asked before it
    silent = setTimeout(wordless, SILENT);
    draw();
  }
  function wordless() {
    if (!weighed()) thaw();
    if (voiced) return draw();
    const all = unsaid().filter((b) => !b.typed);   // the keys under the fingers are no words
    for (const b of begun) if (b.to) b.told = true;   // their text may still come: when they began is remembered (came)
    if (!all.length || doubt) return draw();
    if (book.nothing(all.at(-1).ms) < DEAF) return miss(t("web.dive.not_heard"));
    miss(t("web.dive.deaf"), null, async () => { seenIt(); await turn(false); turn(true); }, t("web.dive.do_again"));
  }
  function live(text) {
    heard += text; voiced += text; settledAt = 0;
    if (words.stops(heard)) { stop(); doubt = "word"; return; }   // its own finished text is still to come
    soon.live(heard);
    clearTimeout(still);
    if (!plain(voiced)) return;
    still = setTimeout(() => { settledAt = Date.now(); draw(); still = setTimeout(instead, STEADY - SETTLED); }, SETTLED);
  }
  // the finished text has not come: the live words are the phrase. It may still come later, and is not done twice
  function instead() {
    const text = voiced.trim();
    if (!on || !plain(text)) return;
    if (doubt) return hushed();
    if (words.kind(text) === "send") { hushed(); return tell("again"); }   // words go to a session by the finished text only
    if (torn) { hushed(); return miss(t("web.dive.not_heard")); }
    const was = runner.state().no, reply = !!question;
    final(text, "live_words"); stood = { text, at: Date.now(), key: request(text)?.key, was, no, reply };
  }
  // a request the page reads by itself: { do, key, … } or null
  function request(text) {
    const got = quick.read(text, { focus: recent(), places: places(), controls: pressable(), theirs: theirs() });
    return got && { ...got, key: [got.do, got.id || "", got.want ?? "", got.do === "find" ? plain(text) : ""].join(" ") };
  }
  function obeyed(got, text) {
    held = null;
    if (got.do === "undo") return takeBack(text);
    if (got.do === "ask" || got.do === "more") return tellAbout(got.id, text, got.do === "more");
    if (got.do === "info") { question = null; thaw(); return say({ line: got.id.split("+").map(fact).join(" "), long: true, from: { live: ahead } }); }
    if (got.do === "which") return choose(got.ids, (id) => obeyed({ do: "open", id }, text));
    const what = obey(got, text, { focus });
    for (const s of what.steps || []) s.swift = true;
    done(what, text);
  }
  function final(text, rule = "") {
    clearTimeout(silent);
    const ms = unsaid().at(-1)?.ms || 0, words_ = plain(voiced);   // no words and no such sound — a knock nobody meant
    const near = (a, b) => same(a, b) || plain(a).startsWith(plain(b)) || plain(b).startsWith(plain(a));
    // the text of the words that were taken for the phrase already, not of others said since
    const old = stood && Date.now() - stood.at < 15_000 && plain(text) && (!words_ || (same(text, stood.text) ? !same(text, voiced) : !near(text, voiced) && near(text, stood.text))) ? stood : null;
    heard = "";
    if (old) {
      stood = null;
      if (old.reply || same(old.text, text) || plain(old.text).startsWith(plain(text)) || (old.key && request(text)?.key === old.key)) { came(); return thaw(); }
      // it says something else: what was done by the live words is taken back
      forget(old.no);
      if (runner.state().no > old.was) { if (runner.busy()) runner.stop(); runner.undo(); }
    } else stood = null;
    const over = !!plain(text) && !same(voiced, text) && words_.replaceAll(" ", "").startsWith(plain(text).replaceAll(" ", ""));   // the rest of them are of the next phrase
    if (!old || !words_) { hushed(); torn = over; }
    if (!plain(text)) { came(); covered(); soon.final(""); thaw(); return doubt || !(words_ || ms) ? draw() : (book.nothing(ms), miss(t("web.dive.not_heard"))); }
    const entry = book.text(text, rule);
    seenIt();
    hear(text, entry);
    if (!over) covered();
    if (unsaid().length) silent = setTimeout(wordless, SILENT);
    draw();
  }
  // no words were left over from this text: the sounds up to now were its own
  function covered() { for (const b of begun) if (b.to) b.told = true; }
  function hear(text, entry) {
    const before = soon.final(text), early = before.sent && asked.get(before.sent.no);
    const mine = early && same(before.sent.text, text);   // the model has been at these very words
    if (early && !mine) { if (note?.from === early) note = null; drop(before.sent.no); }
    // nothing was said since the stop: whatever comes now was said before it
    const late = starts <= stopped && Date.now() - stoppedAt < TAIL, was = doubt;
    came();
    if (was || late) {
      doubt = "";
      if (was === "word" && words.stops(text)) stoppedAt = 0;   // the stop's own words are here: what comes next was said after it
      if (words.stops(text)) return halted(entry, runner.busy());   // it has stopped the hub already, by the live words
      // "stop the session": its first word has stopped the hub, the whole of it is a request
      if (was !== "word" || !words.begins(text)) {
        entry.rule = "after_stop";
        if (question) return draw();
        if (late && Date.now() - stoppedAt < 2500) return book.close(entry, "stopped"), draw();   // said before the stop: "Stopped" is the answer
        return tell("again");
      }
    }
    if (words.stops(text)) return halted(entry);
    if (before.done) {
      if (same(before.done.text, text) || request(text)?.key === before.done.key) { if (note?.from) note.from.live = false; return book.close(entry, "done", "live"); }   // done already, by the live words
      if (note?.from?.live) { note = null; forget(); }
      if (before.done.no && runner.state().no === before.done.no) { if (runner.busy()) runner.stop(); runner.undo(); }   // it was the beginning of something else
    }
    runner.freeze();   // a text may come without its beginning heard: a send does not go under it either
    awake();
    if (early && !mine) unlead(early, text);
    const kind = words.kind(text);
    const taken = () => { if (mine) drop(early.no); };   // done without the model: what it was asked ahead is waited for no more
    if (kind) { taken(); entry.rule = kind; return own[kind](text); }
    if (words.refuses(text)) { forget(mine ? early.no - 1 : no); runner.stop(); question = null; }   // "no, open maps": the request itself stays
    if (question?.names) {
      const names = question.said ? [question.said(text)].filter(Boolean) : dive.names(text);
      if (names.length === 1 && (question.said || bare(text, names[0]))) { taken(); return pick(names[0]); }
    }
    const p = { no: no + 1, text, at: Date.now() };
    for (const part of attached) {
      const got = part.phrase?.(p);
      if (got === true) { taken(); question = null; book.close(entry, "done", "remarks"); return thaw(); }
      if (Array.isArray(got)) { taken(); entry.rule = "remarks"; return run(got); }
    }
    const got = request(text);
    if (got) { forget(); entry.rule = got.do; return obeyed(got, text); }
    entry.rule = "model";
    if (mine) {
      early.text = text; early.entry = entry;
      if (early.over) { asked.delete(early.no); early.ahead = false; book.close(entry, "answer"); return thaw(); }   // answered already, by the live words
      draw(); return loop.sure(early);
    }
    if (!attached.some((x) => x.notes?.()) && quick.retold(text)) { thaw(); return notMine(text, entry, "retold"); }
    inquire(text, false, aboutOne(text));
  }
  // to the small model; ahead — by the live words: it reads, but does nothing before the finished text
  // about — one session the question is about: its data goes with the question, one round without tools answers it
  function inquire(text, ahead = false, about = {}) {
    const n = ++no, a = { no: n, text, ahead, from: Date.now(), at: Date.now(), entry: ahead ? null : book.open.at(-1), held: runner.busy() ? runner.state().no : 0, ...about };
    if (a.id) a.doing = { tool: "session", id: a.id };
    if (a.id || quick.question(text)) a.then = "answer";
    else if (quick.presses(text)) a.then = "act";   // "turn off the sounds" is not a question about them, whatever the model reads first
    asked.set(n, a);
    if (!ahead) draw();
    watch(a);
    const got = a.then === "answer" || attached.some((x) => x.notes?.()) ? null : leadOf(text);
    if (got) begin(a, got); else pass(a);
    return n;
  }
  const leadOf = (text) => quick.lead(text, { focus: recent(), places: places(), controls: pressable(), theirs: theirs() });
  // "open the settings and …": the page opens the place at once, as it does by a plain request, and the model goes on with the
  // rest. a.led — the plan that has done it
  async function begin(a, got) {
    if (here() !== got.id) {
      const what = obey({ do: "open", id: got.id }, a.text, { focus });
      if (what.steps) {
        for (const s of what.steps) s.swift = true;
        const st = await new Promise((ok) => run(what.steps, "", a.ahead, { a, over: () => { drop(a.no); ok(null); }, begun: (n) => { a.plan = n; ends.push({ no: n, ok }); } }));
        if (st?.no === a.plan && st.mode === "done") { led = { id: got.id, plan: a.plan }; await settled(); }
      }
    }
    if (asked.get(a.no) !== a) return;
    if (here() === got.id) {
      if (led?.id === got.id && runner.state().no === led.plan) { a.led = led; a.plan = led.plan; }
      if (S.cur?.name === got.id) focus = got.id;
      a.begun = got.id; a.rest = got.rest;
    }
    pass(a);
  }
  // it was not said to the hub, or the finished text begins otherwise: the place opened ahead is left again
  function unlead(a, text = "") {
    if (!a?.led || runner.state().no !== a.led.plan || (text && (leadOf(text)?.id === a.led.id || request(text)?.id === a.led.id))) return;
    led = null; if (runner.busy()) runner.stop(); runner.undo();
  }
  // the phrase to the model: with the data of one session, or with the names of the page and the tools
  function pass(a) {
    const sent = (r) => { if (r?.error) lost(a.no, r.data?.why || "failed"); };
    if (a.id) return void Promise.resolve(a.details || a.full ? reads.session({ id: a.id }) : reads.soon({ id: a.id })).then((data) => asked.get(a.no) === a && mic.ask(a.no, a.text, { data, shown: a.head?.text || "", details: !!a.details }, "answer")).then(sent, () => lost(a.no, "slow"));
    mic.ask(a.no, a.rest || a.text, context(t, { focus: recent(), before, near: quick.near(a.text, places()), notes: attached.some((x) => x.notes?.()), done: a.begun || "", mine: a.mine }, a.text)).then(sent, () => lost(a.no, "slow"));
  }
  const aboutOne = (text) => { const id = quick.about(text, places()); return id ? { id, guessed: true } : {}; };
  // a plain question about one session: its line is in the snapshot, so it stands on the plate at once; what the line does
  // not say the small model adds after it
  function tellAbout(id, text, details) {
    question = null; focus = id; thaw();
    const live = ahead, n = inquire(text, false, { id, details, head: details ? null : headline(id) }), a = asked.get(n);
    if (a) a.live = live;
    if (a?.head) show(a, "");
  }
  // what the page knows without asking: who works, who waits, the limits
  function fact(what) {
    if (what === "speed") return t("web.dive.about_speed");
    if (what === "can") return t("web.dive.about_can");
    const got = known[what]();
    if (what === "limits") return `${got.map((w) => t("web.dive.limit_left", { name: shortEngine(w.id), window: w.window.toLocaleLowerCase(), n: w.left })).join("; ") || t("web.dive.limit_none")}.`;
    if (what === "news") return got.length ? `${t("web.dive.news")} ${got.slice(0, 3).map((x) => `${named(x.id)}: ${x.text}`).join(" ")}${got.length > 3 ? ` +${got.length - 3}` : ""}` : `${t("web.dive.news_none")}.`;
    if (what === "waiting") return got.length ? `${t("web.dive.wait_one", { names: got.map(named).join(", ") })}.` : `${t("web.dive.nobody")}.`;
    return got.length ? `${t("web.dive.works_now", { names: got.slice(0, 8).map(named).join(", ") })}${got.length > 8 ? ` +${got.length - 8}` : ""}.` : `${t("web.dive.works_none")}.`;
  }
  function watch(a) {
    setTimeout(() => {
      if (asked.get(a.no) !== a) return;
      if (question?.a === a) a.at = Date.now();   // the strip's own question to the person stands
      if (Date.now() - a.at > PLAN || Date.now() - a.from > WHOLE) lost(a.no, "slow"); else watch(a);
    }, 1000);
  }
  // no answer about a phrase: the plan it held up may have been what the phrase was against
  function lost(n, code) {
    const was = asked.get(n);
    if (!was) return;
    const newer = latest > n || [...asked.values()].some((a) => a.no > n && !a.ahead);
    if (!was.head && !newer) { if (was.entry) was.entry.rule = `lost_${code}`; book.close(was.entry, "lost"); }
    drop(n);
    if (was.head) return draw();   // the session's own line stands
    if (newer) return;   // something newer was said since: the page is about that now
    if (held) { late(); return miss(slow(code)); }   // nothing of the newer phrase, but there is an answer to the one before
    heard = "";
    const st = runner.state();
    if (st.mode === "frozen" && was.then !== "answer" && [was.held, was.plan].includes(st.no)) runner.stop();
    if (was.then === "answer") thaw();
    if (question) draw(); else say({ line: slow(code), ...(["failed", "slow"].includes(code) ? { press: () => insist(was.text), label: t("web.dive.do_it") } : {}) });
  }
  // a phrase came to nothing at the model's: it is silent or broke off, the voice itself is there
  const slow = (code) => (["failed", "slow"].includes(code) ? t("web.dive.why_slow") : reason(code));
  const own = {
    off: () => turn(false),
    undo: (text) => takeBack(text),
    resume() { if (question) return own.yes(); if (runner.busy()) return thaw(); note = null; const r = runner.resume(); if (r === "unknown") draw(); else if (r === "nothing") tell("nothing"); },
    yes() { if (question && !question.yes) { thaw(); return draw(); } const q = question; question = null; if (q?.yes) { note = null; q.yes(); } else { thaw(); if (!runner.busy()) tell("nothing"); } },
    no() { const q = question; question = null; note = null; forget(); q?.no?.(); if (!runner.stop()) tell("nothing"); },
    send(text) {
      if (question?.glued) return own.yes();
      if (runner.busy()) return thaw();   // the words are still on their way into the field
      if (question) return draw();
      if (mic.noisy?.()) return tell("send_press");   // a "wait" said in this noise may not be heard in time
      if (talking || begun.length || asked.size) return tell("again");   // somebody speaks again: whose words these are is not known
      if (hands > saidFrom) return tell("page_changed");
      if (!draft || S.drafts[draft.name] !== draft.text || S.cur?.name !== draft.name) return tell("nothing_to_send");
      const by = attached.find((p) => p.send);
      if (!by?.ready()) return tell("send_press");
      by.send(draft, text);
    },
  };

  // --- the work of the small model
  // a call that touches the page → what came of it, for the model
  async function act(a, tool, args) {
    if (tool === "look") return after();
    held = null; forget(a.no - 1);   // the page is about this phrase now
    if (tool === "note" || tool === "collect") {
      // a list is begun by the word "remark" itself (shots.js): talk nearby does not begin one
      const mine = (tool === "collect" || attached.some((x) => x.notes?.())) && attached.map((part) => part.plan?.([[tool, args.id || "", args.from || ""]], a.text)).find(Boolean);
      a.whole = !!mine;
      return mine ? step(a, mine) : "There are no remarks for this, or these words are not in the phrase.";
    }
    const got = called(tool, args, a.text, { focus, then: a.then });
    if (got.bad) return got.bad;
    // the name said as an answer to the strip's own question, heard by the model
    if (question?.names && got.steps?.[0].id === "open" && got.about && bare(a.text, got.about)) { drop(a.no); pick(got.about); return ""; }
    if (got.steps) { if (got.about) focus = got.about; a.whole = !!got.draft; return step(a, got.steps, got.draft && a.text); }
    drop(a.no);
    return done(got, a.text) || "";
  }
  // whole — words put into a field end the phrase, as a question or a line of the page's own does: nothing more is waited for
  // from the model, so that "send" said at once finds nobody at work
  async function step(a, steps, spoken = "") {
    a.acted = true;   // a call that was refused before it came to a step is nothing done
    const st = await new Promise((ok) => run(unlit(steps), spoken, false, { a, plan: a.plan, over: () => drop(a.no), begun: (n) => { a.plan = n; ends.push({ no: n, ok }); } }));
    if (a.whole) return drop(a.no);
    if (st.no !== a.plan || st.mode !== "stopped") return { done: true, screen: await after() };
    if (st.why === "asked" || st.why === "send") return "The person has stopped it.";
    const refused = st.results.some((r) => r.step.refused);
    if (refused) a.told = true;
    return { done: false, why: refused ? "Only the person may press this. The page has shown them the place." : "The page did not do it.", screen: await after() };
  }
  // its last word about a phrase
  function end(a, { text = "", why: code }) {
    if (!asked.has(a.no) || a.no <= closed) return;
    if (a.no < latest) return drop(a.no);   // something newer has been answered since
    if (a.id) return ended(a, meant(text), text, code);
    if (a.head && meant(text) !== "answer") { asked.delete(a.no); return draw(); }   // the line itself stays the answer
    if (code) return lost(a.no, code);
    if (a.ahead) a.over = true; else asked.delete(a.no);
    if (a.no === no) heard = "";
    const kind = meant(text), told = a.told || a.acted;
    if (kind === "ignore" && !a.acted) unlead(a);
    if (a.acted) before = [...before, { text: a.text, about: focus ? [focus] : [] }].slice(-3);
    // a question of the strip stands until something else is asked for
    if (kind === "ignore" || (kind !== "answer" && told) || (question && kind === "clarify")) {
      if (told) book.close(a.entry, "done");
      if (kind !== "ignore" || told) return draw();
      thaw(); if (held) late();
      if (a.mine) return done({ say: "clarify" }, a.text);
      return notMine(a.text, a.entry, "model");
    }
    held = null; forget(a.no - 1);
    if (kind !== "answer") return a.led && kind === "done" ? (book.close(a.entry, "done"), draw()) : done(kind === "repeat" ? { repeat: true } : { say: "clarify" }, a.rest || a.text);
    if (a.told) return draw();
    thaw();
    answer(a, text);
  }
  // the one round about a session is over: its words, nothing to add to the line, or the data did not answer it
  function ended(a, kind, text, code) {
    // asked once more with all that can be read of the session, under the same number: the finished text still finds it
    if (kind === "clarify" && !code) {
      // it was no question about the session, only had its name and a word of a question in it: once more as any other phrase
      if (a.guessed && !a.head && !quick.question(a.text)) {
        Object.assign(a, { id: "", guessed: false, then: "", doing: null, said: "", at: Date.now() });
        return pass(a);
      }
      // no answer in all that is known of the session: its own line stands, or the phrase was heard wrong
      if (a.full && a.ahead) { a.answer = { text }; return; }   // the finished text may say something else
      if (a.full) { asked.delete(a.no); return a.head ? draw() : held ? late() : done({ say: "clarify" }, a.text); }
      a.full = true;
      a.said = ""; a.at = Date.now();
      return pass(a);
    }
    const line = kind === "done" && !a.head && !code;   // nothing to say beyond the session's own line, and it is not on the plate yet
    if (line) a.head = headline(a.id);
    if (kind !== "answer" && !a.head) return lost(a.no, code || "failed");
    if (a.ahead) a.over = true; else asked.delete(a.no);
    focus = a.id; before = [...before, { text: a.text, about: [a.id] }].slice(-3);
    if (kind === "answer" || line) show(a, line ? "" : text); else draw();
  }
  function answer(a, text) {
    // it names none: the one it was read from, if that is one and there is such a session
    const said = names(text), from = [...(a.sources || [])].filter((id) => S.snap?.sessions?.some((s) => s.name === id && s.state !== "removed")), about = said.length || from.length !== 1 ? said : from;
    if (about.length) focus = about[0];   // of several the first is what the answer is about
    before = [...before, { text: a.text, about }].slice(-3);
    question = null;
    show(a, text);
  }
  // an answer on the plate: the session's own line, if there is one, and after it what the model says, as it comes
  function show(a, words) {
    if (a.no < latest) return;   // something newer has been answered since
    // a newer phrase is being worked on: it may be a talk nearby, so the answer waits for it, and does not flash before its own
    if ([...asked.values()].some((b) => b.no > a.no && !b.ahead)) { held = { a, words }; return; }
    held = null; latest = a.no; forget(a.no - 1);
    // the answer is short; the rest — for the asking, by the word or by this press
    // about the session this answer names or was read from, not the one spoken of before it
    const id = a.id || (a.then && (names(words)[0] || a.read)), more = id && !a.details ? { press: () => { awake(); tellAbout(id, a.text, true); }, label: t("web.dive.details") } : {};
    const head = a.head ? t({ waits: "web.dive.brief_waits", works: "web.dive.brief_works", rests: "web.dive.brief_rests" }[a.head.kind], { name: named(a.head.id), text: a.head.text }) : "", own = link(words, names(words));
    say({ line: head && own ? `${head}${/[.!?\u2026]$/.test(head) ? "" : "."} ${own}` : head || own, more: a.head?.ts ? ago(a.head.ts) : "", long: true, from: a, ...more });
  }
  // the sessions an answer names, in the order of its words; each stands there as a press
  const names = (text) => (S.snap?.sessions || []).filter((s) => s.state !== "removed" && s.name.length > 2).map((s) => [at(text, s.name), s.name]).filter(([i]) => i >= 0).sort((x, y) => x[0] - y[0]).map(([, n]) => n);
  const at = (said, name) => { const text = said.toLowerCase(), n = name.toLowerCase(); for (let i = text.indexOf(n); i >= 0; i = text.indexOf(n, i + 1)) if (!/[\p{L}\p{N}_-]/u.test(text[i - 1] || "") && !/^(?:[\p{L}\p{N}_]|-[\p{L}\p{N}])/u.test(text.slice(i + name.length))) return i; return -1; };
  function link(text, names) {
    let out = "", rest = text;
    for (const n of names) { const i = at(rest, n); if (i < 0) continue; out += rest.slice(0, i) + named(n); rest = rest.slice(i + n.length); }
    return out + rest;
  }
  // a place that opens is seen by itself: the light is for what is written into and pressed
  const unlit = (steps) => steps.map((s) => (["open", "view", "back", "close", "scroll"].includes(s.id) ? Object.assign(s, { swift: true }) : s));
  // what a phrase came to: steps of the page, an answer or a question
  function done(got, text) {
    question = null;
    if (got.about) focus = got.about;
    if (got.steps) return run(unlit(got.steps), got.draft && text);
    thaw();
    if (got.undo) return undo();
    if (got.repeat) return shown ? say(shown) : tell("nothing");
    if (got.whom) return whom(got, text);
    if (got.say === "clarify") {
      const all = places(), sole = quick.sole(text, all), near = quick.guess(text, all);
      if (sole) return obeyed({ do: "open", id: sole }, text);
      return near.length ? choose(near, (id) => obeyed({ do: "open", id }, text)) : say(unheard(t, text));
    }
    tell(got.say, got.args);
    if (got.aim) cloud.aim(got.aim);
  }
  function whom(got, text) {
    if (!got.names.length) return say(unheard(t, text));
    ask(t("web.dive.whom"), t("web.dive.whom_more", { names: got.names.map(named).join(", ") }), null,
      (name) => {
        if (!fieldFree(name)) { tell("field_busy", { name }); setTimeout(() => { if (on && !question && !runner.busy()) whom(got, text); }, 2500); return; }   // the words are not lost: asked again
        focus = name; run([acts.open(name), acts.write(name, got.whom)], text);
      });
  }
  // more: { plan, begun } — of the model's rounds: the plan these steps go on with, and who waits to know its number
  function run(steps, spoken = "", now = ahead, more = null) {
    const start = (all) => { const n = more?.plan && runner.more(more.plan, all) ? more.plan : runner.start(all); more?.begun(n); };
    const begin = () => {
      note = null; question = null;
      const put = steps.find((s) => s.id === "write");
      if (put) {
        draft = { name: put.name, text: put.text };
        if (spoken && words.glued(put.text)) start([...steps, glued(put)]);
        else start(steps);
      } else start(steps);
      if (talking && !now) runner.freeze(); else runner.thaw();
    };
    if (Date.now() - typed > TYPING || steps.some((s) => s.send)) return begin();   // a send does not take the page away
    thaw();
    ask(t("web.dive.typing"), t("web.dive.typing_more"), begin);
    if (more) Object.assign(question, { no: more.over, a: more.a });   // not to be done after all: nobody waits for the model either
  }
  // "… send" at the end of the dictated words: they are all in the field, the word goes only by the person's answer
  function glued(put) {
    let done = false;
    const extra = words.glued(put.text);
    return { id: "write", name: put.name, text: put.text, check: () => done, undo: () => "undone",
      run() {
        done = true;
        setTimeout(() => {
          if (!on) return;
          ask(t("web.dive.glued"), t("web.dive.glued_more"), () => {
            if (S.drafts[put.name] !== put.text) return tell("page_changed");
            const cut = without(put.text, extra);
            runner.start([{ ...acts.write(put.name, cut), guard: () => S.drafts[put.name] === put.text, undo: () => "kept" }]);
            draft = { name: put.name, text: cut };
          });
          question.glued = true;
        });
      } };
  }
  // "put it back as it was": all the hub has done by the last request; it has done nothing — to where the person was before
  function takeBack(text) {
    const r = undo();
    if (!r?.undone.length && !r?.cannot.length && !r?.kept.length && request(text)?.do === "back") obeyed({ do: "back" }, text);
  }
  function undo() {
    question = null; held = null; forget();
    if (runner.busy()) runner.stop();
    const r = runner.undo();
    say({ line: r ? undone(t, r) : t("web.dive.nothing") });
    return r;
  }

  // --- the person's own hand on the page: the hub lets go at once, and their press goes on as usual
  function hand(e) {
    if (cloud.owns(e.target)) return;
    if (e.type === "keydown") {
      if (MODIFIERS.has(e.key) || e.key === "Escape") return;
      typed = Date.now();
    }
    hands = Date.now(); release();
    // the page is theirs: what is being done on it ends. A question goes on being answered, whatever they press or scroll
    if (runner.busy() || [...asked.values()].some((a) => a.acted || a.led)) stop();
  }
  // Esc takes the hands off the page and drops the words being said; with nothing to stop it is the page's own (main.js
  // keeps it from stopping a session's turn or closing a card while the strip is on)
  function esc(e) {
    if (e.key !== "Escape" || !(runner.busy() || talking || owed() || asked.size || question)) return;
    e.preventDefault(); e.stopImmediatePropagation();
    stop();
  }
  const HANDS = ["pointerdown", "wheel", "touchmove", "keydown"];
  // only while it can be seen: another tab, a minimised window — nothing is heard, back here it goes on
  // (the page is drawn though its tab is behind while the little window over the other programs shows it: unseen.js)
  const seen = () => {
    const away = attached.some((p) => p.seen?.());
    document.documentElement.toggleAttribute("data-hub-watched", away);
    mic.hear(document.visibilityState === "visible" || away);
  };
  function awake() { clearTimeout(idle); idle = setTimeout(() => turn(false, "quiet"), IDLE); }

  const leave = () => turn(false);   // the tab closes or loads anew: the microphone and the conversation go with it

  function up() {
    first = true;
    addEventListener("pagehide", leave);
    addEventListener("keydown", esc, true);
    for (const k of HANDS) addEventListener(k, hand, { capture: true, passive: true });
    document.addEventListener("visibilitychange", seen);
    cloud.on();
  }
  function down() {
    release();
    removeEventListener("pagehide", leave);
    removeEventListener("keydown", esc, true);
    for (const k of HANDS) removeEventListener(k, hand, { capture: true });
    document.removeEventListener("visibilitychange", seen);
    document.documentElement.removeAttribute("data-hub-watched");
    cloud.off();
  }
  function shut() { clearTimeout(leaving); if (on) turn(false); else cloud.off(); }
  // the microphone is off and the plate says why, with the way to turn it on again; it stands until its cross is pressed
  let leaving = 0;
  function why(code) {
    cloud.on();
    cloud.show(trouble(t, code, { again: () => turn(true) }));
    clearTimeout(leaving);
    if (code === "quiet") leaving = setTimeout(function go() { if (on) return; if (Date.now() - typed < TYPING) { leaving = setTimeout(go, TYPING); return; } cloud.off(); }, 10_000);
  }

  async function turn(next, code = "") {
    if (next === on) return;
    on = next;
    document.documentElement.classList.toggle("dive-on", on);   // Esc is the voice's own only while it is on (dialogs.js voiceOn)
    changed(on);
    soon.reset();
    const mine = ++round;
    clearTimeout(leaving);
    if (!on) {
      runner.stop(); runner.rest(); clearTimeout(idle); clearTimeout(silent);
      forget(); held = null; before = []; question = null; note = null; heard = ""; talking = false; doubt = ""; begun = []; draft = null; closed = no; seenIt(); hushed(); stood = null; clearTimeout(cold);
      book.turned(false, code || "asked");
      mic.stop();
      for (const p of attached) p.off?.();
      down();
      if (code) why(code);
      return;
    }
    up();
    cloud.show({ mode: "listening", word: t("web.dive.connecting"), sign: "dots", line: "", more: "" });
    let bad = "failed";
    try { bad = await mic.start(); } catch {}
    if (mine !== round) return;   // turned off meanwhile, or off and on again
    if (bad) return turn(false, bad === "off" ? "" : bad);
    book.turned(true);
    awake(); seen(); draw();
  }

  const dive = { t, hub, acts, tell, redraw: draw, beginnings: () => starts, heardUntil: () => mic.until?.() ?? performance.now(), fieldFree, runner, cloud, say, ask, run, stop, undo, turn, pick, seen, named, words, context, get on() { return on; }, get draft() { return draft; },
    // sessions whose name is in the words, by the list's own names
    names: (text) => { const p = ` ${plain(text)} `; return (S.snap?.sessions || []).map((s) => s.name).filter((n) => p.includes(` ${plain(n)} `)); },
    hear: { speech, live, final, call: (e) => loop.call(asked.get(e.no), e), part: (e) => loop.part(asked.get(e.no), e.text), answer: (e) => loop.answer(asked.get(e.no), e) } };   // what the ears call: a test speaks through it
  const attached = parts.map((attach) => attach(dive, hub));
  return dive;
}

export let dive = null;
export default async function register(hub) {
  let key = null;
  dive = createDive(hub, { parts: [attachSend, remarks], changed: () => key && setLiveKey(key) });
  // a machine where it cannot start still has the button when the reason is the person's to mend (a sign-in, Codex itself)
  let can = { ok: false, why: "failed" };
  try { can = await (await fetch("/api/dive")).json(); } catch { return; }
  if (!can.ok && can.why === "no_ears") return;
  // switched off in Settings, the page reloads without the plugin: the button, the strip and the microphone go with it
  setLiveKey(key = { label: hub.t("web.dive.key"), icon: "wave", press: () => dive.turn(!dive.on), on: () => dive.on });
}
