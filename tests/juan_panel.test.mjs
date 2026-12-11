import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { createActions } from "../deska/community-panel/actions.mjs";

const manifest = JSON.parse(await readFile(new URL("../deska/community-panel/panel.json", import.meta.url)));
const id = "c74332ac-80cc-4a6a-9a34-3de83dbcb58a";

test("el registro público es idempotente y no presenta un estado de proyecto inventado", async () => {
  const database = new Map();
  const actions = createActions({
    keys: async () => [...database.keys()],
    get: async (key) => database.get(key),
    set: async (key, value) => database.set(key, value),
  });
  const request = { request_id: id, brief: "Conciliación", public: true };
  const writes = await Promise.all([
    actions.run("register_request", request),
    actions.run("register_request", request),
  ]);
  assert.deepEqual(writes.map((change) => change.ok), [true, true]);
  assert.equal((await actions.run("register_request", { ...request, public: false })).ok, false);
  assert.deepEqual(await actions.run("read_request", { request_id: id }), {
    found: true, brief: "Conciliación",
  });
  assert.equal((await actions.run("read_status", { request_id: id })).found, false);
  assert.deepEqual(await actions.run("list_apps", {}), { apps: [] });
});

test("la importación muestra estado, consumo y resultados del proyecto vinculado", async () => {
  const database = new Map();
  const actions = createActions({
    keys: async () => [...database.keys()],
    get: async (key) => database.get(key),
    set: async (key, value) => database.set(key, value),
    remove: async (key) => database.delete(key),
  });
  const project_id = "f772aadb-cd87-4a11-aee0-6d4f6fd353e4";
  const snapshot = {
    schema: 1, request_id: id, project_id, revision: 1, stage: "completed",
    events: [{ sequence: 1, stage: "completed", kind: "stage_changed" }],
    accepted_artifacts: ["ref-1"], error_code: "", checks: ["Aprobado"],
    model: "qwen3:1.7b", provider: "ollama", prompt_tokens: null, completion_tokens: 7, cost_usd: null,
  };
  await assert.rejects(actions.importSnapshot(snapshot));
  await actions.run("register_request", { request_id: id, brief: "Demo", public: true });
  await actions.importSnapshot(snapshot);
  await assert.rejects(actions.importSnapshot({ ...snapshot, revision: 0 }));
  const status = await actions.run("read_status", { request_id: id });
  assert.equal(status.stage, "completed");
  assert.equal(status.completion_tokens, "7");
  assert.equal(status.cost_usd, "");
  assert.equal(status.progress[0], "1 · completed · stage_changed");
  assert.deepEqual(await actions.run("list_apps", {}), { apps: [{ project_id, artifact_ref: "ref-1" }] });
  assert.equal(await actions.removeRequest(id), true);
  assert.deepEqual(await actions.run("list_apps", {}), { apps: [] });
  assert.equal(manifest.sdk, 8);
  assert.deepEqual(manifest.permissions, ["agent"]);
  assert.deepEqual(manifest.agent.actions.map(({ name }) => name),
                   ["register_request", "read_request", "read_status", "list_apps"]);
});
