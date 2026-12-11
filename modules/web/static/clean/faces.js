// Clean's characters: pictures of sessions (AI-generated, see THIRD-PARTY-NOTICES.md), png files in a/. A session whose icon is one of
// these emoji shows its character instead of the emoji everywhere the page draws the icon (js/themes.js puts them into kit.avatars);
// a specialist the owner gave no icon gets one by its role, a session with no icon one by its name, always the same (clean.js); an emoji is never drawn: no character of its own — the role's, the raiser's or one by the name
export const DIR = "/static/clean/a/";
// an emoji with and without U+FE0F is one icon on the screen (groups.js bare): the keys here are the bare form, one emoji to a picture
// (the icon picker has one cell per picture: a second emoji would be a cell that is never the chosen one)
export const bare = (e) => e.replace(/️/g, "");
export const FACES = {
  "🤖": "clay-coral-beanie.png", "🧭": "clay-mustard-headset.png", "🧑‍💻": "clay-violet-scarf.png",
  "🔬": "clay-sky-cap.png", "🎨": "clay-tomato-glasses.png", "🧪": "clay-teal-earmuffs.png",
  "🧩": "clay-mint-souwester.png", "🖌": "clay-peach-bandana.png", "✍": "clay-indigo-beret.png",
  "⚙": "clay-bubblegum-sunglasses.png", "🛠": "clay-lemon-party-hat.png", "💬": "clay-sage-goggles.png",
  "📊": "clay-lilac-daisies.png", "🔎": "clay-cocoa-trapper.png", "🚀": "clay-aqua-hard-hat.png",
  "⚡": "clay-ivory-captain.png", "🧊": "clay-plum-crown.png", "🌙": "clay-forest-sweatband.png", "🌊": "clay-slate-bow.png",
  "🎉": "clay-lime-propeller.png", "🐛": "clay-magenta-cat-ears.png", "🎧": "clay-sand-straw-hat.png",
  "🔮": "clay-powder-headlamp.png", "🐜": "clay-cherry-sailor.png"
};
// An emoji the owner picked that is not one of the 24 above still says what the session is: this table (the only one, a small one)
// names the tag of faces.json an emoji stands for, and the session wears the head with that tag (headOf). No entry — no head of its own:
// the role, the raiser, the name, as before. The keys are the bare form too; every value is a tag of faces.json (a test says so)
export const TAGS = {
  "🔍": "research", "💻": "dev", "👨‍💻": "dev", "👩‍💻": "dev", "✉": "inbox", "📧": "inbox", "📬": "inbox",
  "📝": "writer", "📄": "docs", "📚": "docs", "📣": "marketing", "🎯": "marketing", "📈": "growth", "💼": "manager", "👔": "manager",
  "👑": "owner", "🛡": "security", "🔒": "security", "🕵": "investigation", "🐞": "debug", "🚢": "shipping", "📦": "packaging",
  "🎁": "gift", "✅": "qa", "🧐": "reviewer", "📅": "calendar", "✈": "travel", "🏠": "personal", "🏗": "builder", "🚨": "incident",
  "🗄": "backend", "☁": "infra", "🕷": "crawler", "👀": "watcher", "🤝": "community", "✏": "designer", "🖼": "illustration"
};
// A direction is never a head: its emoji is a Forma icon on the tile (the compass when the emoji has none). Only icons Clean already has;
// the path is under /static/clean/. The keys are the bare form
export const TILES = {
  "🔍": "search.svg", "🔎": "search.svg", "📊": "i/usage.svg", "📈": "i/usage.svg", "🎨": "i/palette.svg", "🖌": "i/palette.svg",
  "⚙": "settings.svg", "🛠": "settings.svg", "🔧": "settings.svg", "🔑": "key.svg", "📁": "folder.svg", "📂": "folder.svg",
  "🔗": "i/link.svg", "⭐": "i/star.svg", "🌟": "i/star.svg", "👤": "i/person.svg", "🔊": "i/sound.svg", "🎧": "i/sound.svg",
  "🌐": "i/browser.svg", "🧩": "i/plugin.svg", "📋": "list.svg", "❓": "question.svg", "⚠": "i/warn.svg", "ℹ": "i/info.svg",
  "🎤": "mic.svg", "🗑": "trash.svg", "🌙": "sleep.svg", "😴": "sleep.svg", "⌨": "keyboard.svg", "🎥": "video-call.svg", "✅": "check.svg"
};
// the pictures in a fixed order: a name takes the one at hash % 24, so the order is the contract, not the order of FACES above
export const PICTURES = [
  "clay-coral-beanie", "clay-mustard-headset", "clay-violet-scarf", "clay-sky-cap", "clay-tomato-glasses", "clay-teal-earmuffs",
  "clay-mint-souwester", "clay-peach-bandana", "clay-indigo-beret", "clay-bubblegum-sunglasses", "clay-lemon-party-hat", "clay-sage-goggles",
  "clay-lilac-daisies", "clay-cocoa-trapper", "clay-aqua-hard-hat", "clay-ivory-captain", "clay-plum-crown", "clay-forest-sweatband",
  "clay-slate-bow", "clay-lime-propeller", "clay-magenta-cat-ears", "clay-sand-straw-hat", "clay-powder-headlamp", "clay-cherry-sailor"
].map((f) => `${DIR}${f}.png`);
// djb2 over the name's code points: the same name always gets the same picture
export const hash = (t) => { let h = 5381; for (const ch of t) h = ((h << 5) + h + ch.codePointAt(0)) >>> 0; return h; };

