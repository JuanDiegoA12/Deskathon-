"use strict";

const examples = {
  ats: "Construye una herramienta para conciliar el Anexo Transaccional Simplificado (ATS) con los registros contables. Recibe insumos en formato tabular, cruza los comprobantes por identificador y genera un reporte de diferencias, duplicados y registros faltantes con trazabilidad al insumo.",
  extension: "Construye una extensión que organice comprobantes electrónicos obtenidos por medios autorizados, como archivos aportados por el usuario o una integración oficial aprobada. Debe validar el formato, identificar duplicados y exportar el detalle y las incidencias.",
  control: "Construye una herramienta de control interno para registrar revisiones, responsables y evidencias. Usa insumos autorizados, registra las observaciones por período y genera un reporte de hallazgos y acciones pendientes.",
  odoo: "Construye un módulo Odoo para dar seguimiento a la conciliación contable. Define los perfiles que pueden revisar o aprobar partidas, conserva el historial de cambios y agrega un reporte de partidas pendientes con filtros por período."
};

const agents = [
  { code: "AG01", role: "analyst", name: "Analista", stage: "analyzing", detail: "Define alcance y criterios." },
  { code: "AG02", role: "researcher", name: "Investigador", stage: "researching", detail: "Reúne evidencia y fuentes." },
  { code: "AG03", role: "architect", name: "Arquitecto", stage: "designing", detail: "Diseña la solución." },
  { code: "AG04", role: "builder", name: "Desarrollador", stage: "building", detail: "Construye y aplica reparaciones." },
  { code: "AG05", role: "validator", name: "Verificador", stage: "validating", detail: "Comprueba el resultado." }
];

const stages = new Map([
  ["queued", "En cola"], ["analyzing", "Análisis"], ["researching", "Investigación"],
  ["designing", "Diseño"], ["building", "Construcción"], ["validating", "Validación"],
  ["repairing", "Reparación"], ["completed", "Completado"], ["failed", "Fallido"],
  ["cancelled", "Cancelado"]
]);

const eventNames = new Map([
  ["project_created", "Solicitud guardada"], ["execution_requested", "Ejecución solicitada"],
  ["stage_started", "Etapa iniciada"], ["stage_completed", "Etapa completada"],
  ["repair_requested", "Reparación solicitada"], ["project_completed", "Proyecto completado"],
  ["project_failed", "Proyecto fallido"], ["project_cancelled", "Proyecto cancelado"],
  ["requirements_incomplete", "Información indispensable pendiente"]
]);

const formatNames = new Map([
  ["web_app", "Aplicación web"], ["extension", "Extensión"],
  ["erp_module", "Módulo ERP"], ["script", "Script de automatización"],
  ["cli", "Herramienta de línea de comandos"], ["integration", "Integración"]
]);
const approachNames = new Map([
  ["reuse", "Reutilizar software existente"], ["adapt", "Adaptar software existente"],
  ["integrate", "Integrar sistemas"], ["build", "Construir software nuevo"]
]);

const terminalStages = new Set(["completed", "failed", "cancelled"]);
const stageRoles = new Map(agents.map(agent => [agent.stage, agent.role]));
stageRoles.set("repairing", "builder");

const dateFormat = new Intl.DateTimeFormat("es-EC", { dateStyle: "medium", timeStyle: "short" });
const uuidPattern = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;
const pollDelay = 1800;
const ui = id => document.getElementById(id);
let view;
let runtimeRequest = 0;
let saving = false;
let accessToken;

function node(tag, className, content) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (content !== undefined) item.textContent = content;
  return item;
}

function text(id, content) {
  const item = ui(id);
  if (item.textContent !== content) item.textContent = content;
}

function show(id, visible) {
  ui(id).hidden = !visible;
}

function feedback(id, message, type = "info") {
  ui(id).dataset.type = type;
  text(id, message);
  show(id, Boolean(message));
}

function badge(item, label, state) {
  item.textContent = label;
  item.dataset.state = state;
  return item;
}

function formatDate(value) {
  const date = new Date(value);
  return value && !Number.isNaN(date.valueOf()) ? dateFormat.format(date) : "Fecha sin registrar";
}

function stageName(stage) {
  return stages.get(stage) || "Etapa desconocida";
}

function isDraft(project) {
  return project.stage === "queued" && !project.execution_requested;
}

function isActive(project) {
  return Boolean(project) && !isDraft(project) && !terminalStages.has(project.stage);
}

function projectLabel(project) {
  return isDraft(project) ? "Borrador" : stageName(project.stage);
}

function stateStyle(project) {
  if (project.stage === "completed") return "done";
  if (project.stage === "failed") return "error";
  if (project.stage === "cancelled") return "warning";
  return isDraft(project) ? "waiting" : "active";
}

function projectPath(projectView, suffix = "") {
  return `/projects/${encodeURIComponent(projectView.id)}${suffix}`;
}

