"""Rebuild a synthetic installation lab from public Git objects and test fixtures."""

import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def local_path(root, name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
        raise ValueError("Unsafe installation path")
    return root / name


def git_blobs(revision, requests):
    tree = subprocess.check_output(
        ["git", "ls-tree", "-rz", revision], cwd=ROOT,
    )
    declared = {entry.split(b"\t", 1)[0].split()[-1].decode()
                for entry in tree.split(b"\0") if entry}
    ids = tuple(dict.fromkeys(requests))
    if not set(ids) <= declared:
        raise RuntimeError("Recipe references an object outside the public candidate")
    response = subprocess.check_output(
        ["git", "cat-file", "--batch"], cwd=ROOT,
        input=("".join(oid + "\n" for oid in ids)).encode("ascii"),
    )
    blobs = {}
    with io.BytesIO(response) as stream:
        for oid in ids:
            ref, kind, length = stream.readline().split()
            if ref.decode() != oid or kind != b"blob":
                raise RuntimeError("Unexpected Git object from candidate")
            blobs[oid] = stream.read(int(length))
            if stream.read(1) != b"\n":
                raise RuntimeError("Truncated Git object")
    return blobs


def build(target):
    recipe = json.loads((HERE / "recipe.json").read_text(encoding="utf-8"))
    files = recipe["runtime_files"]
    objects = git_blobs(recipe["revision"], (row["git_blob"] for row in files.values()
                                             if "git_blob" in row))
    target.mkdir(parents=True, exist_ok=False)
    for name, row in files.items():
        if row.get("wrapper"):
            content = local_path(HERE / "wrappers", name).read_bytes()
        else:
            content = objects[row["git_blob"]]
        if hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise RuntimeError(f"Unexpected SHA-256: {name}")
        destination = local_path(target, name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    manifest = {"commit": recipe["revision"], "schema": recipe["schema"],
                "files": {name: row["sha256"] for name, row in files.items()}}
    (target / "MANIFESTO.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8",
    )
    print(f"Rebuilt {len(files)} byte-matching runtime files")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve())
