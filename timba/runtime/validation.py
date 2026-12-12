"""Static checks and isolated pytest validation for Python artifacts."""

import ast
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path
from time import monotonic
from typing import Annotated
from uuid import UUID
from xml.etree import ElementTree

from pydantic import Field, ValidationError

from timba.contracts import Contract, ErrorCode, RuntimeFailure, TestRequest as ValidationRequest, Text, ValidationResult
from timba.runtime.artifacts import ArtifactStore, artifact_files, safe_path
from timba.runtime.core import Operations, failure, has_known_secret, remaining

_MODULE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
_SENSITIVE_CALLS = {
    "os.system", "os.popen", "os.execv", "os.execve", "os.seteuid", "os.setuid", "os.setgid",
    "shutil.rmtree", "os.remove", "os.unlink", "os.rmdir", "os.chmod", "os.chown",
    "socket.socket", "socket.create_connection", "ctypes.CDLL", "builtins.eval", "builtins.exec",
    "eval", "exec",
}
_JUNIT_PREFIX = "TIMBA_JUNIT:"
_PYTEST_SCRIPT = """import importlib.util, json, os, pathlib, sys
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
import pytest
sys.path.insert(0, "/workspace")
dependencies = json.loads(sys.argv[1])
if any(importlib.util.find_spec(name) is None for name in dependencies):
    sys.exit(4)
report = pathlib.Path("/tmp/timba-junit.xml")
code = pytest.main(["-q", "-c", "/dev/null", "-p", "no:cacheprovider",
                    "--junitxml", str(report), *sys.argv[2:]])
if report.is_file():
    import xml.etree.ElementTree as etree
    root = etree.parse(report).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    counts = etree.Element("testsuites")
    for suite in suites:
        etree.SubElement(counts, "testsuite", {key: suite.attrib[key]
                       for key in ("tests", "failures", "errors", "skipped")})
    print("TIMBA_JUNIT:" + etree.tostring(counts, encoding="unicode"))
sys.exit(code)
"""


class Manifest(Contract):
    entrypoint: Text
    readme: Text
    tests: Annotated[list[Text], Field(min_length=1, max_length=100)]
    dependencies: Annotated[list[Text], Field(max_length=100)]


class CheckReport(Contract):
    executed: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    warnings: tuple[str, ...] = ()
    duration_seconds: float = 0


def junit_counts(stdout: str) -> CheckReport:
    reports = [line[len(_JUNIT_PREFIX):] for line in stdout.splitlines() if line.startswith(_JUNIT_PREFIX)]
    if len(reports) != 1 or len(reports[0]) > 65536 or "<!" in reports[0]:
        raise failure(ErrorCode.INVALID_OUTPUT, "El sandbox no devolvió un informe pytest válido.")
    totals = dict.fromkeys(("tests", "failures", "errors", "skipped"), 0)
    try:
        root = ElementTree.fromstring(reports[0])
        suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
        if not suites:
            raise ValueError
        for suite in suites:
            for key in totals:
                count = int(suite.attrib[key])
                if not 0 <= count <= 1000000:
                    raise ValueError
                totals[key] += count
        executed = totals["tests"] - totals["skipped"]
        passed = executed - totals["errors"] - totals["failures"]
        if passed < 0:
            raise ValueError
    except (KeyError, ValueError, ElementTree.ParseError):
        raise failure(ErrorCode.INVALID_OUTPUT, "El sandbox devolvió conteos pytest inválidos.") from None
    return CheckReport(
        executed=executed, passed=passed, failed=totals["failures"],
        skipped=totals["skipped"], errors=totals["errors"],
    )


def _parse_python(path: Path):
    try:
        return ast.parse(path.read_bytes(), filename=path.name)
    except (SyntaxError, ValueError, RecursionError):
        return None


def _qualified(node, aliases):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return ".".join([aliases.get(node.id, node.id), *reversed(parts)])
    return ""


