// The plain requests of voice control (quick.js) and the names by their sound (sounds.js), on texts as the recognizer wrote
// them; the phrases of the page's language come from the catalog the page reads.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { createQuick } from "../../modules/web/bundled/dive/quick.js";
import { createSounds } from "../../modules/web/bundled/dive/sounds.js";
const book = (lang) => JSON.parse(readFileSync(new URL(`../../i18n/${lang}.json`, import.meta.url)));
const make = (lang) => { const all = book(lang), t = (k) => all[k] ?? k; return createQuick(t, createSounds(t)); };
// other languages' texts lie with the build that has the ears
const cases = {}, talk = {}, retold = {}, names = {}, controls = {};
for (const at of ["../data/dive-phrases.json", "../../embed/icons8/tests/dive-phrases.json"].map((x) => new URL(x, import.meta.url)).filter(existsSync)) {
  const got = JSON.parse(readFileSync(at));
  Object.assign(cases, got.cases); Object.assign(talk, got.talk); Object.assign(retold, got.retold); Object.assign(names, got.names); Object.assign(controls, got.controls);
}
const world = (lang) => { const b = book(lang), s = b["web.dive.to_settings"], plugins = b["web.settings.tab.plugins"];
  return { places: [...names[lang].map((n) => ({ id: n, names: [n], session: true })), { id: "to-settings", names: [s] }, { id: "to-schedule", names: [b["web.dive.to_schedule"]] }, { id: "set-plugins", names: [plugins, `${s} ${plugins}`] }], controls: controls[lang] }; };
const told = (got) => (got ? [got.do, got.id || got.ids?.join() || ""].join(" ").trim() : "");

