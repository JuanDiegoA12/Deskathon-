"""Conservative checks for requirements that the request states explicitly."""

import re
import unicodedata
from dataclasses import dataclass

_FORMATS = r"csv|jsonl?|tsv|xml|xlsx|parquet|yaml|txt|pdf|html|zip"
_FORMAT = rf"({_FORMATS})"
_FORMAT_PREFIX = r"(?:(?:el|la|un|una|los|las|dos|tres|\d+)\s+)?(?:(?:archivos?|datos|formato|objeto|array)\s+)?"
_INPUT = re.compile(
    rf"(?<!no )\b(?:recib[ea]|acept[ea]|le[ea]|importa|procesa|concilia(?:r)?)\s+{_FORMAT_PREFIX}{_FORMAT}\b"
    rf"|\bentrada\s+(?:en\s+)?{_FORMAT}\b", re.IGNORECASE,
)
_OUTPUT = re.compile(
    rf"(?<!no )\b(?:devuelv[ea]|export[ae]|emit[ea]|entreg[ae]|salida(?:\s+estándar)?)\s+(?:en\s+)?{_FORMAT_PREFIX}{_FORMAT}\b"
    rf"|(?<!no )\b(?:puede|podrá|permite)\s+(?:devolver|exportar|emitir)\s+(?:en\s+)?{_FORMAT_PREFIX}{_FORMAT}\b"
    rf"|(?<!no )\bexporta(?:r)?\s+[^,.!?;]{{1,80}}?\s+en\s+{_FORMAT}\b"
    rf"|\b(?:objeto|array)\s+{_FORMAT}\s+en\s+(?:stdout|la salida estándar)\b", re.IGNORECASE,
)
_MORE_FORMATS = re.compile(rf"\s*(?P<join>\by\b|\bo\b|\bu\b|/)\s*(?:en\s+)?{_FORMAT}\b", re.IGNORECASE)
_FILE_NAME = r"(?:[a-z0-9_][a-z0-9_.-]*/)*(?:README|LICENSE|Makefile|Dockerfile|[a-z0-9_][a-z0-9_.-]*\.[a-z0-9][a-z0-9_-]{0,15})"
_FILE = re.compile(rf"(?:un\s+|el\s+)?[`«“\"]?({_FILE_NAME})[`»”\"]?(?:\s+de uso)?", re.IGNORECASE)
_ARTIFACT_KIND = re.compile(r"(?:(?:las?|un)\s+)?(pruebas(?: unitarias)?|documentación|manual(?: de uso)?)\b", re.IGNORECASE)
_FLAG = r"--[a-zA-Z][a-zA-Z0-9-]*"
_TEXT_INPUT = re.compile(
    rf"(?<!no )\b(?:recib[ea]|acept[ea]|le[ea]|entrada)\s+"
    rf"(?:(?:por|en|mediante|con)\s+(?P<before>`?{_FLAG}`?)\s+)?"
    rf"(?:(?:el|un)\s+)?(?:texto|contenido)\s+(?:de cada\s+)?(?P<format>{_FORMATS})\b"
    rf"(?P<after>\s+(?:por|en|mediante|con)\s+`?{_FLAG}`?(?:\s+y\s+`?{_FLAG}`?)*)?", re.IGNORECASE,
)
_FILE_INPUT = re.compile(
    rf"(?<!no )\b(?:recib[ea]|acept[ea]|le[ea]|proces[ae]|import[ae])\s+"
    rf"(?:(?:un|el|los|las|dos|tres|\d+)\s+)?archivos?\s+{_FORMAT}\b", re.IGNORECASE,
)
_FILE_INPUT_DESCRIPTION = re.compile(
    rf"(?P<intro>\b(?:recib[ea]|acept[ea]|le[ea]|proces[ae]|(?:entrada|insumo)\s+(?:es|será))\s+"
    rf"(?:(?:un|el|los|las|dos|tres|\d+)\s+)?)archivo(?P<plural>s?)\s+(?P<input_format>{_FORMATS})\b(?:\s+en disco)?"
    rf"|\b(?:la|una)\s+ruta\s+(?:al|del|de un)\s+archivo\s+(?P<path_format>{_FORMATS})\b",
    re.IGNORECASE,
)
_CONTENT_ARGUMENTS = re.compile(
    rf"\b(?:recib[ea]|acept[ea]|le[ea])\s+(?:el\s+)?contenido\b[^,.!?;]{{0,60}}?"
    rf"\s+(?:por|en|mediante|con)\s+(`?{_FLAG}`?(?:\s+y\s+`?{_FLAG}`?)*)",
    re.IGNORECASE,
)
_DELIVERY = re.compile(r"(?:^|,\s*|\by\s+)(?:incluye|genera|crea|entrega|adjunta al resultado)\s+(.+)", re.IGNORECASE)
_CRITERION_ID = r"[A-Z][A-Z0-9_-]{1,63}"
_CRITERION_DECLARATION = re.compile(
    rf"(?:^|,\s*|\by\s+)(?:usa|aplica|cumple)\s+(?:el\s+)?criterio(?:\s+de aceptación)?\s+[`«“\"]?({_CRITERION_ID})\b"
    rf"|^criterio(?:\s+de aceptación)?\s*:\s*[`«“\"]?({_CRITERION_ID})\b", re.IGNORECASE,
)
_PREREQUISITE = re.compile(
    r"(?<!no )\b(?:(?:(?:el usuario|la persona usuaria|el operador|usted)\s+debe\s+|"
    r"es\s+(?:indispensable|imprescindible|obligatorio)\s+|debes\s+)"
    r"(?:adjuntar|aportar|proporcionar|cargar|subir|enviar|indicar|definir|especificar)"
    r"|(?:necesitamos|necesito|hace falta|es imprescindible)\s+que\s+"
    r"(?:adjuntes|aportes|proporciones|cargues|subas|envíes|indiques|definas|especifiques))\s+(.+)", re.IGNORECASE,
)
_EXPLICIT_ABSENCE = re.compile(
    r"(?:^|,\s*)(?:(?:aún\s+)?(?:faltan?|queda pendiente)|"
    r"no se puede\s+(?:diseñar|implementar|desarrollar|construir|avanzar)\s+sin)\s+"
    r"(?!(?:por\s+)?(?:generar|crear|escribir|agregar|añadir|entregar|implementar|documentar)\b)(?:por\s+)?"
    r"(?:(?P<action>adjuntar|aportar|proporcionar|indicar|definir|especificar)\s+)?(?P<subject>.+)", re.IGNORECASE,
)
_RUNTIME_ONLY = re.compile(
    r"\b(?:al\s+(?:usar|ejecutar|iniciar)|durante la ejecución|en cada ejecución|en tiempo de ejecución|"
    r"para\s+(?:usar|ejecutar|iniciar)\s+(?:la aplicación|la herramienta|el programa)|"
    r"en producción|cuando\s+(?:se use|se ejecute|el usuario use))\b", re.IGNORECASE,
)
_DEVELOPMENT_ONLY = re.compile(
    r"\b(?:antes de|para poder)\s+(?:diseñar|implementar|desarrollar|construir)(?:l[oa]s?)?\b", re.IGNORECASE,
)
_USABLE_ALTERNATIVE = re.compile(
    r"\bpero\s+(?:se puede|podemos|puedes|se permite)\s+(?:usar|utilizar|sustituir|continuar)\b", re.IGNORECASE,
)
_PROVIDED = re.compile(
    r"^(?:(?:ya\s+)?(?:adjunté|adjunto|aporté|aporto|incluyo|proporcioné|proporciono)|"
    r"(?:se|ya se)\s+(?:adjunta|incluye|proporciona))\s+(.+)", re.IGNORECASE,
)
_DEFINED = re.compile(
    r"^(.{1,100}?)\s+(?:(?:es|son|será|serán)\s+|se indican?\s+(?:abajo|a continuación)\s*:\s*)(.+)",
    re.IGNORECASE,
)
_UNDEFINED = re.compile(
    r"^(?:(?:aún|todavía)\s+)?(?:desconocid[oa]s?|indefinid[oa]s?|pendientes?|por (?:definir|confirmar)|"
    r"no (?:definid[oa]|disponible)|null|n/a)\b",
    re.IGNORECASE,
)
_DELEGATION = re.compile(
    r"(?:^|,\s*|\by\s+)((?:elige|decide|puedes\s+(?:elegir|decidir|seleccionar))\s+.+)",
    re.IGNORECASE,
)
_SECRET_INPUT = re.compile(
    r"\b(?:contraseñas?|credenciales?|tokens?|secretos?|claves?\s+(?:de api|privadas?))\b", re.IGNORECASE,
)
_SYNTHETIC = re.compile(
    r"\b(?:datos|insumos|archivos|csv|json|ejemplos)\s+sintétic[oa]s\b"
    r"|\b(?:usa|genera|utiliza)\s+(?:datos|muestras|archivos)\s+de prueba\b", re.IGNORECASE,
)
_EXCLUDES_SYNTHETIC = re.compile(r"\b(?:sin|evita(?:r)?|prohíbe)\s+[^.!?;]{0,60}\bsintétic[oa]s\b", re.IGNORECASE)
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


