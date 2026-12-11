from hashlib import sha256
from io import BytesIO
from random import Random
from uuid import uuid4
from zipfile import ZipFile

import pytest

from timba.contracts import AgentResult, AgentRole, SecurityReport, Stage, ValidationResult, operation_id_for
from timba.runtime.artifacts import ArtifactStore
from timba.storage import SQLiteStore


@pytest.fixture
def workspace(tmp_path):
    from timba.m05_artifacts import ApprovedArtifactResolver

    root = tmp_path / "artifacts"
    root.mkdir()
    artifacts = ArtifactStore(root)
    store = SQLiteStore(tmp_path / "projects.db")
    return store, artifacts, ApprovedArtifactResolver(store, artifacts)


def complete_project(store, project, refs, security=None):
    builder = AgentResult(
        operation_id=operation_id_for(project.id, Stage.BUILDING, 0),
        role=AgentRole.BUILDER, ok=True, artifact_refs=refs,
    )
    validator = AgentResult(
        operation_id=operation_id_for(project.id, Stage.VALIDATING, 0),
        role=AgentRole.VALIDATOR, ok=True, validation=ValidationResult(passed=True, security=security),
    )
    return store.transition(project, Stage.COMPLETED, "project_completed", changes={
        "accepted_artifacts": refs,
        "results": {AgentRole.BUILDER: builder, AgentRole.VALIDATOR: validator},
    })


def approved_project(store, refs):
    return complete_project(store, store.create("Ejemplo de entrega"), refs)


def put_artifact(artifacts, project_id, ref):
    directory = artifacts.project(project_id) / ref
    directory.mkdir(parents=True)
    return directory


def test_zip_contains_relative_approved_files(workspace):
    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = approved_project(store, [ref])
    directory = put_artifact(artifacts, project.id, ref)
    (directory / "docs").mkdir()
    (directory / "docs" / "guía.txt").write_text("Evidencia", encoding="utf-8")
    (directory / "result.bin").write_bytes(b"\x00\xfa")

    download = resolve(project.id, ref)

    assert download is not None
    assert download.filename == f"artefacto-{ref}.zip"
    with ZipFile(BytesIO(download.content)) as archive:
        assert archive.namelist() == ["docs/guía.txt", "result.bin"]
        assert archive.read("docs/guía.txt") == b"Evidencia"
        assert archive.read("result.bin") == b"\x00\xfa"


def test_ref_cannot_cross_projects_or_bypass_acceptance(workspace):
    store, artifacts, resolve = workspace
    ref = str(uuid4())
    owner = approved_project(store, [ref])
    other = approved_project(store, [str(uuid4())])
    queued = store.create("Borrador")
    for project in (owner, other, queued):
        (put_artifact(artifacts, project.id, ref) / "private.txt").write_text("Privado")

    assert resolve(other.id, ref) is None
    assert resolve(queued.id, ref) is None
    assert resolve(uuid4(), ref) is None
    assert resolve(owner.id, str(uuid4())) is None


def test_same_approved_ref_requires_files_in_the_requested_project(workspace):
    store, artifacts, resolve = workspace
    shared_ref = str(uuid4())
    owner = approved_project(store, [shared_ref])
    other = approved_project(store, [shared_ref])
    (put_artifact(artifacts, owner.id, shared_ref) / "private.txt").write_text("Privado")

    assert resolve(other.id, shared_ref) is None


def test_zip_rejects_names_with_drive_prefixes(workspace):
    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = approved_project(store, [ref])
    directory = put_artifact(artifacts, project.id, ref)
    (directory / "C:").mkdir()
    (directory / "C:" / "document.txt").write_text("Archivo")

    assert resolve(project.id, ref) is None


@pytest.mark.parametrize("location", ["content", "filename"])
def test_zip_rejects_recognizable_credentials(workspace, location):
    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = approved_project(store, [ref])
    directory = put_artifact(artifacts, project.id, ref)
    marker = "ghp_" + "a" * 24
    if location == "filename":
        (directory / marker).touch()
    else:
        (directory / "document.txt").write_text(marker)

    denied = resolve(project.id, ref) is None
    assert denied


@pytest.mark.parametrize("ref", ["../escape", "missing"])
def test_zip_requires_resolvable_uuid(workspace, ref):
    store, _, resolve = workspace
    project = approved_project(store, [ref])

    assert resolve(project.id, ref) is None


