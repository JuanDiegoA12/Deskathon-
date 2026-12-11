import { createActions } from "./actions.mjs";

const deska = window.deska;
const ui = Object.fromEntries(["request", "brief", "public", "requests", "export", "remove",
  "snapshot", "status", "notice"].map((id) => [id, document.getElementById(id)]));
const tell = (message) => { ui.notice.textContent = message; };

if (deska) {
  setup().catch(() => tell("No se pudo conectar con el almacenamiento de Deska."));
} else {
  tell("Abre esta carpeta con Build a panel en Deska.");
}

async function setup() {
  const actions = createActions(deska.storage);
  const watchdog = setTimeout(() => tell("No se recibió respuesta del SDK de Deska."), 5000);
  let refreshTimer;
  let viewSequence = 0;

  async function renderStatus() {
    const sequence = ++viewSequence;
    const id = ui.requests.value;
    const state = id ? await actions.run("read_status", { request_id: id }) : null;
    if (sequence !== viewSequence) return;
    ui.export.disabled = !id;
    ui.remove.disabled = !id;
    ui.status.replaceChildren();
    if (!id) return;
    if (!state.found) {
      ui.status.textContent = "Solicitud guardada en el panel. Sin estado importado del orquestador.";
      return;
    }
    const line = (copy) => {
      const p = document.createElement("p");
      p.textContent = copy;
      ui.status.append(p);
    };
    line("Proyecto " + state.project_id + " · " + state.stage);
    if (state.error_code) line("Error " + state.error_code);
    if (state.provider || state.model) line([state.provider, state.model].filter(Boolean).join(" · "));
    line("Tokens de entrada: " + (state.prompt_tokens || "sin registro") +
      " · Salida: " + (state.completion_tokens || "sin registro") +
      " · Costo USD: " + (state.cost_usd || "sin registro"));
    const group = (title, values) => {
      if (!values.length) return;
      const heading = document.createElement("h3");
      heading.textContent = title;
      const list = document.createElement("ul");
      for (const value of values) {
        const item = document.createElement("li");
        item.textContent = value;
        list.append(item);
      }
      ui.status.append(heading, list);
    };
    group("Eventos", state.progress);
    group("Validación", state.checks);
    group("Aplicaciones aceptadas", state.accepted_artifacts);
  }

  async function renderRequests(selected = ui.requests.value) {
    const ids = await actions.requestIds();
    const records = (await Promise.all(ids.map(actions.request))).filter(Boolean);
    ui.requests.replaceChildren(new Option(records.length ? "Selecciona una solicitud" : "Sin solicitudes", ""));
    for (const item of records) {
      ui.requests.add(new Option(item.brief.slice(0, 90), item.request_id));
    }
    ui.requests.value = ids.includes(selected) ? selected : "";
    await renderStatus();
  }

  function refresh() {
    if (deska.place === "connector") return;
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(() => renderRequests().catch(() => tell("No se pudo actualizar el panel.")), 400);
  }

  deska.on("agent.action", async ({ callId, action, input }) => {
    try {
      const result = await actions.run(action, input);
      await deska.agent.respond(callId, result);
      if (action === "register_request" && result.ok) refresh();
    } catch (error) {
      if (action === "register_request") {
        await deska.agent.respond(callId, { ok: false, error: "failed" }).catch(() => {});
      }
      console.warn("Falló una acción del panel", error.code ?? "failed");
    }
  });

  const init = await deska.ready();
  clearTimeout(watchdog);
  if (init.place === "connector") return;
  deska.on("storage", ({ key }) => {
    if (key.startsWith("request/")) refresh();
  });

  ui.request.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const request_id = crypto.randomUUID();
      const result = await actions.run("register_request", {
        request_id, brief: ui.brief.value, public: ui.public.checked,
      });
      if (!result.ok) return tell("No se pudo guardar. Revisa el texto o quita una solicitud para liberar espacio.");
      ui.request.reset();
      await renderRequests(request_id);
      tell("Solicitud guardada en el panel.");
    } catch {
      tell("No se pudo guardar la solicitud.");
    }
  });
  ui.requests.addEventListener("change", () => renderStatus().catch(() => tell("No se pudo leer el estado.")));
  ui.export.addEventListener("click", async () => {
    try {
      const data = await actions.request(ui.requests.value);
      if (!data) return;
      const file = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      if (await deska.files.save(file, "timba-request-" + data.request_id + ".json")) tell("Solicitud exportada.");
    } catch {
      tell("No se pudo exportar la solicitud.");
    }
  });
  ui.remove.addEventListener("click", async () => {
    try {
      if (!await actions.removeRequest(ui.requests.value)) return;
      await renderRequests("");
      tell("Solicitud quitada del panel.");
    } catch {
      tell("No se pudo quitar la solicitud.");
    }
  });
  ui.snapshot.addEventListener("change", async () => {
    const file = ui.snapshot.files[0];
    if (!file) return;
    try {
      if (file.size > 256 * 1024) throw new Error("El archivo de estado supera 256 KiB.");
      const snapshot = JSON.parse(await file.text());
      await actions.importSnapshot(snapshot);
      await renderRequests(snapshot.request_id);
      tell("Estado importado.");
    } catch (error) {
      tell(error instanceof SyntaxError ? "El archivo no contiene JSON válido." : error.message);
    } finally {
      ui.snapshot.value = "";
    }
  });
  await renderRequests();
}
