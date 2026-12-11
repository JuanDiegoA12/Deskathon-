"""Inventory explicitly authorized files and declared systems for architecture."""

import csv
import json
import os
import re
import stat
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, BinaryIO, Literal
from uuid import UUID

from pydantic import ConfigDict, Field, StringConstraints, field_validator

from .contracts import Contract

PortableId = Annotated[str, StringConstraints(max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")]
SchemaAccess = Literal["none", "csv_header", "json_schema"]
ResourceFormat = Literal["csv", "tsv", "json", "jsonl", "xlsx", "xls", "ods", "parquet", "xml", "pdf", "txt"]
FieldType = Literal["array", "boolean", "integer", "null", "number", "object", "string"]
IssueCode = Literal["restricted_resource", "unsupported_format", "unavailable", "schema_unavailable"]

_FORMATS: dict[str, ResourceFormat] = {
    ".csv": "csv", ".tsv": "tsv", ".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl",
    ".xlsx": "xlsx", ".xls": "xls", ".ods": "ods", ".parquet": "parquet", ".xml": "xml",
    ".pdf": "pdf", ".txt": "txt",
}
_RESTRICTED_SUFFIXES = {
    ".accdb", ".bak", ".db", ".db3", ".dbf", ".dump", ".jks", ".key", ".kdbx", ".mdb",
    ".p12", ".pem", ".pfx", ".rdb", ".sql", ".sqlite", ".sqlite3", ".sqlite-wal", ".sqlite-shm",
}
_RESTRICTED_FILENAME_WORDS = {
    "credential", "credentials", "kubeconfig", "passwd", "password", "passwords", "secret", "secrets",
    "token", "tokens",
}
_RESTRICTED_DIRECTORIES = {".aws", ".azure", ".docker", ".git", ".gnupg", ".kube", ".ssh", "secrets"}
_FIELD_TYPES = {"array", "boolean", "integer", "null", "number", "object", "string"}
_MAX_HEADER_BYTES = 4096
_MAX_SCHEMA_BYTES = 65536
_MAX_FIELDS = 128


class AuthorizedResource(Contract):
    """Trusted configuration for a single file, optionally bound to a project."""

    model_config = ConfigDict(hide_input_in_errors=True)

    id: PortableId
    path: Path = Field(exclude=True, repr=False)
    schema_access: SchemaAccess = "none"
    project_id: UUID | None = None

    @field_validator("path")
    @classmethod
    def validate_path(cls, path: Path) -> Path:
        if path.anchor != "/" or len(path.parts) < 2 or ".." in path.parts or "\x00" in str(path):
            raise ValueError("Expected an absolute file path without parent traversal")
        try:
            os.fsencode(path)
        except UnicodeEncodeError:
            raise ValueError("Expected a file path representable on this system") from None
        return path


class AuthorizedSystem(Contract):
    """Declaration of availability, with no address or connection credentials."""

    id: PortableId
    enabled: bool = True
    project_id: UUID | None = None


class EnvironmentField(Contract):
    name: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    type: FieldType | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, name: str) -> str:
        if not name.isidentifier():
            raise ValueError("Expected a portable field name")
        return name


class EnvironmentResource(Contract):
    id: PortableId
    format: ResourceFormat
    fields: tuple[EnvironmentField, ...] = ()


class EnvironmentSystem(Contract):
    id: PortableId


class EnvironmentIssue(Contract):
    resource_id: PortableId
    code: IssueCode


class EnvironmentInventory(Contract):
    resources: tuple[EnvironmentResource, ...] = ()
    systems: tuple[EnvironmentSystem, ...] = ()
    issues: tuple[EnvironmentIssue, ...] = ()


class EnvironmentExplorer:
    def __init__(
        self,
        *,
        resources: Iterable[AuthorizedResource] = (),
        systems: Iterable[AuthorizedSystem] = (),
    ) -> None:
        self._resources = tuple(sorted(resources, key=lambda resource: resource.id))
        self._systems = tuple(sorted(systems, key=lambda system: system.id))

    def discover(self, *, project_id: UUID | None = None) -> EnvironmentInventory:
        """Inspect resources shared across projects or authorized for this project."""
        resources: list[EnvironmentResource] = []
        issues: list[EnvironmentIssue] = []
        for resource in self._resources:
            if resource.project_id is not None and resource.project_id != project_id:
                continue
            entry, issue_code = _inspect_resource(resource)
            if entry is not None:
                resources.append(entry)
            if issue_code is not None:
                issues.append(EnvironmentIssue(resource_id=resource.id, code=issue_code))
        systems = tuple(
            EnvironmentSystem(id=system.id)
            for system in self._systems
            if system.enabled and (system.project_id is None or system.project_id == project_id)
        )
        return EnvironmentInventory(resources=tuple(resources), systems=systems, issues=tuple(issues))


def _inspect_resource(resource: AuthorizedResource) -> tuple[EnvironmentResource | None, IssueCode | None]:
    path = resource.path
    if _restricted_path(path):
        return None, "restricted_resource"
    resource_format = _FORMATS.get(path.suffix.casefold())
    if resource_format is None:
        return None, "unsupported_format"

    fields = ()
    issue_code = None
    try:
        with _open_authorized_file(path) as source:
            if resource.schema_access != "none":
                try:
                    fields = _read_fields(source, resource_format, resource.schema_access)
                except (OSError, ValueError, csv.Error, RecursionError):
                    issue_code = "schema_unavailable"
    except OSError:
        return None, "unavailable"
    return EnvironmentResource(id=resource.id, format=resource_format, fields=fields), issue_code


def _restricted_path(path: Path) -> bool:
    filename = path.name.casefold()
    suffixes = {suffix.casefold() for suffix in path.suffixes}
    return (
        filename.startswith(".")
        or bool(suffixes & _RESTRICTED_SUFFIXES)
        or bool(_RESTRICTED_FILENAME_WORDS.intersection(re.split(r"[^a-z0-9]+", filename)))
        or any(part.casefold() in _RESTRICTED_DIRECTORIES for part in path.parts[1:-1])
    )


@contextmanager
def _open_authorized_file(path: Path) -> Iterator[BinaryIO]:
    # Each lookup uses an already opened directory and refuses symlinks.
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory_fd = os.open("/", directory_flags)
    try:
        for part in path.parts[1:-1]:
            child_fd = os.open(part, directory_flags, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = child_fd

        before = os.stat(path.name, dir_fd=directory_fd, follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise OSError("Expected a regular file without hard links")
        file_fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
        with os.fdopen(file_fd, "rb", buffering=0) as source:
            current = os.fstat(source.fileno())
            if not os.path.samestat(before, current) or not stat.S_ISREG(current.st_mode) or current.st_nlink != 1:
                raise OSError("File changed during inspection")
            yield source
    finally:
        os.close(directory_fd)


def _read_fields(source: BinaryIO, resource_format: ResourceFormat, access: SchemaAccess) -> tuple[EnvironmentField, ...]:
    if access == "csv_header" and resource_format in {"csv", "tsv"}:
        # Unbuffered readline stops at the first physical line, without sampling data rows.
        header = source.readline(_MAX_HEADER_BYTES + 1)
        if len(header) > _MAX_HEADER_BYTES:
            raise ValueError("Header exceeds inspection limit")
        delimiter = "\t" if resource_format == "tsv" else ","
        names = next(csv.reader([header.decode("utf-8-sig")], delimiter=delimiter, strict=True))
        if not names or len(names) > _MAX_FIELDS or len(names) != len(set(names)):
            raise ValueError("Expected bounded, unique header fields")
        return tuple(EnvironmentField(name=name) for name in names)

    if access == "json_schema" and resource_format == "json":
        if os.fstat(source.fileno()).st_size > _MAX_SCHEMA_BYTES:
            raise ValueError("Schema exceeds inspection limit")
        data = source.read(_MAX_SCHEMA_BYTES + 1)
        if len(data) > _MAX_SCHEMA_BYTES:
            raise ValueError("Schema exceeds inspection limit")
        document = json.loads(data)
        if not isinstance(document, dict) or document.get("type") != "object":
            raise ValueError("Expected an object schema")
        properties = document.get("properties")
        if not isinstance(properties, dict) or len(properties) > _MAX_FIELDS:
            raise ValueError("Expected bounded schema properties")
        fields = []
        for name, schema in sorted(properties.items()):
            declared_type = schema.get("type") if isinstance(schema, dict) else None
            if isinstance(declared_type, str) and declared_type in _FIELD_TYPES and len(name) <= 64 and name.isidentifier():
                fields.append(EnvironmentField(name=name, type=declared_type))
        return tuple(fields)

    raise ValueError("Schema access must match the resource format")
