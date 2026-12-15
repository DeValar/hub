// Screen grabs placed in the loading screen's wait by the system's log, for the device test (android.e2e.mjs). On a slow
// stand a capture through `adb exec-out screencap` takes 2–3 s, much of it the ~10 MB going over adb after the screen
// was grabbed: timed on the computer, a grab made early ends late. Here the device grabs into its own files and writes
// a line to its log before and after each grab; the window writes when its loading screen's count starts (LoadingView:
// "a wait starts", when LATE's timer is set on the window) and when the window is first drawn on the screen (HubWindow:
// "the window is on the screen"). All of them come from one `logcat -v monotonic` dump, on one clock, so a grab is
// placed in the wait without the computer's timings; the files are fetched afterwards.

const MARGIN = 0.05;  // s: a log line is stamped a moment after the event it tells
const SETTLE = 1.0;   // s after the window's first frame: its screen is surely drawn by then, on a slow stand too

/** The device-side loop: up to `count` grabs into `dir`/<n>.raw (about 10 MB each), a quarter second apart, for `seconds`
 *  of its clock; a log line (tag HubE2E) before and after each grab — after a failed one, its exit code instead, and its
 *  file goes (a full disk, a screen it may not take). */
export function script(dir, count, seconds) {
  return `n=0; end=$(( $(date +%s) + ${seconds} )); ` +
    `while [ $n -lt ${count} ] && [ $(date +%s) -lt $end ]; do log -t HubE2E "grab $n from"; ` +
    `screencap ${dir}/$n.raw; c=$?; if [ $c -eq 0 ]; then log -t HubE2E "grab $n to"; ` +
    `else log -t HubE2E "grab $n failed $c"; rm -f ${dir}/$n.raw; fi; n=$((n + 1)); sleep 0.25; done`;
}

/** The grabs that failed in the dump: [{ n, code }] (screencap's exit code). */
export function failures(log) {
  return [...log.matchAll(/^\s*\d+\.\d+\s.*HubE2E\s*: grab (\d+) failed (\d+)\s*$/gm)].map((m) => ({ n: +m[1], code: +m[2] }));
}

const stamp = (line) => +/^\s*(\d+\.\d+)\s/.exec(line)[1];

/** The grabs in a `logcat -v monotonic` dump: [{ n, from, to }] in seconds; one without its end is left out. */
export function grabs(log) {
  const from = new Map(), list = [];
  for (const line of log.split("\n")) {
    const m = /^\s*\d+\.\d+\s.*HubE2E\s*: grab (\d+) (from|to)\s*$/.exec(line);
    if (!m) continue;
    if (m[2] === "from") from.set(+m[1], stamp(line));
    else if (from.has(+m[1])) list.push({ n: +m[1], from: from.get(+m[1]), to: stamp(line) });
  }
  return list;
}

/** The loading screen's count of one window: the first window drawn on the screen in the dump (the one the test opened;
 *  each line names its screen), when it was, and when that screen's LATE last started before it (its first wait starts
 *  at the attach, before the first frame). A line of another window, earlier or later, is not read. */
export function wait(log) {
  const lines = log.split("\n").filter((l) => /^\s*\d+\.\d+\s/.test(l));
  const on = lines.find((l) => /: the window is on the screen \(screen [0-9a-f]+\)\s*$/.test(l));
  if (!on) return { screen: null, start: null, shown: null };
  const screen = /\(screen ([0-9a-f]+)\)/.exec(on)[1], shown = stamp(on);
  const starts = lines.filter((l) => l.includes(`: a wait starts (screen ${screen}),`)).map(stamp).filter((s) => s <= shown);
  return { screen, start: starts.length ? starts[starts.length - 1] : null, shown };
}

/** The grabs made wholly while the loading screen could be on the screen and its words could not: after the window's
 *  first frame, ended before LATE from the count's start. */
export function inWait(list, { start, shown }, late) {
  return list.filter((g) => g.from >= shown && g.to + MARGIN <= start + late / 1000);
}

/** Of those, the grabs that surely show the window's own screen: begun well after its first frame. */
export function settled(list, { shown }) {
  return list.filter((g) => g.from >= shown + SETTLE);
}