@pytest.mark.parametrize("entry", ["project", "artifact", "directory", "file", "hardlink"])
def test_zip_rejects_links(workspace, tmp_path, entry):
    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = approved_project(store, [ref])
    outside = tmp_path / "outside"
    outside.mkdir()
    private = outside / "private.txt"
    private.write_text("Privado")
    project_directory = artifacts.project(project.id)
    if entry == "project":
        (outside / ref).mkdir()
        project_directory.symlink_to(outside, target_is_directory=True)
    elif entry == "artifact":
        project_directory.mkdir()
        (project_directory / ref).symlink_to(outside, target_is_directory=True)
    else:
        directory = put_artifact(artifacts, project.id, ref)
        if entry == "hardlink":
            (directory / "link").hardlink_to(private)
        elif entry == "directory":
            (directory / "link").symlink_to(outside, target_is_directory=True)
        else:
            (directory / "link").symlink_to(private)

    assert resolve(project.id, ref) is None


@pytest.mark.parametrize("entry", ["project", "artifact", "directory", "file"])
def test_zip_rejects_links_after_enumeration(workspace, tmp_path, monkeypatch, entry):
    from timba import m05_artifacts

    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = approved_project(store, [ref])
    directory = put_artifact(artifacts, project.id, ref)
    nested = directory / "nested"
    nested.mkdir()
    file = nested / "document.txt"
    file.write_text("Aprobado")
    target = {"project": directory.parent, "artifact": directory, "directory": nested, "file": file}[entry]
    alternate = tmp_path / "alternate"
    if entry == "file":
        alternate.write_text("Privado")
    else:
        from shutil import copytree

        copytree(target, alternate)
        (alternate / file.relative_to(target)).write_text("Privado")

    def enumerate_and_replace(path):
        entries = enumerate_files(path)
        target.rename(target.with_suffix(".original"))
        target.symlink_to(alternate, target_is_directory=alternate.is_dir())
        return entries

    enumerate_files = m05_artifacts.artifact_files
    monkeypatch.setattr(m05_artifacts, "artifact_files", enumerate_and_replace)

    assert resolve(project.id, ref) is None


@pytest.mark.parametrize("limit", ["entries", "file", "total", "zip"])
def test_zip_enforces_resource_limits(workspace, limit):
    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = approved_project(store, [ref])
    directory = put_artifact(artifacts, project.id, ref)
    two_mib = 2 * 1024 * 1024
    if limit == "entries":
        for number in range(501):
            (directory / str(number)).touch()
    elif limit == "zip":
        random = Random(42)
        for number in range(8):
            (directory / str(number)).write_bytes(random.randbytes(two_mib))
    else:
        for number in range(9 if limit == "total" else 1):
            with (directory / str(number)).open("wb") as file:
                file.truncate(two_mib + (limit == "file"))

    assert resolve(project.id, ref) is None


def test_zip_entries_use_stable_metadata(workspace):
    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = approved_project(store, [ref])
    (put_artifact(artifacts, project.id, ref) / "resultado.txt").write_text("dato sintético")
    delivered = resolve(project.id, ref)
    with ZipFile(BytesIO(delivered.content)) as archive:
        assert archive.getinfo("resultado.txt").date_time == (1980, 1, 1, 0, 0, 0)


def test_artifact_zip_is_the_same_package_delivered_for_legacy_projects(workspace):
    from timba.m05_artifacts import artifact_zip

    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = approved_project(store, [ref])
    directory = put_artifact(artifacts, project.id, ref)
    (directory / "resultado.txt").write_text("Dato sintético")

    assert artifact_zip(directory) == resolve(project.id, ref).content


@pytest.mark.parametrize("change", ["unchanged", "changed_file", "missing_digest"])
def test_sealed_download_requires_the_approved_package(workspace, change):
    from timba.m05_artifacts import artifact_zip

    store, artifacts, resolve = workspace
    ref = str(uuid4())
    project = store.create("Ejemplo de entrega sellada")
    directory = put_artifact(artifacts, project.id, ref)
    document = directory / "resultado.txt"
    document.write_text("Dato sintético")
    expected_zip = artifact_zip(directory)
    digests = {} if change == "missing_digest" else {ref: sha256(expected_zip).hexdigest()}
    security = SecurityReport(controls=(), artifact_digests=digests)
    complete_project(store, project, [ref], security)
    if change == "changed_file":
        document.write_text("Contenido editado")

    download = resolve(project.id, ref)

    if change == "unchanged":
        assert download is not None
        assert download.content == expected_zip
    else:
        assert download is None
