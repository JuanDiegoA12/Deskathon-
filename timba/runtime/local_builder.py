"""Generate bounded Python candidates through a local, pinned Ollama model."""

import argparse
import hashlib
import json
import logging
import os
import re
import sys
from decimal import Decimal
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from timba.contracts import BuildRequest, BuildResponse, Contract, ErrorCode, RuntimeFailure
from timba.runtime.artifacts import ArtifactStore, artifact_files, safe_path
from timba.runtime.core import Operations, failure, remaining
from timba.runtime.models import ModelCall, Ollama, Usage
from timba.runtime.validation import Manifest
from timba.security import CREDENTIALS

_LOG = logging.getLogger(__name__)
_DEFAULT_MODEL = "qwen3:1.7b"
_APPROVED_MODELS = {
    _DEFAULT_MODEL: "8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7",
    "qwen2.5-coder:3b": "f72c60cabf6237b07f6e632b2c48d533cef25eda2efbd34bed21c5e9c01e6225",
}
_FILE_BYTES = 16 * 1024
_PACKAGE_BYTES = 32 * 1024
_PROMPT_BYTES = 6000
_ALLOWED_SUFFIXES = {".py", ".md", ".json"}
_PORTABLE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*(?:/[a-zA-Z0-9][a-zA-Z0-9_.-]*)*")
_RESERVED = {"timba.json", "opencode.json", "opencode.jsonc", "agents.md"}
_SYSTEM = (
    "Genera un proyecto Python pequeño a partir de la especificación. Devuelve un único objeto JSON "
    "con manifest y files. En manifest indica entrypoint, readme, tests y dependencies. "
    "En files incluye el contenido completo de cada archivo, incluidas las pruebas pytest y el README. "
    "Usa rutas relativas. No incluyas timba.json en files: Timba lo crea a partir de manifest. "
    "No uses herramientas, secretos, red ni instalación de paquetes. "
    "Si recibes previous_files, corrige los defectos que indica specification antes de devolver el paquete."
)


class _GeneratedFile(Contract):
    path: Annotated[str, Field(min_length=1, max_length=160)]
    content: Annotated[str, Field(min_length=1, max_length=_FILE_BYTES)]


class _GeneratedPackage(Contract):
    manifest: Manifest
    files: Annotated[list[_GeneratedFile], Field(min_length=3, max_length=8)]


class LocalBuildReport(Usage):
    engine: Literal["ollama"] = "ollama"
    model: Literal["qwen3:1.7b", "qwen2.5-coder:3b"]
    request_sha256: str
    files: dict[str, str]
    generation_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    backend_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Campos JSON duplicados.")
        result[key] = value
    return result


def _candidate_files(text: str) -> dict[str, bytes]:
    try:
        if len(text.encode()) > 2 * _PACKAGE_BYTES:
            raise ValueError
        package = _GeneratedPackage.model_validate(json.loads(text, object_pairs_hook=_unique_fields), strict=True)
        manifest = package.manifest
        files: dict[str, bytes] = {}
        seen = set()
        for item in package.files:
            name = item.path
            portable = PurePosixPath(name)
            if (not _PORTABLE.fullmatch(name) or portable.suffix not in _ALLOWED_SUFFIXES
                    or portable.name.casefold() in _RESERVED or name.casefold() in seen
                    or CREDENTIALS.search(name) or CREDENTIALS.search(item.content)):
                raise ValueError
            data = item.content.encode("utf-8")
            if len(data) > _FILE_BYTES or not item.content.strip() or "\0" in item.content:
                raise ValueError
            files[name] = data
            seen.add(name.casefold())
        for name in files:
            if any(parent.as_posix().casefold() in seen for parent in PurePosixPath(name).parents):
                raise ValueError
        python_files = (manifest.entrypoint, *manifest.tests)
        if (len(set(python_files)) != len(python_files)
                or any(name not in files or not name.endswith(".py") for name in python_files)
                or manifest.readme not in files or not manifest.readme.endswith(".md")):
            raise ValueError
        manifest_json = manifest.model_dump_json(indent=2)
        if CREDENTIALS.search(manifest_json):
            raise ValueError
        files["timba.json"] = (manifest_json + "\n").encode()
        if sum(map(len, files.values())) > _PACKAGE_BYTES:
            raise ValueError
        return files
    except (ValueError, RecursionError):
        raise failure(ErrorCode.INVALID_OUTPUT, "Ollama devolvió un paquete Python inválido o fuera de los límites.") from None