def _imports(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from ((item.name, item.asname) for item in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield from ((f"{node.module}.{item.name}", item.asname or item.name) for item in node.names)


def _literal_path(value) -> bool:
    return isinstance(value, str) and (value.startswith(("/", "~")) or ".." in value.replace("\\", "/").split("/"))


def inspect_python(path: Path, *, allowed_imports: set[str] | None = None) -> list[str]:
    tree = _parse_python(path)
    if tree is None:
        return ["Sintaxis Python inválida."]
    aliases = {alias or name.split(".")[0]: name if alias else name.split(".")[0]
               for name, alias in _imports(tree)}
    issues = set()
    if allowed_imports is not None:
        roots = {name.split(".")[0] for name, _ in _imports(tree)}
        if roots - allowed_imports:
            issues.add("Hay imports sin dependencia declarada.")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _qualified(node.func, aliases)
        if name in _SENSITIVE_CALLS:
            issues.add("Hay una llamada que requiere revisión de seguridad.")
        if name.startswith("subprocess.") and any(
            param.arg == "shell" and not (isinstance(param.value, ast.Constant) and param.value.value is False)
            for param in node.keywords
        ):
            issues.add("Se detectó shell=True o un parámetro shell dinámico.")
        if name in {"open", "builtins.open", "io.open", "pathlib.Path", "os.open"} and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and _literal_path(first.value):
                issues.add("Hay acceso a una ruta literal fuera del workspace.")
    return sorted(issues)


def _static_checks(root: Path) -> tuple[Manifest | None, list[str]]:
    try:
        files = artifact_files(root)
        manifest_path = safe_path(root, "timba.json")
        if not manifest_path.is_file():
            return None, ["Falta timba.json."]
        manifest = Manifest.model_validate_json(manifest_path.read_bytes())
        if any(not _MODULE.fullmatch(name) for name in manifest.dependencies):
            return None, ["Las dependencias deben ser nombres de módulos Python."]
        if len(set(manifest.tests)) != len(manifest.tests):
            return None, ["Hay rutas de pruebas duplicadas."]
        readme = safe_path(root, manifest.readme)
        if not readme.is_file() or not readme.read_text().strip():
            return None, ["Faltan las instrucciones de ejecución."]
        for relative in (manifest.entrypoint, *manifest.tests):
            source = safe_path(root, relative)
            if not source.is_file() or source.suffix != ".py":
                return None, ["El punto de entrada y las pruebas deben ser archivos Python existentes."]
        local_modules = {file.relative_to(root).parts[0].removesuffix(".py") for file in files if file.suffix == ".py"}
        allowed = set(sys.stdlib_module_names) | local_modules | {
            module.split(".")[0] for module in manifest.dependencies
        } | {"pytest"}
        issues = []
        for path in files:
            relative = path.relative_to(root).as_posix()
            if path.suffix == ".py":
                issues.extend(f"{relative} · {issue}" for issue in inspect_python(path, allowed_imports=allowed))
            if has_known_secret(path.read_bytes().decode(errors="ignore")):
                issues.append("El artefacto contiene un posible secreto.")
        return manifest, issues
    except (RuntimeFailure, OSError, UnicodeError, ValidationError):
        return None, ["Manifiesto o rutas del artefacto inválidas."]


class Validator:
    def __init__(self, store: ArtifactStore, sandbox):
        self.store = store
        self.sandbox = sandbox
        self.operations = Operations()
        self._reports: OrderedDict[UUID, CheckReport] = OrderedDict()

    def report(self, operation_id: UUID) -> CheckReport | None:
        return self._reports.get(operation_id)

    def test(self, request: ValidationRequest) -> ValidationResult:
        deadline = monotonic() + request.timeout_seconds
        return self.operations.run(
            request, request.operation_id, deadline, lambda: self._validate(request, deadline),
        )

    def verify(self, request: ValidationRequest) -> ValidationResult:
        return self.test(request)

    def _save(self, request, report, start):
        self._reports[request.operation_id] = report.model_copy(update={"duration_seconds": monotonic() - start})
        if len(self._reports) > 64:
            self._reports.popitem(last=False)

    def _validate(self, request, deadline):
        start = monotonic()
        checks: list[str] = []
        workspaces = []
        for ref in request.artifact_refs:
            remaining(deadline)
            root = self.store.resolve(request.project_id, ref)
            manifest, issues = _static_checks(root)
            checks.extend(issues)
            workspaces.append((root, manifest))
        total = CheckReport()
        if checks:
            self._save(request, total.model_copy(update={"warnings": ("Pruebas funcionales sin ejecutar.",)}), start)
            return ValidationResult(passed=False, repairable=True, checks=checks)

        for root, manifest in workspaces:
            args = ["python", "-I", "-c", _PYTEST_SCRIPT, json.dumps(manifest.dependencies),
                    *(f"./{path}" for path in manifest.tests)]
            result = self.sandbox.run(root, args, remaining(deadline))
            if result.exit_code not in (0, 1, 2, 5):
                raise failure(ErrorCode.EXECUTION_FAILED, "No se pudo ejecutar pytest o faltan dependencias en la imagen.")
            report = junit_counts(result.stdout)
            counts = ("executed", "passed", "failed", "skipped", "errors")
            total = total.model_copy(update={key: getattr(total, key) + getattr(report, key) for key in counts})
            if result.exit_code or not report.passed or report.skipped or report.errors or report.failed:
                if len(manifest.tests) == 1:
                    suite = manifest.tests[0]
                    if report.failed and not (report.errors or report.skipped):
                        checks.append(f"{manifest.entrypoint} · Fallaron aserciones de la suite {suite}.")
                    else:
                        checks.append(f"{suite} · La suite tuvo errores, omisiones o ninguna prueba aprobada.")
                else:
                    checks.append("Las pruebas obligatorias fallaron, se omitieron o no se ejecutaron.")
        self._save(request, total, start)
        return ValidationResult(passed=not checks, repairable=bool(checks), checks=checks or ["Validación aprobada."])
