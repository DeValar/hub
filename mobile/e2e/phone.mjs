// The phone itself for android.e2e.mjs: its screen as a tree of texts, and the app put back where a test found it.

/** The screen's tree of texts and bounds (native, so read from the system, not from a page). */
export function tree(adb) {
  try {
    adb("shell", "uiautomator", "dump", "/sdcard/hub-ui.xml");
  } catch (e) {   // killed at its own exit on a busy machine (137), the dump written and said so: it is as good
    if (!/dumped to: \/sdcard\/hub-ui\.xml/.test(e.stdout || "")) throw e;
  }
  return adb("shell", "cat", "/sdcard/hub-ui.xml");
}

/**
 * After each test: one that stopped half-way leaves the phone where it was (the launcher, a window, the shade open), and
 * every test after it would wait for an app that is not on the screen — the app starts anew at its list, so that one red
 * stays one. A step inside a test is left alone: the test itself is still going.
 */
export const anewAfterRed = ({ skip, adb, sleep, relaunch, until, windowPage, backToList }) => async (t) => {
  if (skip || t.passed || t.fullName !== t.name) return;
  try {
    adb("shell", "cmd", "statusbar", "collapse");
    adb("shell", "input", "keyevent", "KEYCODE_HOME");
    await sleep(6000);   // what the shell has just saved (the hub paired a moment ago) reaches the disk before it is stopped
    await relaunch();
    await until("the only hub's window", windowPage, 15000).catch(() => "");   // it opens by itself
    await backToList();
    console.log(`HUBE2E started anew after: ${t.name}`);
  } catch (e) {
    console.log(`HUBE2E not started anew after: ${t.name}: ${e.message}`);
  }
};
