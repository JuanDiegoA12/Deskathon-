const UUID = /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/;
const REF = /^[a-z0-9][a-z0-9._-]{0,159}$/i;
const STAGES = new Set(["queued", "researching", "designing", "building", "validating",
  "repairing", "completed", "failed", "cancelled"]);
const secret = /-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(sk-(?:proj-)?[\w-]{20,}|gsk_[\w-]{20,}|gh[pousr]_[\w]{20,})\b/;
const limit = 8;
const requestKey = (id) => "request/" + id;
const text = (value, max) => typeof value === "string" && value.length <= max;
const count = (value) => Number.isSafeInteger(value) && value >= 0;
const list = (value, max, valid) => Array.isArray(value) && value.length <= max && value.every(valid);

function isEvent(event) {
  return event && count(event.sequence) && STAGES.has(event.stage) &&
    text(event.kind, 120) && /^[a-z0-9][a-z0-9. :_/-]*$/i.test(event.kind);
}

function isSnapshot(value) {
  return value && value.schema === 1 && UUID.test(value.request_id) && UUID.test(value.project_id) &&
    count(value.revision) && STAGES.has(value.stage) && list(value.events, 25, isEvent) &&
    list(value.accepted_artifacts, 20, (ref) => typeof ref === "string" && REF.test(ref)) &&
    list(value.checks, 10, (check) => text(check, 200)) && text(value.error_code, 32) &&
    text(value.provider, 120) && text(value.model, 120) &&
    [value.prompt_tokens, value.completion_tokens].every((item) => item === null || count(item)) &&
    (value.cost_usd === null || (text(value.cost_usd, 30) && /^\d+(\.\d+)?(e[+-]?\d+)?$/i.test(value.cost_usd))) &&
    (value.stage === "completed" || value.accepted_artifacts.length === 0);
}

function statusView(snapshot) {
  return {
    found: Boolean(snapshot),
    project_id: snapshot?.project_id ?? "",
    stage: snapshot?.stage ?? "",
    progress: snapshot?.events.map(({ sequence, stage, kind }) => [sequence, stage, kind].join(" · ")) ?? [],
    accepted_artifacts: snapshot?.accepted_artifacts ?? [],
    error_code: snapshot?.error_code ?? "",
    checks: snapshot?.checks ?? [],
    provider: snapshot?.provider ?? "",
    model: snapshot?.model ?? "",
    prompt_tokens: String(snapshot?.prompt_tokens ?? ""),
    completion_tokens: String(snapshot?.completion_tokens ?? ""),
    cost_usd: snapshot?.cost_usd ?? "",
  };
}

export function createActions(storage) {
  let pending = Promise.resolve();
  const serial = (operation) => {
    const result = pending.then(operation);
    pending = result.catch(() => {});
    return result;
  };
  const requestIds = async () => (await storage.keys())
    .filter((key) => key.startsWith("request/")).map((key) => key.slice(8)).filter((id) => UUID.test(id));
  const record = (id) => UUID.test(id) ? storage.get(requestKey(id)) : Promise.resolve(null);
  const request = async (id) => {
    const stored = await record(id);
    return stored ? { request_id: stored.request_id, brief: stored.brief, public: true } : null;
  };

  const handlers = {
    register_request: (input) => serial(async () => {
      const { request_id, brief } = input;
      if (input.public !== true || !UUID.test(request_id) || !text(brief, 1200) || !brief.trim() || secret.test(brief)) {
        return { ok: false, error: "invalid" };
      }
      const stored = await request(request_id);
      if (stored) return stored.brief === brief.trim() ? { ok: true } : { ok: false, error: "conflict" };
      if ((await requestIds()).length >= limit) return { ok: false, error: "failed" };
      await storage.set(requestKey(request_id), { request_id, brief: brief.trim(), public: true });
      return { ok: true };
    }),
    read_request: async ({ request_id }) => {
      const stored = await request(request_id);
      return { found: Boolean(stored), brief: stored?.brief ?? "" };
    },
    read_status: async ({ request_id }) => statusView((await record(request_id))?.snapshot),
    list_apps: async () => {
      const ids = (await requestIds()).slice(0, limit);
      const records = await Promise.all(ids.map(record));
      const apps = records.map((item) => item?.snapshot).filter((item) => item?.stage === "completed")
        .flatMap((item) => item.accepted_artifacts.map((artifact_ref) => ({ project_id: item.project_id, artifact_ref })));
      return { apps: apps.slice(0, 100) };
    },
  };

  function importSnapshot(value) {
    return serial(async () => {
      if (!isSnapshot(value)) throw new Error("El archivo no tiene el formato de estado de Timba.");
      const stored = await record(value.request_id);
      if (!stored) throw new Error("El archivo no corresponde a una solicitud registrada.");
      const previous = stored.snapshot;
      if (previous && (previous.project_id !== value.project_id || previous.revision >= value.revision)) {
        throw new Error("El estado pertenece a otro proyecto o no tiene una revisión posterior.");
      }
      const { schema, request_id, project_id, revision, stage, events, accepted_artifacts,
        error_code, checks, provider, model, prompt_tokens, completion_tokens, cost_usd } = value;
      const snapshot = { schema, request_id, project_id, revision, stage,
        events: events.map(({ sequence, stage, kind }) => ({ sequence, stage, kind })),
        accepted_artifacts, error_code, checks, provider, model, prompt_tokens, completion_tokens, cost_usd };
      await storage.set(requestKey(request_id), { ...stored, snapshot });
    });
  }

  return {
    run: (action, input) => Object.hasOwn(handlers, action)
      ? handlers[action](input)
      : Promise.resolve({ ok: false, error: "invalid" }),
    request,
    requestIds,
    importSnapshot,
    removeRequest: (id) => serial(async () => {
      if (!(await record(id))) return false;
      await storage.remove(requestKey(id));
      return true;
    }),
  };
}