// The "Hub" row has a picture of its own, in a file of its own (a/hub.png): a replacement is that file, nothing else changes. It is
// drawn for a hub with no icon of its own; the file is the Hub's mark (an opaque square, no plate under it), not one of the 24 heads
export const HUB_FACE = DIR + "hub.png";

// The heads by role. faces.json says what each head is for: [{"file": "clay-mustard-headset.png", "tags": ["support", "liaison", …]}]
// (the designer's file, the first tag is the main one; the Hub's mark is in it too, it is not one of the 24). A specialist (role
// agent) with no icon of its own and no raiser's gets the head with a tag equal to a word of its name, else of its profile (the title
// before the first ":" of `about`): the whole name first (a tag may have a hyphen: "agent-dev"), then its words, in order. Of the heads
// with that tag the one that has it earlier in its list wins, then the first in PICTURES. No tag fits — the head by the name, as for
// a session that is no specialist
const ALIASES = [   // the start of a word → the tag it means; the words of a profile that are not themselves a tag
  ["developer", "dev"], ["analytic", "analyst"], ["researcher", "research"], ["design", "designer"], ["tester", "qa"], ["testing", "qa"],
  ["marketer", "marketing"], ["copywriter", "writer"], ["illustrat", "illustration"],
];
let byTag = new Map();   // tag → [{ url, at (its place in the list of tags of the picture), n (the place of the picture in PICTURES) }]
export const tagged = () => byTag.size > 0;
// the form of the file is read loosely: a list of {file, tags}, or an object file → {tags}; a name with or without .png; the Hub's own
// head and any file that is not one of the 24 are left out
export function setTags(data) {
  const rows = Array.isArray(data) ? data : data && typeof data === "object" ? Object.entries(data).map(([file, v]) => ({ file, ...v })) : [];
  const tags = new Map();
  for (const r of rows) {
    const url = `${DIR}${String(r?.file || "").replace(/\.png$/, "")}.png`, n = PICTURES.indexOf(url);
    if (n < 0 || !Array.isArray(r.tags)) continue;
    r.tags.forEach((t, at) => tags.set(String(t), [...(tags.get(String(t)) || []), { url, at, n }]));
  }
  byTag = tags;
}
// the file is read once when the page starts; onChange tells the page the heads may have changed. No file, or one that does not parse —
// the heads stay by name
export function loadTags(onChange) {
  if (typeof fetch === "undefined") return;
  fetch(new URL("faces.json", import.meta.url)).then((r) => (r.ok ? r.json() : null)).then((d) => { if (d) { setTags(d); if (byTag.size) onChange?.(); } }).catch(() => {});
}
const best = (rows) => rows.reduce((a, b) => (b.at < a.at || (b.at === a.at && b.n < a.n) ? b : a)).url;
const headOfWord = (w) => { const rows = byTag.get(w) || byTag.get(ALIASES.find(([from]) => w.startsWith(from))?.[1]); return rows ? best(rows) : ""; };
const headOfText = (text) => {
  const whole = String(text || "").toLowerCase().trim();
  for (const w of [whole, ...whole.split(/[^\p{L}\p{N}]+/u).filter(Boolean)]) { const u = headOfWord(w); if (u) return u; }
  return "";
};

// the pictures did not load (the page server of an older release does not serve them, no network to it): no picture is drawn, the
// emoji or the letter stays. One failed request is not that: it is asked again after each of `wait` ms, and only then the pictures
// are missing; while they are, it is asked every `every` ms, and when one loads they are back (onChange tells the page each time)
let missing = false;
export const loaded = () => !missing;
export function probe(onChange, wait = [2000, 6000], every = 30000) {
  if (typeof Image === "undefined") return;
  const attempt = (i) => {
    const img = new Image();
    img.onload = () => { if (missing) { missing = false; onChange(); } };
    img.onerror = () => {
      if (i >= wait.length && !missing) { missing = true; onChange(); }
      setTimeout(() => attempt(i + 1), i < wait.length ? wait[i] : every);
    };
    img.src = PICTURES[0];
  };
  attempt(0);
}