class OllamaBuildRunner:
    """Use the existing loopback provider and publish source for sandbox-only testing."""

    def __init__(self, store: ArtifactStore, ollama: Ollama):
        if ollama.model not in _APPROVED_MODELS:
            raise ValueError("El motor local requiere un modelo aprobado.")
        self.store = store
        self.ollama = ollama
        self.operations = Operations()

    @classmethod
    def from_env(cls, store: ArtifactStore):
        if os.getenv("FREE_ONLY", "true") != "true" or Decimal(os.getenv("MAX_COST_USD", "0")) != 0:
            raise ValueError("El motor local requiere presupuesto cero.")
        return cls(store, Ollama(os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                                  os.getenv("OLLAMA_MODEL", _DEFAULT_MODEL)))

    def build(self, request: BuildRequest) -> BuildResponse:
        deadline = monotonic() + min(request.timeout_seconds, 300)
        return self.operations.run(
            request, request.operation_id, deadline, lambda: self._build(request, deadline),
        )

    def report(self, project_id: UUID, ref: str) -> LocalBuildReport:
        workspace = self.store.resolve(project_id, ref)
        try:
            receipt = safe_path(workspace.parent, f".ollama-{ref}.json")
            with receipt.open("rb") as stream:
                data = stream.read(_PACKAGE_BYTES + 1)
            report = LocalBuildReport.model_validate_json(data)
            actual = {path.relative_to(workspace).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                      for path in artifact_files(workspace)}
            if len(data) > _PACKAGE_BYTES or actual != report.files:
                raise ValueError
            return report
        except (OSError, ValueError):
            raise failure(ErrorCode.INVALID_OUTPUT, "La evidencia de origen del candidato local no es válida.") from None

    def _prompt(self, request: BuildRequest) -> tuple[str, dict[str, bytes]]:
        if len(request.previous_artifacts) > 1:
            raise failure(ErrorCode.INVALID_INPUT, "El motor local admite una referencia previa por reparación.")
        data = {}
        previous: dict[str, bytes] = {}
        if request.previous_artifacts:
            workspace = self.store.resolve(request.project_id, request.previous_artifacts[0])
            paths = artifact_files(workspace)
            try:
                if sum(path.stat().st_size for path in paths) > _PROMPT_BYTES:
                    raise failure(ErrorCode.INVALID_INPUT, "El candidato previo supera el límite de contexto local.")
                previous = {path.relative_to(workspace).as_posix(): path.read_bytes() for path in paths}
                data["previous_files"] = {name: content.decode("utf-8") for name, content in previous.items()}
            except (OSError, UnicodeError):
                raise failure(ErrorCode.INVALID_INPUT, "El candidato previo debe contener archivos de texto.") from None
        # Put the new specification after the candidate so repair instructions
        # are the last input, rather than priming the model to copy old files.
        data["specification"] = request.specification
        prompt = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        if len(prompt.encode()) > _PROMPT_BYTES or CREDENTIALS.search(prompt):
            raise failure(ErrorCode.INVALID_INPUT, "La solicitud supera el contexto local o contiene una credencial.")
        return prompt, previous

    def _build(self, request: BuildRequest, deadline: float) -> BuildResponse:
        request_data = json.dumps(request.model_dump(mode="json"), sort_keys=True, allow_nan=False)
        fingerprint = hashlib.sha256(request_data.encode()).hexdigest()
        project = self.store.project(request.project_id)
        ref = str(request.operation_id)
        destination = safe_path(project, ref)
        receipt = safe_path(project, f".ollama-{ref}.json")
        model = self.ollama.model
        if destination.exists() or receipt.exists():
            if not destination.is_dir() or not receipt.is_file():
                raise failure(ErrorCode.UNAVAILABLE, "Hay una operación previa sin candidato local verificable.")
            report = self.report(request.project_id, ref)
            if report.request_sha256 != fingerprint or report.model != model:
                raise failure(ErrorCode.INVALID_INPUT, "El identificador de operación ya está en uso.")
            return BuildResponse(artifact_refs=[ref])

        prompt, previous = self._prompt(request)
        matches = [item for item in self.ollama.model_tags(deadline)
                   if isinstance(item, dict) and item.get("name") == model]
        if len(matches) != 1 or matches[0].get("digest") != _APPROVED_MODELS[model]:
            raise failure(ErrorCode.UNAVAILABLE, "Ollama no ofrece la huella local aprobada.")
        call = ModelCall(
            operation_id=request.operation_id, prompt=prompt, system=_SYSTEM, model_hint=model,
            task="development", external_allowed=False, timeout_seconds=remaining(deadline),
            response_format="json", json_schema=_GeneratedPackage.model_json_schema(), max_tokens=1024,
        )
        result = self.ollama.generate_until(call, deadline)
        files = _candidate_files(result.text)
        if files == previous:
            _LOG.warning("unchanged repair model=%s operation=%s previous=%s",
                         model, request.operation_id, request.previous_artifacts[0])
            raise failure(ErrorCode.INVALID_OUTPUT, "La reparación produjo un candidato idéntico al anterior.")
        report = LocalBuildReport(
            model=model, request_sha256=fingerprint,
            files={name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
            prompt_tokens=result.prompt_tokens, completion_tokens=result.completion_tokens,
            cost_usd=Decimal("0"), generation_seconds=result.elapsed_seconds, backend_seconds=result.backend_seconds,
        )
        self._publish(project, destination, receipt, files, report, deadline)
        _LOG.info("candidate engine=%s model=%s operation=%s", report.engine, report.model, request.operation_id)
        return BuildResponse(artifact_refs=[ref])

    @staticmethod
    def _publish(project, destination, receipt, files, report, deadline):
        try:
            project.mkdir(mode=0o700, exist_ok=True)
            with TemporaryDirectory(prefix=".ollama-", dir=project) as directory:
                stage = Path(directory)
                workspace = stage / "workspace"
                workspace.mkdir(mode=0o700)
                for name, data in files.items():
                    path = safe_path(workspace, name)
                    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    with path.open("xb") as stream:
                        stream.write(data)
                record = stage / "receipt.json"
                record.write_text(report.model_dump_json(), encoding="utf-8")
                record.chmod(0o600)
                remaining(deadline)
                # Publish metadata first. A missing workspace never resolves as a candidate.
                os.link(record, receipt)
                try:
                    workspace.rename(destination)
                except OSError:
                    receipt.unlink()
                    raise
        except OSError:
            raise failure(ErrorCode.EXECUTION_FAILED, "No se pudo publicar el candidato local.") from None


def main() -> int:
    parser = argparse.ArgumentParser(description="Construye un candidato con Ollama local, listo para validar en Docker.")
    parser.add_argument("request", type=Path, help="Archivo JSON con el contrato BuildRequest de Timba.")
    parser.add_argument("--artifact-root", default=os.getenv("TIMBA_M05_ARTIFACT_ROOT"),
                        help="Directorio privado y existente de artefactos.")
    args = parser.parse_args()
    if not args.artifact_root:
        parser.error("Configura TIMBA_M05_ARTIFACT_ROOT o --artifact-root.")
    try:
        with args.request.open("rb") as stream:
            document = stream.read(64 * 1024 + 1)
        if len(document) > 64 * 1024:
            raise ValueError("La solicitud supera 64 KiB.")
        request = BuildRequest.model_validate_json(document)
        builder = OllamaBuildRunner.from_env(ArtifactStore(Path(args.artifact_root)))
        response = builder.build(request)
        ref, = response.artifact_refs
        print(json.dumps({"artifact_refs": response.artifact_refs,
                          "provenance": builder.report(request.project_id, ref).model_dump(mode="json")}))
    except RuntimeFailure as error:
        print(json.dumps(error.failure.model_dump(mode="json"), ensure_ascii=False), file=sys.stderr)
        return 2
    except (OSError, ValueError, ArithmeticError):
        print("Revisa el archivo, la configuración de Ollama y el almacén privado.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
