"""Software formats and conservative recognition of explicit deliverables."""

import re
from enum import StrEnum


class SoftwareFormat(StrEnum):
    WEB_APP = "web_app"
    LOCAL_APP = "local_app"
    EXTENSION = "extension"
    ERP_MODULE = "erp_module"
    SCRIPT = "script"
    CLI = "cli"
    INTEGRATION = "integration"


_FORMAT_LABELS = (
    (SoftwareFormat.CLI, r"(?:(?:herramienta|aplicaci[oó]n|interfaz)(?: local)? )?cli|(?:(?:aplicaci[oó]n(?: local)?|interfaz|herramienta) de )?l[ií]nea de comandos|command[- ]line (?:app|tool|interface)"),
    (SoftwareFormat.WEB_APP, r"(?:aplicaci[oó]n |app )?web|web (?:application|app)|web_app"),
    (SoftwareFormat.LOCAL_APP, r"(?:aplicaci[oó]n|app) (?:local|de escritorio)|desktop (?:application|app)|local_app"),
    (SoftwareFormat.EXTENSION, r"extensi[oó]n(?: (?:de|del) navegador)?|browser extension"),
    (SoftwareFormat.ERP_MODULE, r"m[oó]dulo (?:de )?erp|erp module|erp_module"),
    (SoftwareFormat.SCRIPT, r"script"),
    (SoftwareFormat.INTEGRATION, r"integraci[oó]n|integration"),
)
_LABELS = "|".join(f"(?P<{format.value}>{labels})" for format, labels in _FORMAT_LABELS)
_ARTICLE = r"(?:(?:un|una|el|la|a|an|the)\s+)?"
_FORMAT = rf"{_ARTICLE}[`*]*?(?:{{labels}})(?=$|[\s,.;:!?()/`*])"
_EXPLICIT = re.compile(
    r"^\s*(?:>[ \t]*|[-*][ \t]+)?(?:"
    r"(?:formato(?: de entrega)?(?: solicitado| obligatorio| requerido)?|entregable|delivery format)\s*[:=]\s*"
    r"|(?:crea(?:r)?|desarrolla(?:r)?|construye|genera(?:r)?|haz|entrega|necesito|quiero|requiero|solicito|"
    r"create|build|develop|i need|i want)\s+"
    r"(?:que\s+(?:(?:el entregable|la herramienta|el resultado)\s+)?(?:sea|se entregue como)\s+)?"
    r"|(?:(?:el|la)\s+)?(?:formato|entregable|herramienta|aplicaci[oó]n|resultado)\s+debe\s+ser\s+)"
    + _FORMAT.format(labels=_LABELS),
    re.IGNORECASE,
)
_ALTERNATIVE = re.compile(
    r"[`*]*(?:[ \t]+(?:local|en[ \t]+[\w+#-]+))?"
    r"(?:\s+(?:o|u|or|y|and)\s+|\s*/\s*)"
    + _FORMAT.format(labels="(?:" + "|".join(labels for _, labels in _FORMAT_LABELS) + ")"),
    re.IGNORECASE,
)
_OPTIONAL = re.compile(
    r"[\s`*,]*(?:es (?:opcional|una opci[oó]n)|no es (?:necesari[oa]|obligatori[oa])|si (?:es viable|conviene|es posible))\b",
    re.IGNORECASE,
)
_LEADING_LABEL = re.compile("^" + _FORMAT.format(labels=_LABELS), re.IGNORECASE)


def explicit_format(brief: str) -> SoftwareFormat | None:
    """Recognize direct affirmative requests. Alternatives leave the format open."""
    formats = set()
    for clause in re.split(r"(?:[.!?](?=\s)|\n+)", brief):
        match = _EXPLICIT.match(clause)
        if match is None:
            continue
        if _ALTERNATIVE.match(clause, match.end()) or _OPTIONAL.match(clause, match.end()):
            return None
        formats.add(SoftwareFormat(match.lastgroup))
    return next(iter(formats)) if len(formats) == 1 else None


def declared_design_format(text: str) -> SoftwareFormat | None:
    """Check a leading deliverable declaration without interpreting incidental mentions."""
    if match := _EXPLICIT.match(text):
        return SoftwareFormat(match.lastgroup)
    match = _LEADING_LABEL.match(text.strip())
    if match and match.lastgroup != SoftwareFormat.SCRIPT:
        return SoftwareFormat(match.lastgroup)
    return None
