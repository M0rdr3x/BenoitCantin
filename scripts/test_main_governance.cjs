// Tests the exact inline governance program with an offline GitHub mock.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const workflow = fs.readFileSync(path.join(__dirname, "../.github/workflows/main-governance.yml"), "utf8");
const marker = "          script: |\n";
assert.equal(workflow.split(marker).length, 2);
const lines = workflow.split(marker)[1].split("\n");
const code = [];
for (const line of lines) {
  if (line && !line.startsWith("            ")) break;
  code.push(line.slice(12));
}
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const run = new AsyncFunction("github", "context", "core", "process", "setTimeout", code.join("\n"));
const valid = { merged_at: "2026-01-01", base: { ref: "main" } };
const invalid = [{ merged_at: null, base: { ref: "main" } }, { merged_at: "2026-01-01", base: { ref: "other" } }];
async function scenario(responses, protectedRef = true) {
  let calls = 0, waits = 0, failed = 0, warnings = 0;
  const method = () => {};
  const github = {
    rest: { repos: { listPullRequestsAssociatedWithCommit: method } },
    paginate: async (fn, params) => {
      assert.equal(fn, method);
      assert.deepEqual(params, { owner: "fixture", repo: "fixture", commit_sha: "synthetic", per_page: 100 });
      const value = responses[Math.min(calls++, responses.length - 1)];
      if (value instanceof Error) throw value;
      return value;
    }
  };
  const core = { info() {}, warning() { warnings++; }, setFailed() { failed++; } };
  await run(github, { repo: { owner: "fixture", repo: "fixture" }, sha: "synthetic" }, core,
    { env: { GITHUB_REF_PROTECTED: String(protectedRef) } },
    (resolve, delay) => { assert.equal(delay, 5000); waits++; resolve(); });
  return { calls, waits, failed, warnings };
}
(async () => {
  assert.deepEqual(await scenario([[valid]]), { calls: 1, waits: 0, failed: 0, warnings: 0 });
  assert.deepEqual(await scenario([[], invalid, [valid]]), { calls: 3, waits: 2, failed: 0, warnings: 0 });
  assert.deepEqual(await scenario([invalid]), { calls: 6, waits: 5, failed: 1, warnings: 0 });
  assert.deepEqual(await scenario([[valid]], false), { calls: 1, waits: 0, failed: 0, warnings: 1 });
  assert.deepEqual(await scenario([[]]), { calls: 6, waits: 5, failed: 1, warnings: 0 });
  await assert.rejects(scenario([new Error("synthetic API failure")]), /synthetic API failure/);
  console.log("OK: six offline governance scenarios, no PR association bypass");
})().catch(error => { console.error(error); process.exitCode = 1; });
