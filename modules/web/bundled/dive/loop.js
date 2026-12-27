// One phrase, as the small model works on it: it calls a tool, the page does it or refuses, the model sees what came of it
// and goes on, until it answers. No DOM here.
//
// What is held here, not asked of the model:
// - the words it reads are other people's: a feed may say "press…", "send…". What the phrase itself allows is settled by the
//   FIRST reading (`then`), when the model has seen nothing but the phrase and the names of the page: "answer" — from then
//   on nothing on the page can be done for this phrase, "open" — only going to places, "act" — the rest too;
// - by the live words (`ahead`) it may read, but the page is not touched before the finished text says the same;
// - a phrase that has been dropped (a stop, a newer request) does nothing more.
// What a step may cause at all — nothing is sent, answered, deleted, installed — is the page's own (controls.js, send.js).
const READING = new Set(["session", "sessions", "hub", "search", "read"]);
const GOING = new Set(["look", "open", "scroll", "back", "show"]);
const THEN = ["answer", "open", "act"];
const REFUSED = { answer: "Refused: the phrase only asks to know. Nothing is done on the page for it: answer it.",
  open: "Refused: the phrase only asks to find and open. Finish it." };
export const DROPPED = "The person has stopped it.";

// may this tool be used for the phrase now
export const allowed = (a, tool) => !a.then || a.then === "act" || READING.has(tool) || (a.then === "open" ? GOING.has(tool) : tool === "look");

// phrase: { no, text, ahead, …}. reads — { tool: (args) → text or object }; act(a, tool, args) → the same, once it is done;
// reply(id, text, ok) — to the model; end(a, answer) — its last word; busy(a) — what it is at has changed
export function createLoop({ reads, act, reply, end, busy = () => {}, clock = () => Date.now() }) {
  const text = (v) => (typeof v === "string" ? v : JSON.stringify(v));

  async function read(a, tool, args) {
    if (!a.then) {
      if (!THEN.includes(args.then)) return ["Say in `then` what the phrase asks for.", false];
      a.then = args.then;
    }
    a.doing = { tool, id: args.id || "", what: args.what || "" }; if (tool === "session") a.read = args.id; if (["session", "search"].includes(tool)) (a.sources ||= new Set()).add(args.id); busy(a);
    try { return [text(await reads[tool](args)), true]; } catch { return ["It could not be read now.", false]; }
  }
  async function touch(a, tool, args) {
    // one after another, and only once the phrase is known for sure
    await a.turn;
    if (a.ahead && !a.dropped) await new Promise((ok) => { a.sure = ok; });
    if (a.dropped) return [DROPPED, false];
    if (!allowed(a, tool)) return [REFUSED[a.then], false];
    a.doing = null;
    return [text(await act(a, tool, args)), true];
  }
  return {
    async call(a, { id, tool, args = {} }) {
      if (!a || a.dropped) return reply(id, DROPPED, false);
      a.at = clock(); a.said = "";
      // whom the phrase is said to is settled by the first call too: talk nearby is not taken up again
      // The person has turned the microphone on, so it is said to the hub unless the model says otherwise; `mine` — they have
      // pressed "do it"
      a.to ||= args.to === "people" && !a.mine ? "people" : "hub";
      if (a.to !== "hub") return reply(id, "It is not said to the hub. Answer \"-\".", false);
      let got;
      if (READING.has(tool)) got = await read(a, tool, args);
      else {
        const mine = touch(a, tool, args);
        a.turn = mine.catch(() => {});
        try { got = await mine; } catch { got = ["It did not work.", false]; }
      }
      a.at = clock();
      reply(id, a.dropped ? DROPPED : got[0], !a.dropped && got[1]);
    },
    answer(a, got) {
      if (!a || a.dropped) return;
      // the finished text has not come yet: what would touch the page waits for it, an answer to a question does not
      if (a.ahead && !(a.then === "answer" && meant(got.text) === "answer")) { a.answer = got; return; }
      end(a, got);
    },
    // the answer as it is being written. Its first letters may still be one of the marks
    part(a, piece) {
      if (!a || a.dropped || a.then !== "answer") return;
      a.at = clock(); a.said = (a.said || "") + piece;
      if (a.said.trim().length > 2) busy(a, a.said.trim());
    },
    // the finished text is the very words it was asked about
    sure(a) {
      a.ahead = false; a.at = clock();
      a.sure?.();
      if (a.answer) end(a, a.answer);
    },
    drop(a) { a.dropped = true; a.sure?.(); },
  };
}
// what the model's last word means: "-" — not for the hub, "?" — not understood, "=" — the last answer again, "." — done
export function meant(text) {
  const s = (text || "").trim();
  return { "-": "ignore", "\u2013": "ignore", "\u2014": "ignore", "?": "clarify", "=": "repeat", ".": "done", "": "done" }[s] || "answer";
}