_ARTICLES = {"el", "la", "los", "las", "un", "una", "unos", "unas"}
_GENERIC_SUBJECTS = {"archivo", "archivos", "datos", "informacion", "documento", "documentos", "insumo", "insumos"}


def _subject(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    plain = "".join(char for char in normalized if not unicodedata.combining(char))
    words = re.findall(r"[^\W_]+(?:[._-][^\W_]+)*", plain)
    return " ".join(words[1:] if words and words[0] in _ARTICLES else words)


def _refers_to(claim: str, subject: str) -> bool:
    claim, subject = _subject(claim), _subject(subject)
    return bool(claim and (claim == subject or (claim not in _GENERIC_SUBJECTS and subject.startswith(f"{claim} "))))


def _same_input(required: str, supplied: str) -> bool:
    name = re.split(r"\s+como\s+", required, maxsplit=1, flags=re.IGNORECASE)[0]
    return _subject(name) == _subject(supplied)


@dataclass(frozen=True)
class Dependency:
    subject: str
    reason: str
    explicitly_missing: bool
    unassigned: bool = False


@dataclass(frozen=True)
class ExplicitRequirements:
    deliverables: tuple[str, ...]
    criteria: tuple[str, ...]
    input_formats: tuple[str, ...]
    output_formats: tuple[str, ...]
    text_arguments: dict[str, tuple[str, ...]]
    supplied_inputs: tuple[str, ...]
    defined_subjects: tuple[str, ...]
    delegated_decisions: tuple[str, ...]
    dependencies: tuple[Dependency, ...]
    synthetic_samples: bool

    def grounded_missing(self, candidates: list[str]) -> list[str]:
        subjects = [
            re.split(r"\s+(?:para|porque)\s+|[.;](?=\s)|:\s+", _MISSING_PREFIX.sub("", item), maxsplit=1,
                     flags=re.IGNORECASE)[0]
            for item in candidates if not _SECRET_INPUT.search(item)
        ]
        result = {}
        for dependency in self.dependencies:
            subject = dependency.subject
            if dependency.unassigned and any(_refers_to(item, subject) for item in self.deliverables):
                continue
            if _SECRET_INPUT.search(subject) or any(
                _same_input(subject, supplied) for supplied in self.defined_subjects
            ):
                continue
            if dependency.explicitly_missing or any(_refers_to(item, subject) for item in subjects):
                reason = dependency.reason
                explanation = f"Se necesita {reason}" if reason else "La solicitud lo exige para definir el proyecto"
                result.setdefault(_subject(subject), f"{subject}. {explanation}.")
        return list(result.values())[:10]

    def correct_text_input(self, statement: str) -> str:
        def replace_file(match: re.Match) -> str:
            fmt = (match["input_format"] or match["path_format"]).casefold()
            if fmt not in self.text_arguments or fmt in self.input_formats:
                return match[0]
            flags = self.text_arguments[fmt]
            transport = f" mediante {' y '.join(flags)}" if flags and not any(flag in statement for flag in flags) else ""
            intro = match["intro"] or "la entrada de "
            noun = "textos" if match["plural"] else "texto"
            result = f"{intro}{noun} {fmt.upper()}{transport}"
            return result[:1].upper() + result[1:] if match[0][0].isupper() else result

        return _FILE_INPUT_DESCRIPTION.sub(replace_file, statement)


def explicit_requirements(brief: str) -> ExplicitRequirements:
    clauses = tuple(
        clause.strip() for clause in re.split(r"(?<=[.!?;])\s+|\n+", brief)
        if clause.strip() and (
            not clause.lstrip().casefold().startswith("no ") or _EXPLICIT_ABSENCE.match(clause.lstrip())
        )
    )
    requested_files = {}
    criteria = {}
    supplied = []
    defined = []
    delegations = []
    dependencies = []
    text_arguments = {}
    synthetic = False
    for clause in clauses:
        body = clause.rstrip(".;")
        if declaration := _DELIVERY.search(clause):
            for item in re.split(r",\s*|\s+y\s+", declaration[1].rstrip(".;")):
                artifact = _FILE.fullmatch(item.strip()) or _ARTIFACT_KIND.fullmatch(item.strip())
                if artifact:
                    requested_files.setdefault(artifact[1].casefold(), artifact[1])
        for match in _CRITERION_DECLARATION.finditer(clause):
            name = match[1] or match[2]
            criteria.setdefault(name.casefold(), name)
        for text_input in _TEXT_INPUT.finditer(clause):
            if _MORE_FORMATS.match(clause, text_input.end()):
                continue
            text_format = text_input["format"].casefold()
            flags = re.findall(_FLAG, (text_input["before"] or "") + (text_input["after"] or ""))
            text_arguments[text_format] = tuple(dict.fromkeys((*text_arguments.get(text_format, ()), *flags)))
        if provided := _PROVIDED.match(body):
            supplied.extend(re.split(r",\s*|\s+y\s+(?=(?:el|la|los|las|un|una)\s+)", provided[1], flags=re.IGNORECASE))
        if (value := _DEFINED.match(body)) and not _UNDEFINED.match(value[2]):
            defined.append(value[1])
            if re.search(r"\bse indican?\b", value[0][:value.start(2)], re.IGNORECASE):
                supplied.append(body)
        if decision := _DELEGATION.search(clause):
            delegations.append(decision[1])
        missing = _EXPLICIT_ABSENCE.match(body)
        development = _DEVELOPMENT_ONLY.search(body)
        if (needed := missing or _PREREQUISITE.search(body)) and not _USABLE_ALTERNATIVE.search(body) and (
            development or not _RUNTIME_ONLY.search(body)
        ):
            detail = missing["subject"] if missing else needed[1]
            parts = re.split(r"\s+(?=para\s+|porque\s+)", detail, maxsplit=1, flags=re.IGNORECASE)
            subject = _DEVELOPMENT_ONLY.split(parts[0], maxsplit=1)[0].strip(" ,")
            dependencies.append(Dependency(
                subject, parts[1] if len(parts) == 2 else "", bool(missing or development),
                unassigned=bool(missing and not missing["action"] and not development),
            ))
        synthetic |= bool(_SYNTHETIC.search(clause) and not _EXCLUDES_SYNTHETIC.search(clause))

    file_formats = _formats_in(clauses, _FILE_INPUT)
    formats = _formats_in(clauses, _INPUT)
    if len(formats) == 1 and not text_arguments and not file_formats:
        flags = tuple(dict.fromkeys(flag for clause in clauses for match in _CONTENT_ARGUMENTS.finditer(clause)
                                   for flag in re.findall(_FLAG, match[1])))
        if flags:
            text_arguments[formats[0]] = flags
    input_formats = tuple(fmt for fmt in formats if fmt not in text_arguments or fmt in file_formats)
    return ExplicitRequirements(
        deliverables=tuple(requested_files.values()), criteria=tuple(criteria.values()),
        input_formats=(*input_formats, *(f"texto {fmt}" for fmt in text_arguments)),
        output_formats=_formats_in(clauses, _OUTPUT), text_arguments=text_arguments,
        supplied_inputs=tuple(supplied), defined_subjects=tuple((*supplied, *defined)),
        delegated_decisions=tuple(delegations), dependencies=tuple(dependencies), synthetic_samples=synthetic,
    )
