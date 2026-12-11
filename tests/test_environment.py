import json
import os
from uuid import uuid4

import pytest
from pydantic import ValidationError

from timba.environment import (
    AuthorizedResource,
    AuthorizedSystem,
    EnvironmentExplorer,
    EnvironmentInventory,
)


def test_default_inventory_is_empty():
    inventory = EnvironmentExplorer().discover()

    assert inventory.model_dump(mode="json") == {"resources": [], "systems": [], "issues": []}


def test_inventory_reports_only_explicit_resources_and_enabled_systems(tmp_path):
    sheet = tmp_path / "workbook.XLSX"
    sheet.touch()
    report = tmp_path / "customers.csv"
    report.write_text("id,amount\n12,private-row\n", encoding="utf-8")
    (tmp_path / "unlisted.json").touch()
    explorer = EnvironmentExplorer(
        resources=[AuthorizedResource(id="sheet", path=sheet), AuthorizedResource(id="report", path=report)],
        systems=[AuthorizedSystem(id="erp", enabled=True), AuthorizedSystem(id="billing", enabled=False)],
    )

    inventory = explorer.discover()

    assert inventory.model_dump(mode="json") == {
        "resources": [
            {"id": "report", "format": "csv", "fields": []},
            {"id": "sheet", "format": "xlsx", "fields": []},
        ],
        "systems": [{"id": "erp"}],
        "issues": [],
    }
    assert EnvironmentInventory.model_validate_json(inventory.model_dump_json()) == inventory


def test_project_specific_authorizations_only_apply_to_the_matching_project(tmp_path):
    first_project, second_project = uuid4(), uuid4()
    report = tmp_path / "report.csv"
    report.touch()
    explorer = EnvironmentExplorer(
        resources=[AuthorizedResource(id="report", path=report, project_id=first_project)],
        systems=[
            AuthorizedSystem(id="shared"),
            AuthorizedSystem(id="erp", project_id=first_project),
        ],
    )

    for project_id in (None, second_project):
        inventory = explorer.discover(project_id=project_id)
        assert not inventory.resources
        assert [system.id for system in inventory.systems] == ["shared"]
        assert not inventory.issues
    authorized_inventory = explorer.discover(project_id=first_project)
    assert [resource.id for resource in authorized_inventory.resources] == ["report"]
    assert [system.id for system in authorized_inventory.systems] == ["erp", "shared"]


@pytest.mark.parametrize("resource_id", ["../report", "https://example.test", "report\nextra", ""])
def test_resource_ids_are_portable_labels(tmp_path, resource_id):
    with pytest.raises(ValidationError):
        AuthorizedResource(id=resource_id, path=tmp_path / "report.csv")


@pytest.mark.parametrize("path", ["data.csv", "/allowed/../outside.csv", "//tmp/data.csv"])
def test_resource_paths_must_be_absolute_and_contain_no_escape(path):
    with pytest.raises(ValidationError):
        AuthorizedResource(id="report", path=path)


def test_resource_path_must_be_representable_without_revealing_it_in_validation_errors(tmp_path):
    path = tmp_path / "private-name-\ud800.csv"

    with pytest.raises(ValidationError) as failure:
        AuthorizedResource(id="report", path=path)

    assert "private-name" not in str(failure.value)


@pytest.mark.parametrize(
    ("filename", "reason"),
    [
        ("accounts.db", "restricted_resource"),
        ("accounts.sqlite3.csv", "restricted_resource"),
        ("credentials.json", "restricted_resource"),
        ("oauth-token.csv", "restricted_resource"),
        (".env.production.json", "restricted_resource"),
        ("private.pem", "restricted_resource"),
        ("script.py", "unsupported_format"),
    ],
)
def test_restricted_or_unknown_formats_only_produce_safe_issues(tmp_path, filename, reason):
    path = tmp_path / filename
    path.write_text("private contents", encoding="utf-8")
    inventory = EnvironmentExplorer(resources=[AuthorizedResource(id="report", path=path)]).discover()

    assert inventory.model_dump(mode="json") == {
        "resources": [], "systems": [], "issues": [{"resource_id": "report", "code": reason}],
    }


