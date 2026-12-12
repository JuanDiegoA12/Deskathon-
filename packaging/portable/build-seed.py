"""Build the read-only NoCloud installation medium from the approved Docker export."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
IMAGE = "7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390"


ARCHIVE_SHA256 = "7ea09d218c17206c57ed88e8b2b8034afda84986ac5447253e7e025059990101"


def copy_approved_image(path, destination):
    shutil.copyfile(path, destination)
    with destination.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("La exportación difiere del archivo aprobado de Juan.")
    # Docker's containerd store identifies this image by the OCI index,
    # not the architecture-specific configuration in manifest.json.
    with tarfile.open(destination) as archive:
        index = json.load(archive.extractfile("index.json"))
        if [m["digest"] for m in index["manifests"]] != [f"sha256:{IMAGE}"]:
            raise ValueError("El índice OCI difiere de la imagen aprobada.")
        for info in archive:
            if info.isfile() and info.name.startswith("blobs/sha256/"):
                digest = hashlib.file_digest(archive.extractfile(info), "sha256").hexdigest()
                if digest != info.name.rsplit("/", 1)[1]:
                    raise ValueError("Un blob OCI difiere de su huella.")


def build(image, destination):
    if destination.exists():
        raise ValueError("El destino ya existe.")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        work = Path(temporary)
        files = work / "media"
        files.mkdir()
        sandbox = files / "sandbox.tar"
        copy_approved_image(image, sandbox)
        subprocess.run(["git", "archive", "--format=tar.gz", "-o", str(files / "timba.tar.gz"),
                        "HEAD", "timba", "tests/acceptance", "tests/__init__.py",
                        "pyproject.toml", "scripts/demo_fase6.sh"], cwd=ROOT, check=True)
        for name in ("user-data", "meta-data", "provision.sh", "desktop.sh"):
            shutil.copyfile(HERE / name, files / name)
        lock = files / "runtime.lock"
        shutil.copyfile(HERE / "runtime.lock", lock)
        cache = os.getenv("TIMBA_RELEASE_WHEELS")
        source = ["--no-index", "--find-links", cache] if cache else ["--index-url", "https://pypi.org/simple"]
        subprocess.run([sys.executable, "-m", "pip", "download", "--disable-pip-version-check",
                        "--require-hashes", "--no-deps", "--only-binary=:all:", "--implementation", "cp",
                        "--platform", "manylinux2014_x86_64", "--python-version", "3.12", *source,
                        "-r", str(lock), "-d", str(files / "wheels")], check=True)
        output = work / "seed.iso"
        subprocess.run(["genisoimage", "-quiet", "-V", "cidata", "-J", "-R", "-o",
                        str(output), str(files)], check=True)
        destination.hardlink_to(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sandbox", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.sandbox, args.destination.absolute())