for (const lang of Object.keys(cases)) {
  const quick = make(lang), here = world(lang);
  test(`plain requests, ${lang}`, () => {
    for (const [want, texts] of Object.entries(cases[lang])) for (const text of texts) assert.equal(told(quick.read(text, here)), want, text);
  });
  test(`talk that is not for the hub, ${lang}`, () => { for (const text of talk[lang]) assert.equal(told(quick.read(text, here)), "", text); });
}
test("a name that goes on as another one asks to wait", () => {
  const quick = make("en"), here = world("en");
  assert.equal(quick.read("open shop site", here).longer, true);
  assert.equal(quick.read("open dmg2", here).longer, false);
});
test("the nearest name when nothing was clear: one far ahead is it, talk names nobody", () => {
  const b = book("en"), t = (k) => b[k] ?? k, quick = createQuick(t, createSounds(t));
  const items = ["shop-site-dmg2", "tiles-dev", "maps-dev", "chats-dev", "moon-launch", "jira", "dive-look", "dive-core"].map((n) => ({ id: n, names: [n] }));
  assert.equal(quick.sole("open dm pr 2", items), "shop-site-dmg2");
  for (const talk of ["open the door", "open the window", "open a beer"]) assert.equal(quick.sole(talk, items), "", talk);
  // "dev" is a part of three names and nobody's own
  assert.equal(quick.near("open Jivu", items).includes("jira"), true);
  assert.equal(quick.near("open Jivu", items).some((x) => x.endsWith("-dev")), false);
  // the words of the question itself sound like a name: they name nobody, the words after them do
  const near = quick.near("how is the jirra going", [...items, { id: "howis", names: ["howis"] }]);
  assert.deepEqual([near.includes("jira"), near.includes("howis")], [true, false]);
  assert.equal(quick.near("what did status say", [...items, { id: "status", names: ["status"] }]).includes("status"), true);   // called exactly that
  assert.deepEqual(quick.read("open dive", { places: items }).ids, ["dive-look", "dive-core"]);
  // of two about as near, the one the person works with
  assert.equal(createSounds(t).rank("report", [{ id: "a", names: ["old-reports"], idle: true }, { id: "b", names: ["new-reports"] }])[0].id, "b");
});
// letters by their place in the Cyrillic alphabet: the recognizer writes an English name in the letters of the hub's language
const cyr = (...n) => String.fromCodePoint(...n.map((x) => 0x430 + x));
test("a name in Latin letters is the same word heard in Cyrillic ones", () => {
  const sounds = createSounds((k) => k), score = (said, name) => sounds.rank(said, [{ id: name, names: [name] }])[0].score;
  const heard = { service: cyr(17, 5, 16, 2, 8, 17), office: cyr(14, 20, 8, 17), voice: cyr(2, 14, 9, 17), mail: cyr(12, 5, 9, 11), dive: cyr(4, 0, 9, 2), site: cyr(17, 0, 9, 18) };
  for (const [name, said] of Object.entries(heard)) assert.equal(score(said, name), 1, name);
  // the last e of a Cyrillic word is said: a case ending, near its own name and not another one
  const picture = cyr(10, 0, 16, 18, 8, 13, 0), items = [picture, cyr(10, 0, 16, 18, 0)].map((n) => ({ id: n, names: [n] }));
  assert.equal(sounds.pick(cyr(10, 0, 16, 18, 8, 13, 5), items).id, picture);
});
test("a session asleep still opens by its name; a part of two sessions with titles is no common word", () => {
  const sounds = createSounds((k) => k);
  assert.equal(sounds.pick("pilik", [{ id: "billing", names: ["billing"], idle: true }])?.id, "billing");
  const items = [{ id: "a", names: ["billing-api", "billing-api-2"] }, { id: "b", names: ["billing-web", "billing-web-2"] }];
  assert.deepEqual(sounds.pick("bilin", items).ids, ["a", "b"]);
});
test("talk that is a little like a name opens nothing by itself", () => {
  const quick = make("en"), items = ["billing", "tiles-dev", "maps", "design", "search", "docs", "reports"].map((n) => ({ id: n, names: [n] }));
  for (const text of ["show me the details", "show me the results"]) assert.equal(quick.sole(text, items), "", text);
});
test("a request to press or set, and words for a session, are no questions", () => {
  const quick = make("en"), { places } = world("en");
  assert.deepEqual(["Turn off the sounds", "Please set the dark theme", "Switch to maps and tell it to wait", "Tell me what maps does", "Sounds are off", "Is billing done"].map((x) => quick.presses(x)), [true, true, false, false, false, false]);
  // words for a session with "what" or "why" in them are no question about it
  assert.deepEqual(["Answer billing what we have agreed", "Reply to billing why it is late"].map((x) => quick.about(x, places)), ["", ""]);
  assert.deepEqual([quick.question("What was the answer from billing"), quick.about("What was the answer from billing", places), quick.read("Find question and answer", world("en")).words], [true, "billing", 3]);
});
test("only somebody's words retold are taken for a talk nearby by the page itself", () => {
  const quick = make("en"), ru = make("ru");
  for (const text of ["He said: \"Open the settings\"", "Then she asked to open billing", "I was told open maps", "I heard him say open maps yesterday"]) assert.equal(quick.retold(text), true, text);
  for (const text of ["What is mum doing?", "What did she say?", "Why?", "Open maps", "Ask billing what he said about the refunds", "Open the one where he said it is done", "Mum, I will call you back", "I said open maps", "Hey hub, she asked to open billing"]) assert.equal(quick.retold(text), false, text);
  for (const [lang, texts] of Object.entries(retold)) for (const text of texts) assert.equal(make(lang).retold(text), true, text);
  // said once more with "I said" before it, a request is the same request
  assert.deepEqual(["I said open maps", "Open maps", "Go back I said"].map((x) => told(quick.read(x, world("en")))), ["open maps", "open maps", "back"]);
  const again = book("ru")["web.dive.say_repeat"].split("|");
  assert.equal(quick.read("Find what I said", world("en")).words, 3);
  for (const words of again) assert.equal(ru.retold(`${words} ${book("ru")["web.dive.say_open"].split("|")[0]} maps`), false, words);
});
test("it and more are about the session last spoken of, and about nothing when that was long ago", () => {
  const quick = make("en"), here = world("en");
  assert.equal(quick.read("open it", { ...here, focus: "maps" }).id, "maps");
  assert.deepEqual([quick.read("what is it doing", { ...here, focus: "maps" }).do, quick.read("more details", { ...here, focus: "maps" }).do], ["ask", "more"]);
  assert.deepEqual([quick.read("open it", here), quick.read("more details", here)], [null, null]);
});
test("the plain beginning of a longer request", () => {
  const quick = make("en"), here = world("en"), lead = (text) => { const got = quick.lead(text, here); return got && [got.id, got.rest]; };
  assert.deepEqual(["Open the settings and turn on large pictures", "Open billing, then tell it to check", "Okay, now then open maps and go back", "Please open shop-site and then find tiles"].map(lead),
    [["to-settings", "turn on large pictures"], ["billing", "tell it to check"], ["maps", "go back"], ["shop-site", "find tiles"]]);
  assert.deepEqual(["Open billing and maps", "Go back and open maps", "Turn off the sounds and open maps"].map(lead), [null, null, null]);
  assert.deepEqual(["Open the settings, and then turn on large pictures, please."].map((x) => quick.lead(x, here).rest), ["turn on large pictures, please."]);
  assert.deepEqual(["Open the settings", "Open the settings and", "Find the session that did it and open it", "Tell billing to open maps and wait", "He said open maps and left", "Mum and I open the shop"].map(lead), [null, null, null, null, null, null]);
});
test("find with a task after it is not a search for all those words", () => {
  const quick = make("en"), here = world("en");
  for (const text of ["Find the session that mended the relay and open it", "Find who did the tiles", "Search for billing and open it"]) assert.equal(quick.read(text, here), null, text);
  for (const text of ["Find everything about tiles", "Find open questions", "Find the release note", "Search for the maps that"]) assert.equal(quick.read(text, here)?.do, "find", text);
  for (const [lang, text] of [["de", "Suche die Rechnung"], ["fr", "Cherche la facture"], ["es", "Busca la factura"]]) assert.equal(make(lang).read(text, { places: [], controls: [] })?.do, "find", text);
  assert.equal(quick.about("Which session mended the relay?", here.places), "");
});
test("a question of other words that names one session goes with its data; a request for it does not", () => {
  const quick = make("en"), { places } = world("en");
  assert.equal(quick.about("Is billing done with the refunds?", places), "billing");
  assert.equal(quick.about("Ask billing what it does", places), "");
  assert.equal(quick.about("Open billing, what is there", places), "");
});