def test_directory_symlinks_hardlinks_and_special_files_are_not_inventoried(tmp_path):
    target = tmp_path / "fixture"
    target.mkdir()
    original = target / "data.csv"
    original.write_text("unsafe\nprivate\n", encoding="utf-8")
    (tmp_path / "linked.csv").symlink_to(original)
    (tmp_path / "linked_dir").symlink_to(target, target_is_directory=True)
    (tmp_path / "hardlink.csv").hardlink_to(original)
    (tmp_path / "folder.csv").mkdir()
    os.mkfifo(tmp_path / "pipe.csv")
    paths = ["linked.csv", "linked_dir/data.csv", "hardlink.csv", "folder.csv", "pipe.csv", "missing.csv"]
    explorer = EnvironmentExplorer(resources=[
        AuthorizedResource(id=f"report-{index}", path=tmp_path / path, schema_access="csv_header")
        for index, path in enumerate(paths)
    ])

    inventory = explorer.discover()

    assert not inventory.resources
    assert [issue.resource_id for issue in inventory.issues] == [f"report-{index}" for index in range(len(paths))]
    assert str(tmp_path) not in inventory.model_dump_json()


def test_file_replaced_between_validation_and_open_is_not_read(tmp_path, monkeypatch):
    path = tmp_path / "report.csv"
    path.write_text("original\n", encoding="utf-8")
    replacement = tmp_path / "replacement.csv"
    replacement.write_text("replacement\n", encoding="utf-8")
    open_file = os.open

    def swap_before_open(name, flags, *args, **kwargs):
        if name == path.name and kwargs.get("dir_fd") is not None:
            replacement.replace(path)
        return open_file(name, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swap_before_open)
    inventory = EnvironmentExplorer(resources=[
        AuthorizedResource(id="report", path=path, schema_access="csv_header"),
    ]).discover()

    assert not inventory.resources
    assert inventory.issues[0].code == "unavailable"


def test_csv_header_access_only_publishes_safe_column_names(tmp_path):
    path = tmp_path / "report.csv"
    path.write_bytes('\ufeff"número",amount\r\n'.encode() + b"private-record,\xff\r\n")
    inventory = EnvironmentExplorer(resources=[
        AuthorizedResource(id="report", path=path, schema_access="csv_header"),
    ]).discover()

    assert inventory.model_dump(mode="json")["resources"] == [
        {"id": "report", "format": "csv", "fields": [{"name": "número", "type": None}, {"name": "amount", "type": None}]},
    ]
    assert not inventory.issues
    assert "private-record" not in inventory.model_dump_json()


@pytest.mark.parametrize("header", [
    b"id,id\n", b"id,https://private.test\n", b"id,\xff\n", b"id," + b"x" * 100_000 + b"\n",
])
def test_invalid_csv_headers_are_omitted_without_echoing_the_input(tmp_path, header):
    path = tmp_path / "report.csv"
    path.write_bytes(header)
    inventory = EnvironmentExplorer(resources=[
        AuthorizedResource(id="report", path=path, schema_access="csv_header"),
    ]).discover()

    assert inventory.model_dump(mode="json") == {
        "resources": [{"id": "report", "format": "csv", "fields": []}],
        "systems": [],
        "issues": [{"resource_id": "report", "code": "schema_unavailable"}],
    }


def test_json_schema_authorization_only_publishes_declared_names_and_types(tmp_path):
    path = tmp_path / "report.schema.json"
    path.write_text(json.dumps({
        "type": "object",
        "description": "private-description",
        "properties": {
            "total": {"type": "number", "examples": [75432], "default": 9832},
            "id": {"type": "string", "enum": ["private-enumeration"]},
            "related": {"$ref": "file:///private.json"},
        },
    }), encoding="utf-8")
    inventory = EnvironmentExplorer(resources=[
        AuthorizedResource(id="schema", path=path, schema_access="json_schema"),
        AuthorizedResource(id="metadata", path=path),
    ]).discover()

    assert inventory.model_dump(mode="json") == {
        "resources": [
            {"id": "metadata", "format": "json", "fields": []},
            {"id": "schema", "format": "json", "fields": [
                {"name": "id", "type": "string"}, {"name": "total", "type": "number"},
            ]},
        ],
        "systems": [],
        "issues": [],
    }


@pytest.mark.parametrize("document", [
    {"records": [{"private": "row"}]},
    {"type": "object", "properties": {"id": {"type": "string"}}, "description": "x" * 150_000},
])
def test_json_data_and_oversize_schema_do_not_produce_schema_fields(tmp_path, document):
    path = tmp_path / "report.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    inventory = EnvironmentExplorer(resources=[
        AuthorizedResource(id="report", path=path, schema_access="json_schema"),
    ]).discover()

    assert not inventory.resources[0].fields
    assert inventory.issues[0].code == "schema_unavailable"
