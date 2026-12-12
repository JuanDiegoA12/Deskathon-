"""Trusted security requirements for generated applications."""

import re
from enum import StrEnum
from typing import Literal

from .contracts import Contract, SecurityControlId, SecurityEvidence, SecurityReport


CREDENTIALS = re.compile(
    r"-----BEGIN [A-Z0-9 -]*PRIVATE KEY-----"
    r"|\b(?:gh[pousr]_|github_pat_|sk-(?:proj-)?|gsk_|AKIA|ASIA)[A-Za-z0-9_-]{16,}"
    r"|[a-z][a-z0-9+.-]*://[^\s/@]+:[^\s/@]+@"
    r"""|\b(?:api[ _-]?key|password|passwd|token|secret|contrase(?:ñ|n)a)["']?\s*[=:]\s*["']?[^\s,;"'{}]{5,}""",
    re.IGNORECASE,
)


class Exposure(StrEnum):
    LOCAL = "local_process"
    NETWORK = "network_service"
    BROWSER = "browser"
    CONNECTED = "enterprise_connection"


class SecurityControl(Contract):
    id: SecurityControlId
    requirement: str


_CONTROLS = (
    SecurityControl(id="artifact_integrity", requirement="Manifiesto, README y pruebas. Sin credenciales conocidas ni cambios entre validación y entrega."),
    SecurityControl(id="input_boundary", requirement="Valida entradas y tamaños, rechaza datos ambiguos y rutas fuera del alcance. Evita comandos arbitrarios, sobrescrituras y errores con datos sensibles."),
    SecurityControl(id="web_access", requirement="Autenticación, autorización por usuario y recurso, sesiones seguras y CSRF cuando corresponda. Aísla datos y codifica salidas."),
    SecurityControl(id="network_boundary", requirement="Deniega red saliente por defecto, permite destinos explícitos y protege secretos. Aplica TLS y límites en despliegue remoto."),
    SecurityControl(id="extension_permissions", requirement="Limita permisos y dominios. Valida origen y mensajes. Evita ejecución remota y exposición de sesiones."),
    SecurityControl(id="erp_isolation", requirement="Aísla empresas y registros. Aplica permisos por rol y conserva una pista de auditoría."),
    SecurityControl(id="authorized_writes", requirement="Autoriza explícitamente cada escritura sensible y registra el cambio. Evita enviar declaraciones o modificar registros sin aprobación."),
    SecurityControl(id="financial_integrity", requirement="Usa aritmética decimal. Preserva claves, duplicados e insumos. Valida formatos y períodos y distingue divergencias de fallos técnicos con trazabilidad."),
    SecurityControl(id="csv_formula", requirement="Neutraliza fórmulas procedentes de campos no confiables en exportaciones CSV para hojas de cálculo."),
)
class ControlGuidance(Contract):
    id: SecurityControlId
    source: str
    formats: tuple[str, ...]
    applicability: str
    severity: Literal["high"]
    mechanism: str
    evidence: str
    limitation: str


_WEB = "OWASP ASVS 5.0.0"
_AI = "OWASP AISVS 1.01"
_ALL = ("cli", "script", "web_app", "extension", "erp_module", "integration")
_GUIDANCE = (
    ControlGuidance(id="artifact_integrity", source=f"{_WEB} / {_AI}", formats=_ALL,
                    applicability="Cada candidato exportable.", severity="high", mechanism="ZIP y SHA-256",
                    evidence="Validador técnico y coincidencia de huellas en entrega.",
                    limitation="La huella no evalúa la semántica ni sustituye un almacén privado."),
    ControlGuidance(id="input_boundary", source=f"{_WEB} / {_AI}", formats=_ALL,
                    applicability="Cada entrada del candidato.", severity="high", mechanism="Sondas negativas",
                    evidence="Rechazo independiente de valores inválidos o fuera de alcance.",
                    limitation="Se comprueban interfaces y casos enumerados."),
    ControlGuidance(id="web_access", source=_WEB, formats=("web_app",),
                    applicability="Identidad, sesión o recursos expuestos por HTTP.", severity="high",
                    mechanism="Identidades y sesiones independientes",
                    evidence="Acceso propio y denegación cruzada por cada frontera incluida en el caso.",
                    limitation="Un caso de login no cubre autorización ni aislamiento."),
    ControlGuidance(id="network_boundary", source=f"{_WEB} / {_AI}",
                    formats=("web_app", "extension", "erp_module", "integration"),
                    applicability="Comunicación fuera del proceso o herramienta con red.", severity="high",
                    mechanism="Destino autorizado y transporte aislado",
                    evidence="Restricciones observadas de comunicación y prueba de destinos permitidos.",
                    limitation="La configuración de egress real requiere evidencia del operador."),
    ControlGuidance(id="extension_permissions", source=f"{_WEB} / {_AI}", formats=("extension",),
                    applicability="Permisos o mensajes de extensión.", severity="high", mechanism="Manifest y mensajes",
                    evidence="Comparación de permisos, ámbitos y respuestas a mensajes.",
                    limitation="El manifest por sí solo no acredita el comportamiento del navegador."),
    ControlGuidance(id="erp_isolation", source=_WEB, formats=("erp_module",),
                    applicability="Lectura o escritura de datos de empresas o roles distintos.", severity="high",
                    mechanism="Sondas con roles y empresas aisladas", evidence="Denegación cruzada y acceso autorizado.",
                    limitation="Debe repetirse para el ERP y permisos desplegados."),
    ControlGuidance(id="authorized_writes", source=f"{_WEB} / {_AI}", formats=("erp_module", "integration"),
                    applicability="Efectos en sistemas conectados.", severity="high", mechanism="Observar antes y después",
                    evidence="Rechazo de escritura ajena y efecto previsto cuando está autorizada.",
                    limitation="Requiere un destino de prueba bajo control del operador."),
    ControlGuidance(id="financial_integrity", source="Timba M10", formats=_ALL,
                    applicability="Datos, cálculos o registros financieros.", severity="high",
                    mechanism="Oráculo determinista y propiedades", evidence="Casos de precisión, claves y multiplicidad.",
                    limitation="Los casos sintéticos no certifican resultados tributarios."),
    ControlGuidance(id="csv_formula", source=_WEB, formats=_ALL,
                    applicability="Exportación CSV para hojas de cálculo.", severity="high",
                    mechanism="Casos de salida con campos no confiables", evidence="Campos conservados sin fórmulas activas.",
                    limitation="Explicitar el consumidor esperado y la representación aceptada."),
)