export const faceByName = (name) => (missing ? "" : PICTURES[hash(name || "") % PICTURES.length]);
// the head of a specialist by its role ("" — none fits, or the heads are missing)
export const faceByRole = (s) => (missing || s?.role !== "agent" || !byTag.size ? "" : headOfText(s.name) || headOfText(String(s.about || "").split(/[:—\n]/)[0].slice(0, 60)));
export const hubFace = () => (missing ? "" : HUB_FACE);
// Is this icon an emoji? One rule for the whole theme: an emoji (a flag, a keycap, a ZWJ sequence, a skin tone, with or without U+FE0F)
// is never drawn as an emoji in Clean — it is a character (or a Forma tile of a direction). A letter or any text is not an emoji: it stays
// as the core drew it. The icon's emoji are Extended_Pictographic, a flag is two regional indicators, a keycap is a key + U+20E3
const KEYCAP = /^[#*0-9]\uFE0F?\u20E3$/u;
const MARKS = /[\uFE0E\uFE0F\u200D\u20E3\u{1F3FB}-\u{1F3FF}\u{E0020}-\u{E007F}]/gu;   // selectors, the joiner, keycap, skin tones, tag letters
export function isEmoji(icon) {
  if (typeof icon !== "string" || !icon) return false;
  if (KEYCAP.test(icon)) return true;
  const rest = icon.replace(MARKS, "");
  return rest !== "" && /^(?:\p{Extended_Pictographic}|\p{Regional_Indicator})+$/u.test(rest);
}
export const faceOf = (icon) => (!missing && icon && Object.hasOwn(FACES, bare(icon)) ? DIR + FACES[bare(icon)] : "");
// The head of an emoji: one of the 24 (FACES), else the head whose tag the table (TAGS) gives for it, else "". The tags are read from
// faces.json (loadTags): until they are here an emoji of the table has no head and the session is drawn by its role or name, as before
export const headOf = (icon) => {
  if (missing || !icon) return "";
  const e = bare(icon);
  return Object.hasOwn(FACES, e) ? DIR + FACES[e] : Object.hasOwn(TAGS, e) ? headOfWord(TAGS[e]) : "";
};
// the page's marks ⏰ 🔔 ⛔ (a reminder, a notice, a refusal) are no emoji in Clean but Forma icons, light and dark (js/themes.js
// puts them into kit.avatars); a session wearing one has no character: its row in the list is a tile with that icon (clean.js rowFaces)
export const GLYPHS = { "⏰": "clock.svg", "🔔": "bell.svg", "⛔": "noentry.svg" };
export const glyphOf = (icon) => (icon && Object.hasOwn(GLYPHS, bare(icon)) ? `/static/clean/i/${GLYPHS[bare(icon)]}` : "");
// the icon on the tile of a direction (and of whoever it raised): the Forma glyph of the page's marks, else the one the emoji stands for
// (TILES); "" — the compass
export const tileOf = (icon) => glyphOf(icon) || (icon && Object.hasOwn(TILES, bare(icon)) ? `/static/clean/${TILES[bare(icon)]}` : "");
// does this icon settle how the session is drawn? A character has it (of the 24 or by the table), so does an icon that is no emoji (it stays as the core drew it) and
// a Forma glyph (a tile). Any other emoji settles nothing: the session is drawn as if it had no icon
const decides = (icon) => !!icon && (headOf(icon) !== "" || !isEmoji(icon) || glyphOf(icon) !== "");
// kit.avatars of the theme: every emoji in both forms, with and without U+FE0F (the core looks up the icon as the session has it)
export function kitFaces() {
  const out = {};
  if (missing) return out;
  for (const [e, f] of Object.entries(FACES)) for (const k of [e, `${e}️`]) out[k] = DIR + f;
  return out;
}
// the character of the Hub: that of the icon it has (the owner's, else its declared one), else its own mark. "" — an emoji with no
// character is drawn as the hub's mark; "" — an icon that is no emoji (it stays), or no pictures at all. One rule of the Hub's row in
// the list and of its byline in the feed
export const hubCharacter = (s) => { const icon = s.own_icon || s.icon; return faceOf(icon) || (decides(icon) ? "" : hubFace()); };
// the character of a session: that of the icon the owner chose, else — for a specialist — that of its role, else that of the icon it
// declares, else that of whoever raised it, else one by the name of the last in the chain. An executor's icon is its raiser's, copied
// when it was raised (the owner's own pick of it is its own_icon): without its own pick it shows its raiser's character, so an
// executor of a specialist wears the head of the specialist's role, not the head of the emoji the profile declares.
// "" — the icon is no emoji (a letter, a sign the core draws) or the pictures are missing: it stays as the core drew it. An emoji with no
// character of its own is never drawn: the chain goes on as if there were no icon. byName: a Map of the snapshot's sessions
export function characterOf(s, byName) {
  let x = s;
  for (let i = 0; i < 5; i++) {
    if (x.kind === "hub") return hubCharacter(x);   // the hub: its icon's character, else its own mark, as in the list
    // an emoji with no character is no icon here: the session is drawn as if it had none (its role, its raiser, its name)
    if (x.own_icon && decides(x.own_icon)) return headOf(x.own_icon);   // the owner chose it (the picker): nothing comes before it
    const role = faceByRole(x);   // a specialist's role comes before the emoji its profile declares
    if (role) return role;
    const up = x.raised_by && byName.get(x.raised_by);
    if (x.icon && !(x.role === "executor" && up && up !== x) && decides(x.icon)) return headOf(x.icon);
    if (!up || up === x) break;
    x = up;
  }
  return faceByRole(x) || faceByName(x.name);
}
