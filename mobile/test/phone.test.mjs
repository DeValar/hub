import assert from "node:assert/strict";
import { test } from "node:test";

import { anewAfterRed, tree } from "../e2e/phone.mjs";

const failing = (stdout) => (...a) => {
  if (a.includes("cat")) return "<hierarchy/>";
  throw Object.assign(new Error("Command failed"), { status: 137, stdout });
};

test("a screen's dump written before uiautomator was killed is taken; one not written is not", () => {
  assert.equal(tree(failing("UI hierchary dumped to: /sdcard/hub-ui.xml\n")), "<hierarchy/>");
  assert.throws(() => tree(failing("ERROR: could not get idle state.\n")), /Command failed/);
});

test("the app starts anew after a red test alone: not after a green one, not for a step inside a test", async () => {
  const did = [];
  const after = (skip) => anewAfterRed({ skip, adb: (...a) => did.push(a.at(-1)),
    sleep: async (ms) => did.push(ms >= 5000 ? "saved" : "too soon"), relaunch: async () => did.push("start"),
    until: async (_, fn) => fn(), windowPage: async () => "", backToList: async () => did.push("list") });
  await after(false)({ name: "a", fullName: "a", passed: true });
  await after(false)({ name: "step", fullName: "a > step", passed: false });
  await after("no emulator")({ name: "a", fullName: "a", passed: false });
  assert.deepEqual(did, []);
  await after(false)({ name: "a", fullName: "a", passed: false });
  assert.deepEqual(did, ["collapse", "KEYCODE_HOME", "saved", "start", "list"]);
});
