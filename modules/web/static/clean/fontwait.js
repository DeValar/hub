// What was measured while a font was on its way is measured once more when it is in. Not by `document.fonts.ready`: when a
// font starts to load in the very turn another one ended, WebKit (every iPhone) fulfils that promise all the same and keeps
// it so while the status says "loading". "Ready, then look again" then ran without a pause between its turns: the page stood
// still at 100 % of the processor, and the font it waited for could not come. Here a timer looks, one wait at a time: the
// page draws and answers in between, and a font that never comes costs one more measurement in MOST looks.
const EVERY = 100, MOST = 100;   // ms between two looks; the looks of one wait (10 s)

// -> wait(): called after a measurement; `again` runs once per wait, and only if a font was loading at the call
export function fontWait(again, fonts = globalThis.document?.fonts) {
  let waiting = false;
  const look = (left) => setTimeout(() => {
    if (left > 1 && fonts.status === "loading") return look(left - 1);
    waiting = false;
    again();
  }, EVERY);
  return () => {
    if (waiting || fonts?.status !== "loading") return;
    waiting = true;
    look(MOST);
  };
}
