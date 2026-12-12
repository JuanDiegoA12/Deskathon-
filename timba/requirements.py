"""Conservative checks for requirements that the request states explicitly."""

import re
from dataclasses import dataclass

_FORMAT = r"(csv|jsonl?|tsv|xml|xlsx|parquet|yaml|txt|pdf|html|zip)"
_FORMAT_PREFIX = r"(?:(?:el|la|un|una|los|las|dos|tres|\d+)\s+)?(?:(?:texto de cada|archivos?|datos|formato|objeto|array)\s+)?"
_INPUT = re.compile(
    rf"(?<!no )\b(?:recibe|lee|importa|procesa|concilia(?:r)?)\s+{_FORMAT_PREFIX}{_FORMAT}\b"
    rf"|\bentrada\s+(?:en\s+)?{_FORMAT}\b", re.IGNORECASE,
)
_OUTPUT = re.compile(
    rf"(?<!no )\b(?:devuelve|exporta|emite|entrega|salida(?:\s+estándar)?)\s+(?:en\s+)?{_FORMAT_PREFIX}{_FORMAT}\b"
    rf"|(?<!no )\bexporta(?:r)?\s+[^,.!?;]{{1,80}}?\s+en\s+{_FORMAT}\b"
    rf"|\b(?:objeto|array)\s+{_FORMAT}\s+en\s+(?:stdout|la salida estándar)\b", re.IGNORECASE,
)
_MORE_FORMATS = re.compile(rf"\s*(?P<join>\by\b|\bo\b|\bu\b|/)\s*(?:en\s+)?{_FORMAT}\b", re.IGNORECASE)
_FILE_NAME = r"(?:README|LICENSE|Makefile|Dockerfile|[a-z0-9_][a-z0-9_.-]*\.[a-z0-9][a-z0-9_-]{0,15})"
_FILE = re.compile(rf"(?:un\s+|el\s+)?[`«“\"]?({_FILE_NAME})[`»”\"]?(?:\s+de uso)?", re.IGNORECASE)
_ARTIFACT_KIND = re.compile(r"(?:(?:las?|un)\s+)?(pruebas(?: unitarias)?|documentación|manual(?: de uso)?)\b", re.IGNORECASE)
_SELECTED_FILENAME = re.compile(
    rf'^(?:(?:usa|utiliza)\s+|(?:el\s+)?punto de entrada(?:\s+es)?\s*:?\s+)[`«“"]?({_FILE_NAME})(?=$|[\s,.;:`»”"])',
    re.IGNORECASE,
)
_MISSING_FILENAME_PREFIX = re.compile(r"^(?:el\s+)?nombre (?:del|de un) archivo\s+", re.IGNORECASE)
_NAMED_FILE = re.compile(rf"(?<![\w./-]){_FILE_NAME}(?![\w./-])", re.IGNORECASE)
_DELIVERY = re.compile(r"(?:^|,\s*|\by\s+)(?:incluye|genera|crea|entrega|adjunta al resultado)\s+(.+)", re.IGNORECASE)
_CRITERION_ID = r"[A-Z][A-Z0-9_-]{1,63}"
_CRITERION = re.compile(rf"(?:el\s+)?criterio(?:\s+de aceptación)?\s*:?\s+[`«“\"]?({_CRITERION_ID})[`»”\"]?", re.IGNORECASE)
_CRITERION_DECLARATION = re.compile(
    rf"(?:^|,\s*|\by\s+)(?:usa|aplica|cumple)\s+(?:el\s+)?criterio(?:\s+de aceptación)?\s+[`«“\"]?({_CRITERION_ID})\b"
    rf"|^criterio(?:\s+de aceptación)?\s*:\s*[`«“\"]?({_CRITERION_ID})\b", re.IGNORECASE,
)
_UPLOAD = (
    r"(?:\b(?:el usuario|el operador|usted)\s+debe\s+|"
    r"\b(?:es (?:indispensable|imprescindible|obligatorio)|debes)\s+)"
    r"(?:adjuntar|aportar|proporcionar|cargar|enviar)"
)
_USER_UPLOAD = re.compile(_UPLOAD, re.IGNORECASE)
_USER_INPUT = re.compile(
    rf"(?:{_UPLOAD}|^(?:recibe|lee|importa|entrada\s*:))\s+(.+)", re.IGNORECASE,
)
_SYNTHETIC = re.compile(
    r"\b(?:datos|insumos|archivos|csv|json|ejemplos)\s+sintétic[oa]s\b"
    r"|\b(?:usa|genera|utiliza)\s+(?:datos|muestras|archivos)\s+de prueba\b", re.IGNORECASE,
)
_EXCLUDES_SYNTHETIC = re.compile(r"\b(?:sin|evita(?:r)?|prohíbe)\s+[^.!?;]{0,60}\bsintétic[oa]s\b", re.IGNORECASE)
_SAMPLE = re.compile(
    rf"(?:(?:los|las)\s+)?(?:archivos?(?:\s+{_FORMAT})?|datos|muestras)\s+(?:reales|originales|sintétic[oa]s|de prueba)",
    re.IGNORECASE,
)
_MISSING_PREFIX = re.compile(
    r"^(?:no se (?:especifica|incluye|indica|proporciona)\s+|"
    r"faltan?\s+(?:(?:adjuntar|aportar|especificar|indicar|incluir|proporcionar)\s+)?)", re.IGNORECASE,
)