def security_control_catalog() -> tuple[ControlGuidance, ...]:
    """Operator guidance kept outside the model's prompt and acceptance evidence."""
    return _GUIDANCE


_EXPOSURE = {
    "web_app": Exposure.NETWORK, "extension": Exposure.BROWSER,
    "erp_module": Exposure.CONNECTED, "integration": Exposure.CONNECTED,
}
_PER_FORMAT = {
    "web_app": ("web_access", "network_boundary"),
    "extension": ("extension_permissions", "network_boundary"),
    "erp_module": ("erp_isolation", "authorized_writes", "financial_integrity", "network_boundary"),
    "integration": ("authorized_writes", "network_boundary"),
}


class SecurityProfile(Contract):
    exposure: Exposure
    data_scope: str
    users: str
    target_system: str | None = None
    authorized_resource_count: int = 0
    operation_scope: str
    controls: tuple[SecurityControl, ...]

    @property
    def required_ids(self) -> set[SecurityControlId]:
        return {control.id for control in self.controls}


def profile_for(
    format: str, *, public: bool, target_system: str | None = None, resources: int = 0,
    extra: tuple[SecurityControlId, ...] = (),
) -> SecurityProfile:
    exposure = _EXPOSURE.get(format, Exposure.LOCAL)
    required = {"artifact_integrity", "input_boundary", *_PER_FORMAT.get(format, ()), *extra}
    return SecurityProfile(
        exposure=exposure, data_scope="public_inputs" if public else "restricted_by_default",
        users="local_operator" if exposure is Exposure.LOCAL else "least_privilege_roles",
        target_system=target_system, authorized_resource_count=resources,
        operation_scope="authorized_inputs_and_new_outputs",
        controls=tuple(control for control in _CONTROLS if control.id in required),
    )


def report_for(
    profile: SecurityProfile, observations: dict[SecurityControlId, SecurityEvidence], digests: dict[str, str],
) -> SecurityReport:
    rows = []
    for control in _CONTROLS:
        if control.id in profile.required_ids:
            rows.append(observations.get(control.id) or SecurityEvidence(
                control_id=control.id, applicable=True, severity="high", result="not_run",
                evidence="Falta una observación independiente aprobada.",
                limitation="La descripción del diseño y las pruebas del candidato no sustituyen una sonda del operador.",
            ))
        else:
            rows.append(SecurityEvidence(
                control_id=control.id, applicable=False, severity="high", result="not_applicable",
                evidence="Fuera del perfil de este candidato.",
                limitation="Recalcular si cambian la exposición o las operaciones.",
            ))
    return SecurityReport(controls=tuple(rows), artifact_digests=digests)


def security_approved(profile: SecurityProfile, report: SecurityReport | None, refs: list[str]) -> bool:
    if report is None or not refs or set(report.artifact_digests) != set(refs):
        return False
    scan_keys = {(scan.artifact_ref, scan.tool) for scan in report.scans}
    if len(scan_keys) != len(report.scans) or any(
        scan.blocks or report.artifact_digests.get(scan.artifact_ref) != scan.artifact_sha256
        for scan in report.scans
    ):
        return False
    by_id = {entry.control_id: entry for entry in report.controls}
    return (
        len(by_id) == len(report.controls)
        and profile.required_ids <= by_id.keys()
        and all(by_id[key].applicable and by_id[key].result == "passed" for key in profile.required_ids)
        and all(not entry.applicable or entry.result == "passed" for entry in report.controls)
    )
