import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile

import pytest

path = Path(__file__).parents[1] / "packaging/portable/build-seed.py"
spec = importlib.util.spec_from_file_location("portable_seed", path)
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


def test_portable_seed_refuses_unapproved_archive(tmp_path):
    source = tmp_path / "source.tar"
    source.write_bytes(b"unapproved")
    with pytest.raises(ValueError, match="archivo aprobado"):
        seed.copy_approved_image(source, tmp_path / "copy.tar")


@pytest.mark.parametrize("damaged", [False, True])
def test_portable_seed_preserves_verified_oci_archive(tmp_path, monkeypatch, damaged):
    blob = b"synthetic index"
    digest = hashlib.sha256(blob).hexdigest()
    source, copy = tmp_path / "source.tar", tmp_path / "copy.tar"
    index = json.dumps({"manifests": [{"digest": "sha256:" + digest}]}).encode()
    with tarfile.open(source, "w") as archive:
        for name, data in {"index.json": index, "blobs/sha256/" + digest: b"damaged" if damaged else blob}.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    monkeypatch.setattr(seed, "IMAGE", digest)
    monkeypatch.setattr(seed, "ARCHIVE_SHA256", hashlib.sha256(source.read_bytes()).hexdigest())
    if damaged:
        with pytest.raises(ValueError, match="blob OCI"):
            seed.copy_approved_image(source, copy)
    else:
        seed.copy_approved_image(source, copy)
        assert copy.read_bytes() == source.read_bytes()
