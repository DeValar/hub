// How node's test runner reports a skip inside a test: the device test (e2e/android.e2e.mjs, "a slow first state") skips
// one of its checks when a slow device grabbed nothing to look at, and must still fail on anything after it. A skip of
// the test itself turns its later failures into a skip (node 22 and 24); a skip of a subtest skips only that subtest.
// The runner's own answer, in a child process, on the node that runs this file.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";

function run(body) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "hub-skip-"));
  try {
    const file = path.join(dir, "probe.test.mjs");
    fs.writeFileSync(file, `import assert from "node:assert/strict";\nimport { test } from "node:test";\n${body}\n`);
    // the child is a runner of its own, not a part of this one (NODE_TEST_CONTEXT would make it report to a parent)
    const env = { ...process.env };
    delete env.NODE_TEST_CONTEXT;
    const r = spawnSync(process.execPath, ["--test", "--test-reporter=tap", file], { env, encoding: "utf8", timeout: 60000 });
    const count = (what) => +(new RegExp(`^# ${what} (\\d+)$`, "m").exec(r.stdout)?.[1] ?? NaN);
    return { code: r.status, fail: count("fail"), skipped: count("skipped"), out: r.stdout + r.stderr };
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

test("a failure after a skipped subtest fails its test", () => {
  const r = run(`test("parent", async (t) => {
  await t.test("one check", (st) => { st.skip("nothing to look at"); });
  assert.fail("a later check of the parent");
});`);
  assert.equal(r.code, 1, r.out);
  assert.equal(r.fail, 1, r.out);
  assert.equal(r.skipped, 1, r.out);
});

test("a skipped subtest alone leaves its test green, and a failing subtest fails it", () => {
  const green = run(`test("parent", async (t) => {
  await t.test("one check", (st) => { st.skip("nothing to look at"); return; });
  assert.ok(true);
});`);
  assert.equal(green.code, 0, green.out);
  assert.equal(green.skipped, 1, green.out);
  const red = run(`test("parent", async (t) => {
  await t.test("one check", () => { assert.fail("seen"); });
  assert.ok(true);
});`);
  assert.equal(red.code, 1, red.out);
  assert.ok(red.fail >= 1, red.out);
});
