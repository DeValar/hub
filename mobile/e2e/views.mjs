// The app's views as `adb shell dumpsys activity top` shows them, for the device test (android.e2e.mjs): whether a view
// of a class is on the screen. A view's flags say only its own visibility (V, I or G): one inside a gone or invisible
// parent is not on the screen, so every parent up to the window counts too. Only the app's own activities: another
// app's top activity (the launcher) is dumped beside it.

const VIEW = /^(\s*)([\w.$]+)\{[0-9a-f]+ ([VIG])/;

/** A view of the class (its full name) is shown in an activity of the package: it and all its parents are visible. */
export function shown(dump, pkg, cls) {
  let ours = false;
  const stack = [];   // [indent, visible] of the parents of the next line
  for (const line of dump.split("\n")) {
    const activity = /^\s*ACTIVITY (\S+)/.exec(line);
    if (activity) {
      ours = activity[1].startsWith(pkg + "/");
      stack.length = 0;
      continue;
    }
    const m = ours && VIEW.exec(line);
    if (!m) continue;
    const indent = m[1].length;
    while (stack.length && stack[stack.length - 1][0] >= indent) stack.pop();
    const visible = m[3] === "V" && stack.every(([, v]) => v);
    if (visible && m[2] === cls) return true;
    stack.push([indent, visible]);
  }
  return false;
}

/** Where to tap a text of a uiautomator dump: the middle of its bounds, as the words of `input tap`. */
export function middleOf(xml, text) {
  const m = new RegExp(`text="${text}"[^>]*bounds="\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]"`).exec(xml);
  if (!m) throw new Error(`"${text}" is not on the screen`);
  return [String((+m[1] + +m[3]) >> 1), String((+m[2] + +m[4]) >> 1)];
}
