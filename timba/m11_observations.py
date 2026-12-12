"""Contracts for independent observations provided by an authorized deployment."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, JsonValue, StrictInt, StringConstraints, ValidationError, model_validator

from .contracts import Contract, ErrorCode, JsonData, RuntimeFailure, SecurityControlId, Sha256, Text
from .runtime.core import failure
from .specialized import SoftwareFormat


def _relative(value: str) -> str:
    if "\\" in value or ":" in value or any(ord(char) < 32 for char in value):
        raise ValueError("Usa una ruta relativa de artefacto.")
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise ValueError("Usa una ruta relativa de artefacto.")
    return value


def _route(value: str) -> str:
    if not value.startswith("/") or value.startswith("//") or any(
        char in "\\# " or ord(char) < 33 or ord(char) == 127 for char in value
    ):
        raise ValueError("La petición debe usar una ruta HTTP interna.")
    return value


RelativePath = Annotated[Text, StringConstraints(max_length=1024), AfterValidator(_relative)]
CapabilityId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
ObservationKind = Literal["process", "file", "http", "extension", "erp", "integration"]


class ProcessInput(Contract):
    kind: Literal["process"] = "process"
    entrypoint: RelativePath
    arguments: tuple[str, ...] = ()
    stdin: str = ""


class ProcessOutput(Contract):
    kind: Literal["process"] = "process"
    exit_code: Annotated[StrictInt, Field(ge=0, le=255)]
    stdout: str
    stderr: str


class FileInput(Contract):
    kind: Literal["file"] = "file"
    path: RelativePath
    media: Literal["json", "text", "sha256"]


class FileOutput(Contract):
    kind: Literal["file"] = "file"
    value: JsonValue


class HttpStep(Contract):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"] = "GET"
    path: Annotated[Text, StringConstraints(max_length=2048), AfterValidator(_route)]
    session: CapabilityId | None = None
    body: JsonValue = None


class HttpInput(Contract):
    kind: Literal["http"] = "http"
    steps: Annotated[tuple[HttpStep, ...], Field(min_length=1, max_length=30)]


class HttpResponse(Contract):
    status: Annotated[StrictInt, Field(ge=100, le=599)]
    body: JsonValue = None


class HttpOutput(Contract):
    kind: Literal["http"] = "http"
    responses: Annotated[tuple[HttpResponse, ...], Field(min_length=1, max_length=30)]


class ExtensionInput(Contract):
    kind: Literal["extension"] = "extension"
    manifest: RelativePath = "manifest.json"
    message: JsonData | None = None


class ExtensionOutput(Contract):
    kind: Literal["extension"] = "extension"
    manifest_version: Annotated[StrictInt, Field(ge=1)]
    permissions: tuple[Text, ...]
    domains: tuple[Text, ...]
    response: JsonValue = None


class ErpInput(Contract):
    kind: Literal["erp"] = "erp"
    target: Text
    company: CapabilityId
    actor: CapabilityId
    operation: CapabilityId
    parameters: JsonData


class ErpOutput(Contract):
    kind: Literal["erp"] = "erp"
    allowed: Literal[True, False]
    records: tuple[JsonData, ...]
    effects: tuple[JsonData, ...]
    result: JsonValue = None


class IntegrationInput(Contract):
    kind: Literal["integration"] = "integration"
    target: Text
    requests: Annotated[tuple[JsonData, ...], Field(min_length=1, max_length=30)]


class IntegrationOutput(Contract):
    kind: Literal["integration"] = "integration"
    responses: Annotated[tuple[JsonValue, ...], Field(min_length=1, max_length=30)]
    destinations: tuple[Text, ...]
    effects: tuple[JsonData, ...]


ObservationInput = Annotated[
    ProcessInput | FileInput | HttpInput | ExtensionInput | ErpInput | IntegrationInput,
    Field(discriminator="kind"),
]
ObservationOutput = Annotated[
    ProcessOutput | FileOutput | HttpOutput | ExtensionOutput | ErpOutput | IntegrationOutput,
    Field(discriminator="kind"),
]


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


class ObservationCase(Contract):
    name: Text
    capability: CapabilityId
    input: ObservationInput
    expected: ObservationOutput
    security_controls: tuple[SecurityControlId, ...] = ()

    @model_validator(mode="after")
    def valid_case(self):
        if self.input.kind != self.expected.kind:
            raise ValueError("La entrada y la expectativa deben usar el mismo mecanismo.")
        if "artifact_integrity" in self.security_controls:
            raise ValueError("El núcleo verifica la integridad del artefacto.")
        if isinstance(self.input, HttpInput) and len(self.input.steps) != len(self.expected.responses):
            raise ValueError("Cada petición HTTP debe tener una respuesta esperada.")
        if isinstance(self.input, IntegrationInput) and len(self.input.requests) != len(self.expected.responses):
            raise ValueError("Cada petición de integración debe tener una respuesta esperada.")
        if isinstance(self.input, FileInput):
            value = self.expected.value
            if self.input.media == "text" and not isinstance(value, str):
                raise ValueError("La observación de texto requiere una expectativa de texto.")
            if self.input.media == "sha256" and (
                not isinstance(value, str) or len(value) != 64 or any(char not in "0123456789abcdef" for char in value)
            ):
                raise ValueError("La comparación SHA-256 requiere una huella válida.")
        canonical_json(self.model_dump(mode="json"))
        return self


@dataclass(frozen=True)
class ObservationContext:
    operation_id: UUID
    project_id: UUID
    artifact_ref: str
    artifact_digest: str
    workspace: Path
    timeout_seconds: float


class ObservationEvidence(Contract):
    operation_id: UUID
    project_id: UUID
    artifact_ref: Text
    artifact_digest: Sha256
    value: ObservationOutput


@dataclass(frozen=True)
class Capability:
    id: CapabilityId
    revision: Text
    formats: tuple[SoftwareFormat, ...]
    kind: ObservationKind
    observe: Callable[[ObservationInput, ObservationContext], ObservationEvidence]


class ObservationRegistry:
    """Dispatches approved adapters. The expected output never crosses that boundary."""

    def __init__(self, capabilities: Iterable[Capability] = ()):
        self._capabilities: dict[str, Capability] = {}
        for capability in capabilities:
            if (
                not isinstance(capability, Capability) or capability.id in self._capabilities
                or not capability.formats or not capability.revision or not callable(capability.observe)
            ):
                raise ValueError("La capacidad debe tener un ID único, revisión, formatos y observador.")
            self._capabilities[capability.id] = capability

    def revision(self, case: ObservationCase, format: SoftwareFormat) -> str | None:
        capability = self._capabilities.get(case.capability)
        if capability is None or format not in capability.formats or capability.kind != case.input.kind:
            return None
        return capability.revision

    def matches(self, case: ObservationCase, format: SoftwareFormat, context: ObservationContext) -> bool:
        if self.revision(case, format) is None:
            raise failure(ErrorCode.UNAVAILABLE, "La capacidad de observación no está autorizada.")
        try:
            raw = self._capabilities[case.capability].observe(case.input.model_copy(deep=True), context)
        except RuntimeFailure as exc:
            raise failure(exc.failure.code, "No se pudo obtener la observación independiente.", exc.failure.retryable) from None
        except Exception:
            raise failure(ErrorCode.UNAVAILABLE, "No se pudo obtener la observación independiente.") from None
        try:
            payload = raw.model_dump() if isinstance(raw, ObservationEvidence) else raw
            evidence = ObservationEvidence.model_validate(payload)
            value = canonical_json(evidence.value.model_dump(mode="json"))
        except (ValidationError, ValueError, RecursionError):
            raise failure(ErrorCode.INVALID_OUTPUT, "La observación independiente tiene un formato inválido.") from None
        if (
            evidence.operation_id != context.operation_id or evidence.project_id != context.project_id
            or evidence.artifact_ref != context.artifact_ref or evidence.artifact_digest != context.artifact_digest
            or evidence.value.kind != case.input.kind
        ):
            raise failure(ErrorCode.INVALID_OUTPUT, "La observación no corresponde al candidato y caso vigentes.")
        return value == canonical_json(case.expected.model_dump(mode="json"))
