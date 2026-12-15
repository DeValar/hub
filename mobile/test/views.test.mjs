import assert from "node:assert/strict";
import { test } from "node:test";

import { shown } from "../e2e/views.mjs";

const PKG = "com.example.app";
const LOADING = "com.example.app.hubview.LoadingView";

// a `dumpsys activity top` dump of one activity, its view hierarchy as the system prints it: two spaces a level
function dump(activity, views) {
  return [`TASK 10 id=7`, `  ACTIVITY ${activity} 1a2b3c pid=4242`, `    View Hierarchy:`,
    ...views.map(([depth, cls, flag]) => `      ${"  ".repeat(depth)}${cls}{${(depth + 10).toString(16)}ab ${flag}.E...... ........ 0,0-1080,2400}`)].join("\n");
}

const tree = (window, screen) => dump(`${PKG}/.MainActivity`, [
  [0, "com.android.internal.policy.DecorView", "V"],
  [1, "android.widget.FrameLayout", "V"],
  [2, "android.widget.FrameLayout", window],
  [3, "android.webkit.WebView", "V"],
  [3, LOADING, screen],
]);

test("a loading screen shown in a shown window is on the screen; gone or invisible is not", () => {
  assert.equal(shown(tree("V", "V"), PKG, LOADING), true);
  assert.equal(shown(tree("V", "G"), PKG, LOADING), false);
  assert.equal(shown(tree("V", "I"), PKG, LOADING), false);
});

test("a visible loading screen inside a hidden window is not on the screen", () => {
  assert.equal(shown(tree("G", "V"), PKG, LOADING), false);
  assert.equal(shown(tree("I", "V"), PKG, LOADING), false);
});

test("a sibling after a hidden window's subtree is judged by its own parents", () => {
  const d = dump(`${PKG}/.MainActivity`, [
    [0, "com.android.internal.policy.DecorView", "V"],
    [1, "android.widget.FrameLayout", "G"],
    [2, LOADING, "V"],
    [1, "android.widget.FrameLayout", "V"],
    [2, LOADING, "V"],
  ]);
  assert.equal(shown(d, PKG, LOADING), true);
});

test("only the package's own activities count: another app's top activity is dumped too", () => {
  const other = dump("com.other.launcher/.Home", [[0, "com.android.internal.policy.DecorView", "V"], [1, LOADING, "V"]]);
  assert.equal(shown(other, PKG, LOADING), false);
  assert.equal(shown(other + "\n" + tree("V", "G"), PKG, LOADING), false);
  assert.equal(shown(tree("V", "G") + "\n" + other, PKG, LOADING), false);
  assert.equal(shown("", PKG, LOADING), false);
});