class RequestError extends Error {
  constructor(status, payload) {
    const detail = payload?.detail;
    const message = typeof detail === "string" ? detail : detail?.message;
    super(message || `Timba respondió con el código HTTP ${status}.`);
    this.status = status;
  }
}

async function fetchLocal(path, { headers, signal, ...options } = {}) {
  const timeout = AbortSignal.timeout(12000);
  const sentToken = accessToken;
  const response = await fetch(path, {
    ...options,
    signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
    cache: "no-store",
    credentials: "omit",
    mode: "same-origin",
    redirect: "error",
    headers: { ...headers, ...(sentToken ? { Authorization: `Bearer ${sentToken}` } : {}) }
  });
  if (response.status === 401 && accessToken === sentToken) {
    lockWorkspace();
  }
  return response;
}

async function request(path, { method = "GET", body, signal } = {}) {
  const response = await fetchLocal(path, {
    method, signal,
    headers: { Accept: "application/json", ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) throw new RequestError(response.status, payload);
  return payload;
}

function lockWorkspace() {
  accessToken = undefined;
  stopView();
  view = null;
  show("contenido", false);
  text("access-identity", "");
  show("access-identity", false);
  show("access-lock", false);
  const dialog = ui("local-access");
  if (!dialog.open) dialog.showModal();
}

async function unlockWorkspace(event) {
  event.preventDefault();
  const submit = ui("access-submit");
  const input = ui("access-token");
  const token = input.value.trim();
  if (submit.disabled) return;
  if (!/^[A-Za-z0-9_-]{32,128}$/.test(token)) {
    feedback("access-feedback", "Revisa tu token de acceso.", "error");
    input.focus();
    return;
  }
  accessToken = token;
  submit.disabled = true;
  feedback("access-feedback", "");
  try {
    const identity = await request("/identity");
    text("access-identity", identity.profile === "multiuser" ? identity.name : "Acceso local");
    show("access-identity", true);
    show("access-lock", true);
    show("contenido", true);
    ui("local-access").close();
    stopView();
    view = null;
    navigate();
    ui(view?.screen === "library" ? "library-heading" : "workspace-heading").focus();
  } catch (error) {
    accessToken = undefined;
    feedback("access-feedback", errorText(error, "No se pudo comprobar el acceso a Timba."), "error");
    input.focus();
  } finally {
    input.value = "";
    submit.disabled = false;
  }
}

function errorText(error, fallback) {
  return error instanceof RequestError ? error.message : fallback;
}

function route() {
  const hash = window.location.hash;
  const projectId = hash.startsWith("#proyecto/") ? hash.slice("#proyecto/".length) : null;
  return {
    screen: hash === "#biblioteca" ? "library" : "workspace",
    id: uuidPattern.test(projectId) ? projectId.toLowerCase() : null
  };
}

function navigate() {
  if (window.location.hash === "#contenido" && view) return;
  const next = route();
  if (view && view.screen === next.screen && view.id === next.id) return;
  const focusHeading = Boolean(view);
  stopView();
  view = {
    ...next,
    controller: new AbortController(),
    project: null,
    runtime: null,
    events: [],
    after: -1,
    visibleEvents: 8,
    refreshing: null,
    libraryRequest: null,
    timer: null,
    mutating: false,
    execution: null,
    executionLoaded: false,
    findingsRevision: null,
    deliveryLoaded: false
  };
  const library = view.screen === "library";
  show("library-view", library);
  show("workspace-view", !library);
  ui("nav-library").toggleAttribute("aria-current", library);
  ui("nav-workspace").toggleAttribute("aria-current", !library);
  ui(library ? "nav-library" : "nav-workspace").setAttribute("aria-current", "page");
  document.title = library ? "Timba · Biblioteca" : "Timba · Espacio de trabajo";
  text("breadcrumb", library ? "Biblioteca" : "Espacio de trabajo");
  if (library) {
    loadLibrary(view);
  } else {
    resetWorkspace();
    renderWorkflow(view);
    if (view.id) refreshProject(view);
  }
  loadRuntime(view);
  if (focusHeading) {
    ui(library ? "library-heading" : "workspace-heading").focus();
    window.scrollTo(0, 0);
  }
}

function stopView() {
  if (!view) return;
  window.clearTimeout(view.timer);
  view.controller.abort();
}

function resetWorkspace() {
  const selectingProject = Boolean(view.id);
  show("compose", !selectingProject);
  show("new-project", selectingProject);
  show("project-details", selectingProject);
  show("project-badge", false);
  show("project-loading", selectingProject);
  show("project-retry", false);
  show("project-content", false);
  show("findings-panel", false);
  show("reload-findings", false);
  show("delivery-panel", false);
  show("execution-form", false);
  show("execution-record", false);
  text("workspace-heading", selectingProject ? "Detalle del proyecto" : "De la solicitud a la entrega");
  text("request-heading", selectingProject ? "Solicitud del proyecto" : "Nueva solicitud");
  text("request-description", selectingProject
    ? "Alcance guardado para este proyecto."
    : "Incluye el objetivo, los insumos disponibles y el resultado que necesitas.");
  text("execution-empty", selectingProject ? "Cargando configuración…" : "Guarda una solicitud para elegir sus recursos y permisos.");
  show("execution-empty", true);
  ui("resource-options").replaceChildren();
  ui("topic-options").replaceChildren();
  ui("execution-form").reset();
  ui("execution-record").replaceChildren();
  ui("findings-result").replaceChildren();
  ui("delivery-result").replaceChildren();
  for (const id of ["project-feedback", "execution-feedback", "events-feedback", "findings-feedback"]) feedback(id, "");
  renderEvents(view);
}

async function loadRuntime(current) {
  const serial = ++runtimeRequest;
  const applies = () => current === view && serial === runtimeRequest;
  reflectRuntime(null);
  ui("reload-runtime").disabled = true;
  try {
    const query = current.id ? `?project_id=${encodeURIComponent(current.id)}` : "";
    const runtime = await request(`/runtime${query}`, { signal: current.controller.signal });
    if (!applies()) return;
    if (typeof runtime?.available !== "boolean") throw new Error("Estado de ejecución inválido");
    current.runtime = runtime;
  } catch {
    if (!applies()) return;
    current.runtime = { available: false, message: "No se pudo consultar el motor de ejecución. Vuelve a intentarlo." };
  } finally {
    if (applies()) {
      ui("reload-runtime").disabled = false;
      reflectRuntime(current.runtime);
      if (current.project && !current.mutating) {
        if (isDraft(current.project)) renderOptions(current);
        else renderExecution(current);
      }
    }
  }
}

function reflectRuntime(runtime) {
  const known = Boolean(runtime);
  const available = Boolean(runtime?.available);
  const state = known ? (available ? "available" : "unavailable") : "loading";
  ui("runtime-indicator").dataset.state = state;
  ui("runtime-message").dataset.state = state;
  text("runtime-label", known ? (available ? "Motor disponible" : "Motor no disponible") : "Consultando motor");
  let message = "Consultando la disponibilidad del motor de ejecución…";
  if (known) {
    message = runtime.message || (available ? "Motor listo para recibir una solicitud." : "Motor no disponible.");
    if (!available) {
      message += " Puedes guardar la solicitud.";
      if (runtime.reason && runtime.reason !== "runtime_unconfigured") {
        message += " Después de corregirlo, reinicia Timba y consulta de nuevo.";
      }
    }
  }
  text("runtime-message", message);
  show("reload-runtime", known && !available);
}

function checkedValues(container) {
  return Array.from(ui(container).querySelectorAll("input:checked"), item => item.value);
}

function renderOptionList(container, values, checked, emptyMessage) {
  const list = ui(container);
  list.replaceChildren();
  if (values.length === 0) {
    list.append(node("p", "empty", emptyMessage));
    return;
  }
  for (const value of new Set(values)) {
    const option = node("label", "option");
    const control = node("input");
    control.type = "checkbox";
    control.value = value;
    control.checked = checked.includes(value);
    option.append(control, node("span", null, value));
    list.append(option);
  }
}

function renderOptions(current) {
  if (!current.runtime) return;
  const resources = current.runtime.resources?.map(resource => resource.id) ?? [];
  const topics = current.runtime.public_search_topics ?? [];
  const externalModel = current.runtime.model_is_local === false;
  const externalRunners = current.runtime.runners_are_local === false;
  const external = externalModel || externalRunners;
  renderOptionList("resource-options", resources, external ? [] : checkedValues("resource-options"), "Sin recursos ofrecidos.");
  renderOptionList("topic-options", topics, checkedValues("topic-options"), "Sin temas ofrecidos.");
  text("resource-help", external
    ? "Estos recursos requieren un modelo y ejecutores locales."
    : "Selecciona recursos disponibles para este proyecto.");
  show("permissions", external);
  show("model-permission", externalModel);
  show("runner-permission", externalRunners);
  show("public-permission", external);
  ui("authorize-model").required = externalModel;
  ui("authorize-runners").required = externalRunners;
  ui("confirm-public").required = external;
  const form = ui("execution-form");
  for (const input of form.querySelectorAll("input")) input.disabled = !current.runtime.available;
  for (const input of ui("resource-options").querySelectorAll("input")) input.disabled = external || !current.runtime.available;
  ui("start-project").disabled = !current.runtime.available || topics.length === 0;
  requireTopic();
  show("execution-record", false);
  show("execution-empty", false);
  show("execution-form", true);
}

function renderExecution(current) {
  const project = current.project;
  if (isDraft(project)) {
    if (current.runtime && ui("execution-form").hidden) renderOptions(current);
    return;
  }
  show("execution-empty", false);
  show("execution-form", false);
  show("execution-record", true);
  const record = ui("execution-record");
  record.replaceChildren();
  if (!project.execution_requested) {
    record.append(node("p", null, "El proyecto se guardó sin solicitar una ejecución."));
    return;
  }
  if (!current.executionLoaded || !current.execution) {
    const message = current.executionLoaded
      ? "No hay una configuración registrada para esta ejecución."
      : "Consultando la configuración registrada…";
    record.append(node("p", null, message));
    return;
  }
  const configuration = current.execution;
  const entries = [
    ["Recursos autorizados", configuration.resource_ids],
    ["Temas de búsqueda pública", configuration.public_search_topics],
    ["Modelo externo autorizado", configuration.authorize_external_model ? "Sí" : "No"],
    ["Ejecutores externos autorizados", configuration.authorize_external_runners ? "Sí" : "No"],
    ["Insumos públicos confirmados", configuration.public_input_confirmed ? "Sí" : "No"]
  ];
  const details = node("dl");
  for (const [label, value] of entries) {
    const definition = node("dd");
    if (Array.isArray(value) && value.length) {
      const list = node("ul");
      for (const item of value) list.append(node("li", null, item));
      definition.append(list);
    } else {
      definition.textContent = Array.isArray(value) ? "Ninguno" : value;
    }
    details.append(node("dt", null, label), definition);
  }
  record.append(details);
  if (isActive(project)) {
    const resume = node("button", "button button-secondary", "Reanudar ejecución");
    resume.id = "resume-project";
    resume.type = "button";
    resume.disabled = !current.runtime?.available || current.mutating;
    resume.addEventListener("click", () => changeProject(current, "start", configuration, resume));
    record.append(node("p", "resume-help", "Si la ejecución se interrumpió, reanúdala con la configuración guardada."), resume);
  }
}

async function readExecution(current) {
  if (current.executionLoaded || !current.project.execution_requested) return;
  try {
    const config = await request(projectPath(current, "/execution"), { signal: current.controller.signal });
    if (current !== view) return;
    current.execution = config;
    current.executionLoaded = true;
    feedback("execution-feedback", "");
    renderExecution(current);
  } catch (error) {
    if (current !== view) return;
    feedback("execution-feedback", errorText(error, "No se pudo consultar la configuración de ejecución."), "error");
  }
}

function renderProject(current, project) {
  const previous = current.project;
  if (previous && (project.revision < previous.revision || (
    project.revision === previous.revision && previous.execution_requested && !project.execution_requested
  ))) return;
  current.project = project;
  show("project-loading", false);
  show("project-retry", false);
  show("project-content", true);
  show("project-badge", true);
  badge(ui("project-badge"), projectLabel(project), stateStyle(project));
  text("project-brief", project.brief);
  text("project-id", project.id);
  text("project-updated", formatDate(project.updated_at));
  show("cancel-project", !terminalStages.has(project.stage));
  ui("cancel-project").disabled = current.mutating;
  if (project.error) {
    const message = typeof project.error === "string" ? project.error : project.error.message;
    feedback("project-error", message || projectLabel(project), project.stage === "failed" ? "error" : "info");
  } else {
    feedback("project-error", "");
  }
  if (!previous || previous.stage !== project.stage || previous.execution_requested !== project.execution_requested) {
    renderWorkflow(current);
    renderExecution(current);
  }
  show("delivery-panel", project.stage === "completed");
}

function eventRole(event) {
  if (event.data?.role === "repairer") return "builder";
  if (agents.some(agent => agent.role === event.data?.role)) return event.data.role;
  return stageRoles.get(event.stage);
}

function workflowStates(current) {
  const states = new Map();
  const project = current.project;
  for (const event of current.events) {
    const role = eventRole(event);
    if (event.kind === "stage_completed" && role && event.data?.role) states.set(role, "done");
    if (event.kind === "project_completed" && role === "validator") states.set(role, "done");
    if (event.kind === "repair_requested") states.set("validator", "warning");
    if (event.kind === "project_failed" || event.kind === "requirements_incomplete") {
      if (role) states.set(role, "error");
    }
  }
  if (project?.stage === "cancelled") {
    for (const agent of agents) {
      if (states.get(agent.role) !== "done") states.set(agent.role, "cancelled");
    }
  } else {
    const activeRole = stageRoles.get(project?.stage);
    if (activeRole) states.set(activeRole, "active");
  }
  return states;
}

function renderWorkflow(current) {
  const project = current.project;
  const list = ui("agent-steps");
  const states = workflowStates(current);
  const labels = { done: "Finalizó", active: "En curso", warning: "Observado", error: "Falló", waiting: "Pendiente", cancelled: "Cancelado" };
  list.replaceChildren();
  for (const [index, agent] of agents.entries()) {
    const state = states.get(agent.role) || "waiting";
    const item = node("li");
    item.dataset.state = state;
    if (state === "active") item.setAttribute("aria-current", "step");
    const marker = node("span", "step-marker", state === "done" ? "✓" : String(index + 1));
    marker.setAttribute("aria-hidden", "true");
    const details = node("div");
    const title = node("p", "step-title", agent.name);
    title.append(node("span", "agent-code", agent.code));
    details.append(title, node("p", "step-text", agent.detail));
    let label = labels[state];
    if (project?.stage === "repairing" && agent.role === "builder") label = "Reparando";
    if (project?.stage === "completed" && state === "waiting") label = "Sin registro";
    item.append(marker, details, badge(node("span", "badge"), label, state === "cancelled" ? "warning" : state));
    list.append(item);
  }
  const summary = project ? (isDraft(project) ? "Solicitud guardada y pendiente de inicio." : projectLabel(project))
    : (current.id ? "Consultando el estado del proyecto…" : "Aún no hay un proyecto seleccionado.");
  text("tracking-summary", project?.repairs ? `${summary} · Reparaciones registradas: ${project.repairs}` : summary);
}

function renderEvents(current) {
  const count = current.events.length;
  show("events-empty", count === 0);
  show("event-count", count > 0);
  show("event-list", count > 0);
  show("more-events", count > current.visibleEvents);
  show("reload-events", false);
  text("event-count", `${count} ${count === 1 ? "evento" : "eventos"}`);
  text("events-empty", current.id ? "Todavía no hay eventos registrados." : "Aquí aparecerán los eventos del proyecto.");
  const list = ui("event-list");
  list.replaceChildren();
  for (const event of current.events.slice(-current.visibleEvents).reverse()) {
    const item = node("li");
    const time = node("time", "event-time", formatDate(event.recorded_at));
    if (event.recorded_at) time.dateTime = event.recorded_at;
    const role = eventRole(event);
    const agent = agents.find(candidate => candidate.role === role);
    const details = [
      `#${event.sequence}`,
      stageName(event.stage),
      agent ? `${agent.code} ${agent.name}` : "",
      Number.isInteger(event.data?.attempt) ? `Intento ${event.data.attempt}` : "",
      event.data?.operation_id ? `Operación ${event.data.operation_id}` : "",
      event.data?.error_code || ""
    ].filter(Boolean);
    item.append(time, node("p", "event-title", eventNames.get(event.kind) || event.kind), node("p", "event-details", details.join(" · ")));
    list.append(item);
  }
}

async function readEvents(current) {
  let changed = false;
  try {
    let page;
    do {
      const path = projectPath(current, `/events?after=${current.after}&limit=100`);
      page = await request(path, { signal: current.controller.signal });
      if (current !== view) return;
      const events = page.filter(event => event.sequence > current.after);
      if (events.length === 0) break;
      current.events.push(...events);
      current.after = events[events.length - 1].sequence;
      changed = true;
    } while (page.length === 100);
    feedback("events-feedback", "");
    show("reload-events", false);
  } catch (error) {
    if (current !== view) return;
    feedback("events-feedback", errorText(error, "No se pudo actualizar el registro de actividad."), "error");
  } finally {
    if (current === view) {
      if (changed) {
        renderEvents(current);
        renderWorkflow(current);
      }
      show("reload-events", !ui("events-feedback").hidden);
    }
  }
}

function safeDownload(value) {
  if (typeof value !== "string" || !value) return null;
  try {
    const url = new URL(value, window.location.origin);
    return url.origin === window.location.origin && /^https?:$/.test(url.protocol) && !url.username && !url.password
      ? url.href : null;
  } catch {
    return null;
  }
}

async function downloadArtifact(url, signal) {
  const response = await fetchLocal(url, { signal, headers: { Accept: "application/octet-stream" } });
  if (!response.ok) throw new RequestError(response.status, await response.json().catch(() => null));

  const disposition = response.headers.get("Content-Disposition");
  const filename = /^attachment; filename="([A-Za-z0-9][A-Za-z0-9._-]{0,127})"$/.exec(disposition)?.[1];
  if (!filename || response.headers.get("Content-Type") !== "application/octet-stream") {
    throw new Error("El servidor no devolvió un adjunto válido.");
  }
  const objectUrl = URL.createObjectURL(await response.blob());
  const link = node("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

function resultGroup(heading, ...body) {
  const section = node("section", "delivery-group");
  section.append(node("h3", null, heading), ...body);
  return section;
}

function resultList(entries) {
  const list = node("ul", "delivery-list");
  for (const entry of entries) list.append(node("li", null, entry));
  return list;
}

function publicSourceLink(source) {
  try {
    const url = new URL(source.url);
    if (!/^https?:$/.test(url.protocol) || url.username || url.password) return null;
    const link = node("a", null, source.title);
    link.href = url.href;
    link.rel = "noreferrer";
    return link;
  } catch {
    return null;
  }
}

const securityStatuses = new Map([
  ["passed", "Aprobado"], ["failed", "Hallazgo"], ["not_run", "Sin comprobar"],
  ["not_applicable", "No aplica"]
]);

function appendSecurity(groups, security) {
  const controls = security?.controls ?? [];
  const checks = controls.filter(control => control.applicable).map(control =>
    `${control.control_id} · ${securityStatuses.get(control.result) || "Sin estado"} · ${control.evidence} ${control.limitation}`
  );
  if (checks.length) groups.push(resultGroup("Evidencia de seguridad", resultList(checks)));
  const scans = (security?.scans ?? []).flatMap(scan => [
    `${scan.tool} · ${securityStatuses.get(scan.status) || "Sin estado"} · ${scan.evidence}`,
    ...scan.findings.map(finding => `${finding.rule_id} · ${finding.severity}${finding.path ? " · " + finding.path : ""}`)
  ]);
  if (scans.length) groups.push(resultGroup("Escáneres y hallazgos", resultList(scans)));
}

function renderFindings(findings) {
  const groups = [];
  if (findings.missing_information.length) {
    groups.push(resultGroup("Información pendiente", resultList(findings.missing_information)));
  }
  if (findings.research) {
    const { status, sources } = findings.research;
    const list = node("ul", "delivery-list");
    for (const source of sources) {
      const item = node("li");
      const provenance = source.verification === "source_read" ? "Fuente leída" : "Resultado de búsqueda";
      item.append(publicSourceLink(source) || node("span", null, source.title), document.createTextNode(` · ${provenance}`));
      list.append(item);
    }
    const empty = status === "not_available" ? "La investigación no estuvo disponible." : "La investigación no registró fuentes.";
    groups.push(resultGroup("Fuentes de investigación", sources.length ? list : node("p", "empty", empty)));
  }
  if (findings.design) {
    const { format, approach, summary, deliverables } = findings.design;
    const decision = [formatNames.get(format), approachNames.get(approach)].filter(Boolean).join(" · ");
    groups.push(resultGroup("Solución propuesta", node("p", "result-copy", decision),
      node("p", "result-copy", summary), resultList(deliverables)));
    const controls = findings.design.security_profile?.controls ?? [];
    if (controls.length) {
      groups.push(resultGroup("Requisitos de seguridad", resultList(controls.map(control => control.requirement))));
    }
    const criteria = findings.design.acceptance_criteria ?? [];
    if (criteria.length) {
      groups.push(resultGroup("Criterios públicos de aceptación", resultList(
        criteria.map(criterion => `${criterion.id} · ${criterion.description} · ${criterion.verification}`)
      )));
    }
  }
  if (findings.validation_checks.length) {
    groups.push(resultGroup("Comprobaciones registradas", resultList(findings.validation_checks)));
  }
  appendSecurity(groups, {...findings.security, scans: findings.scans ?? findings.security?.scans});
  ui("findings-result").replaceChildren(...groups);
  show("findings-panel", groups.length > 0);
}

async function readFindings(current) {
  const { revision, stage } = current.project;
  if (stage === "queued" || current.findingsRevision === revision) return;
  try {
    const findings = await request(projectPath(current, "/findings"), { signal: current.controller.signal });
    if (current !== view) return;
    renderFindings(findings);
    current.findingsRevision = revision;
    feedback("findings-feedback", "");
    show("reload-findings", false);
  } catch (error) {
    if (current !== view) return;
    feedback("findings-feedback", errorText(error, "No se pudieron consultar los hallazgos del proyecto."), "error");
    show("findings-panel", true);
    show("reload-findings", true);
  }
}

function renderDelivery(delivery, current) {
  const content = ui("delivery-result");
  const criteria = node("ul", "delivery-list");
  for (const criterion of delivery.criteria) {
    const verification = typeof criterion.verification === "string" && criterion.verification
      ? ` · ${criterion.verification}` : "";
    const item = node("li");
    item.append(node("strong", null, criterion.id), document.createTextNode(` · ${criterion.description}${verification}`));
    criteria.append(item);
  }
  const checks = resultList(delivery.checks);
  const artifacts = node("ul", "deliverable-list");
  let downloadable = false;
  for (const artifact of delivery.artifacts) {
    const item = node("li");
    item.append(node("span", null, artifact.ref));
    const url = safeDownload(artifact.download_url);
    if (url) {
      downloadable = true;
      const button = node("button", "button button-secondary", "Descargar");
      button.type = "button";
      button.setAttribute("aria-label", `Descargar ${artifact.ref}`);
      const status = node("span", "feedback");
      status.setAttribute("role", "status");
      status.hidden = true;
      button.addEventListener("click", async () => {
        button.disabled = true;
        status.hidden = true;
        try {
          await downloadArtifact(url, current.controller.signal);
        } catch (error) {
          if (current === view) {
            status.textContent = errorText(error, "No se pudo descargar el archivo. Vuelve a intentarlo.");
            status.dataset.type = "error";
            status.hidden = false;
          }
        } finally {
          button.disabled = false;
        }
      });
      item.append(button, status);
    } else {
      item.append(badge(node("span", "badge"), "Solo referencia", "waiting"));
    }
    artifacts.append(item);
  }
  const groups = [
    resultGroup("Archivos", artifacts.childElementCount ? artifacts : node("p", "empty", "No hay archivos publicados."))
  ];
  if (downloadable) {
    groups.push(resultGroup("Cómo usar la entrega", node("p", "result-copy",
      "Descarga el archivo y descomprímelo si es un ZIP. Si incluye un README, ábrelo para consultar las instrucciones del proyecto.")));
  }
  groups.push(
    resultGroup("Criterios de aceptación", criteria.childElementCount ? criteria : node("p", "empty", "No hay criterios registrados.")),
    resultGroup("Comprobaciones", checks.childElementCount ? checks : node("p", "empty", "No hay comprobaciones registradas."))
  );
  appendSecurity(groups, delivery.security);
  content.replaceChildren(...groups);
}

async function readDelivery(current) {
  if (current.project.stage !== "completed" || current.deliveryLoaded) return;
  const content = ui("delivery-result");
  content.replaceChildren(node("p", "empty", "Cargando entrega…"));
  try {
    const delivery = await request(projectPath(current, "/delivery"), { signal: current.controller.signal });
    if (current !== view) return;
    renderDelivery(delivery, current);
    current.deliveryLoaded = true;
  } catch (error) {
    if (current !== view) return;
    const line = node("p", "feedback", errorText(error, "No se pudo consultar la entrega."));
    line.dataset.type = "error";
    line.setAttribute("role", "status");
    const button = node("button", "button button-text", "Volver a consultar la entrega");
    button.type = "button";
    button.addEventListener("click", () => refreshProject(current));
    content.replaceChildren(line, button);
  }
}

function refreshProject(current) {
  if (current.refreshing || current.mutating) return current.refreshing;
  window.clearTimeout(current.timer);
  current.refreshing = (async () => {
    try {
      const project = await request(projectPath(current), { signal: current.controller.signal });
      if (current !== view) return;
      feedback("project-feedback", "");
      renderProject(current, project);
      await Promise.all([readEvents(current), readExecution(current), readFindings(current), readDelivery(current)]);
    } catch (error) {
      if (current !== view) return;
      show("project-loading", false);
      show("project-retry", true);
      feedback("project-feedback", errorText(error, "No se pudo consultar el proyecto."), "error");
    } finally {
      current.refreshing = null;
      if (current === view && !current.mutating && isActive(current.project)) {
        current.timer = window.setTimeout(() => refreshProject(current), pollDelay);
      }
    }
  })();
  return current.refreshing;
}

function allowedOptions(current) {
  const { runtime } = current;
  const resourceIds = new Set(runtime.resources?.map(resource => resource.id));
  const topics = new Set(runtime.public_search_topics);
  return {
    resource_ids: checkedValues("resource-options").filter(id => resourceIds.has(id)),
    public_search_topics: checkedValues("topic-options").filter(topic => topics.has(topic)),
    authorize_external_model: runtime.model_is_local === false && ui("authorize-model").checked,
    authorize_external_runners: runtime.runners_are_local === false && ui("authorize-runners").checked,
    public_input_confirmed: (runtime.model_is_local === false || runtime.runners_are_local === false) && ui("confirm-public").checked
  };
}

async function changeProject(current, action, body, button = ui(action === "start" ? "start-project" : "cancel-project")) {
  if (!current.project || current.mutating) return;
  const output = action === "start" ? "execution-feedback" : "project-feedback";
  let message = "";
  current.mutating = true;
  window.clearTimeout(current.timer);
  button.disabled = true;
  feedback(output, action === "start" ? "Solicitando inicio…" : "Solicitando cancelación…");
  try {
    await current.refreshing;
    if (current !== view) return;
    const project = await request(projectPath(current, `/${action}`), {
      method: "POST",
      body,
      signal: current.controller.signal
    });
    if (current !== view) return;
    renderProject(current, project);
  } catch (error) {
    if (current !== view) return;
    message = errorText(error, action === "start" ? "No se pudo iniciar la ejecución." : "No se pudo cancelar el proyecto.");
  } finally {
    current.mutating = false;
    if (current === view) {
      button.disabled = action === "start" && (!current.runtime?.available || (isDraft(current.project) && !current.runtime.public_search_topics?.length));
      const resume = ui("resume-project");
      if (resume) resume.disabled = !current.runtime?.available;
      if (!message) feedback(output, "");
      const refreshing = refreshProject(current);
      if (message) {
        await refreshing;
        if (current === view) feedback(output, message, "error");
      }
    }
  }
}

function requireTopic() {
  const firstTopic = ui("topic-options").querySelector("input");
  if (firstTopic) firstTopic.required = checkedValues("topic-options").length === 0;
}

async function saveBrief(event) {
  event.preventDefault();
  if (saving) return;
  const briefControl = ui("brief");
  const brief = briefControl.value.trim();
  if (!brief) {
    feedback("brief-feedback", "Escribe una solicitud antes de guardarla.", "error");
    briefControl.focus();
    return;
  }
  const current = view;
  saving = true;
  ui("save-brief").disabled = true;
  feedback("brief-feedback", "Guardando solicitud…");
  try {
    const project = await request("/projects", { method: "POST", body: { brief, defer_start: true } });
    if (!uuidPattern.test(project?.id)) throw new Error("Identificador de proyecto inválido");
    if (current !== view) return;
    briefControl.value = "";
    feedback("brief-feedback", "");
    window.location.hash = `proyecto/${project.id}`;
  } catch (error) {
    if (current !== view) return;
    feedback("brief-feedback", errorText(error, "No se pudo guardar la solicitud. Consulta la biblioteca o vuelve a intentarlo."), "error");
  } finally {
    saving = false;
    ui("save-brief").disabled = false;
  }
}

function renderLibrary(projects) {
  const list = ui("library-list");
  list.replaceChildren();
  const sorted = [...projects].sort((first, second) => second.updated_at.localeCompare(first.updated_at));
  for (const project of sorted) {
    if (!uuidPattern.test(project.id)) continue;
    const item = node("li");
    const link = node("a");
    link.href = `#proyecto/${project.id}`;
    const textContent = node("div");
    const brief = project.brief.split("\n")[0];
    const title = brief.length > 135 ? `${brief.slice(0, 132)}…` : brief;
    const date = node("time", "library-date", formatDate(project.updated_at));
    date.dateTime = project.updated_at;
    textContent.append(node("span", "library-title", title), date);
    const arrow = node("span", "library-arrow", "→");
    arrow.setAttribute("aria-hidden", "true");
    link.append(textContent, badge(node("span", "badge"), projectLabel(project), stateStyle(project)), arrow);
    item.append(link);
    list.append(item);
  }
  const total = list.childElementCount;
  text("library-summary", total ? `${total} ${total === 1 ? "proyecto" : "proyectos"}` : "Aún no hay solicitudes guardadas.");
  show("library-list", total > 0);
}

function loadLibrary(current) {
  if (current.libraryRequest) return;
  ui("reload-library").disabled = true;
  text("library-summary", "Cargando biblioteca…");
  show("library-list", false);
  current.libraryRequest = (async () => {
    try {
      const projects = await request("/projects", { signal: current.controller.signal });
      if (current === view) renderLibrary(projects);
    } catch (error) {
      if (current === view) text("library-summary", errorText(error, "No se pudo cargar la biblioteca."));
    } finally {
      current.libraryRequest = null;
      if (current === view) ui("reload-library").disabled = false;
    }
  })();
}

document.querySelector(".skip-link").addEventListener("click", event => {
  event.preventDefault();
  ui("contenido").focus();
});

for (const button of document.querySelectorAll("[data-example]")) {
  button.addEventListener("click", () => {
    const control = ui("brief");
    control.value = examples[button.dataset.example];
    feedback("brief-feedback", "");
    control.focus();
  });
}

ui("local-access").addEventListener("cancel", event => event.preventDefault());
ui("access-form").addEventListener("submit", unlockWorkspace);
ui("access-lock").addEventListener("click", lockWorkspace);
ui("brief-form").addEventListener("submit", saveBrief);
ui("execution-form").addEventListener("submit", event => {
  event.preventDefault();
  if (view.project && isDraft(view.project) && view.runtime?.available) changeProject(view, "start", allowedOptions(view));
});
ui("topic-options").addEventListener("change", requireTopic);
ui("cancel-project").addEventListener("click", () => changeProject(view, "cancel"));
ui("reuse-brief").addEventListener("click", () => {
  ui("brief").value = view.project.brief;
  feedback("brief-feedback", "");
  window.location.hash = "solicitud";
  navigate();
  ui("brief").focus();
});
ui("reload-runtime").addEventListener("click", () => loadRuntime(view));
ui("reload-project").addEventListener("click", () => refreshProject(view));
ui("reload-events").addEventListener("click", () => refreshProject(view));
ui("reload-findings").addEventListener("click", () => refreshProject(view));
ui("reload-library").addEventListener("click", () => loadLibrary(view));
ui("more-events").addEventListener("click", () => {
  view.visibleEvents += 8;
  renderEvents(view);
  show("reload-events", !ui("events-feedback").hidden);
  if (ui("more-events").hidden) {
    ui("event-list").tabIndex = -1;
    ui("event-list").focus();
  }
});

window.addEventListener("hashchange", navigate);
navigate();