def _formats_in(clauses: tuple[str, ...], direction: re.Pattern) -> tuple[str, ...]:
    found = {}
    for clause in clauses:
        for match in direction.finditer(clause):
            found[next(group for group in match.groups() if group).casefold()] = None
            end = match.end()
            while continuation := _MORE_FORMATS.match(clause, end):
                if continuation["join"].casefold() != "y":
                    return ()
                found[continuation[2].casefold()] = None
                end = continuation.end()
    return tuple(found)


@dataclass(frozen=True)
class ExplicitRequirements:
    deliverables: tuple[str, ...]
    criteria: tuple[str, ...]
    input_formats: tuple[str, ...]
    output_formats: tuple[str, ...]
    named_inputs: frozenset[str]
    selected_filenames: frozenset[str]
    synthetic_samples: bool

    def contradicts_missing(self, claim: str) -> bool:
        subject = _MISSING_PREFIX.sub("", claim.strip().rstrip("."), count=1)
        if prefix := _MISSING_FILENAME_PREFIX.match(subject):
            file = _FILE.fullmatch(subject[prefix.end():])
            return bool(file and file[1].casefold() in self.selected_filenames)
        if artifact := _FILE.fullmatch(subject) or _ARTIFACT_KIND.fullmatch(subject):
            name = artifact[1].casefold()
            return name not in self.named_inputs and any(name == item.casefold() for item in self.deliverables)
        if criterion := _CRITERION.fullmatch(subject):
            subject = criterion[1]
        if any(subject.casefold() == item.casefold() for item in self.criteria):
            return True
        return bool(self.synthetic_samples and _SAMPLE.fullmatch(subject))


def explicit_requirements(brief: str) -> ExplicitRequirements:
    clauses = tuple(
        clause.strip() for clause in re.split(r"(?<=[.!?;])\s+|\n+", brief)
        if clause.strip() and not clause.lstrip().casefold().startswith("no ")
    )
    requested_files = {}
    criteria = {}
    named_inputs = set()
    selected_filenames = set()
    synthetic = False
    explicit_upload = False
    for clause in clauses:
        if declaration := _DELIVERY.search(clause):
            for item in re.split(r",\s*|\s+y\s+", declaration[1].rstrip(".;")):
                name = item.strip()
                artifact = _FILE.fullmatch(name) or _ARTIFACT_KIND.fullmatch(name)
                if artifact:
                    requested_files.setdefault(artifact[1].casefold(), artifact[1])
        if selected := _SELECTED_FILENAME.match(clause):
            selected_filenames.add(selected[1].casefold())
        for match in _CRITERION_DECLARATION.finditer(clause):
            name = match[1] or match[2]
            criteria.setdefault(name.casefold(), name)
        if user_input := _USER_INPUT.search(clause):
            named_inputs.update(match[0].casefold() for match in _NAMED_FILE.finditer(user_input[1].rstrip(".;")))
            if artifact := _ARTIFACT_KIND.match(user_input[1]):
                named_inputs.add(artifact[1].casefold())
        explicit_upload |= bool(_USER_UPLOAD.search(clause))
        synthetic |= bool(_SYNTHETIC.search(clause) and not _EXCLUDES_SYNTHETIC.search(clause))
    return ExplicitRequirements(
        deliverables=tuple(requested_files.values()), criteria=tuple(criteria.values()),
        input_formats=_formats_in(clauses, _INPUT), output_formats=_formats_in(clauses, _OUTPUT),
        named_inputs=frozenset(named_inputs),
        selected_filenames=frozenset(selected_filenames.union(named_inputs, requested_files)),
        synthetic_samples=synthetic and not explicit_upload,
    )
