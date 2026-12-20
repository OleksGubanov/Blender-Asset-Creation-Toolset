# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep source IDs unchanged and publish the batch only after every writer succeeds."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from . import fbx_shared_meshes as fbx


def restore_fbx(path, names):
    doc = fbx.Document.read(path.read_bytes())
    for record in doc.root(b"Objects").children:
        if record.name not in {b"Model", b"Geometry"}:
            continue
        uid, full, kind = record.values()
        front, sep, tail = full.partition(b"\x00\x01")
        prefix, pipe, suffix = front.decode().partition("|")
        if prefix in names:
            name = (names[prefix] + pipe + suffix).encode()
            record.props = fbx.scalar(uid, name + sep + tail, kind)
    with path.open("wb") as stream:
        doc.write(stream)


def restore_glb(path, names):
    data = path.read_bytes()
    magic, version, size, length, kind = struct.unpack_from("<4sIII4s", data)
    if magic != b"glTF" or version != 2 or size != len(data) or kind != b"JSON":
        raise ValueError("Invalid GLB output")
    doc = json.loads(data[20:20 + length])
    for section in ("nodes", "meshes", "scenes"):
        for entry in doc.get(section, []):
            if entry.get("name") in names:
                entry["name"] = names[entry["name"]]
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    with path.open("wb") as stream:
        stream.write(struct.pack("<4sIII4s", magic, version, size + len(header) - length, len(header), kind))
        stream.write(header)
        stream.write(memoryview(data)[20 + length:])


def restore_obj(path, names, mtl):
    import re
    token = re.compile(r"__ACT_(?:obj|geo)_\d+(?:\.\d+)?")
    lines = path.read_text(encoding="utf8").splitlines(keepends=True)
    with path.open("w", encoding="utf8", newline="\n") as stream:
        for line in lines:
            if line.startswith("mtllib "):
                line = "mtllib " + mtl + "\n"
            elif line.startswith(("o ", "g ")):
                line = token.sub(lambda m: "_".join(names.get(m[0], m[0]).split()), line)
            stream.write(line)


def finish(path, names, destination):
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError(f"Exporter did not write {destination.name}")
    if path.suffix == ".obj":
        restore_obj(path, names, destination.with_suffix(".mtl").name)
    elif names and path.suffix == ".fbx":
        restore_fbx(path, names)
    elif names and path.suffix == ".glb":
        restore_glb(path, names)


@contextmanager
def output_batch(directory):
    # Keep temporary outputs beside their destinations so that relative
    # texture paths are correct. The private directory reserves a unique prefix.
    directory.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=directory, prefix=".act-") as tmp:
        pending = {}

        def reserve(name, fmt):
            stem = Path(tmp).name + "-" + str(len(pending))
            suffix = {"GLTF": ".glb", "OBJ": ".obj", "FBX": ".fbx"}[fmt]
            temp = directory / (stem + suffix)
            dest = directory / (name + suffix)
            pending[temp] = dest
            if fmt == "OBJ":
                pending[temp.with_suffix(".mtl")] = dest.with_suffix(".mtl")
            return stem, temp, dest

        try:
            yield reserve
            for dest in pending.values():
                if dest.is_symlink() or (dest.exists() and not dest.is_file()):
                    raise ValueError(f"Cannot replace {dest.name}. Choose a regular file")
            backups = {}
            moved = []
            try:
                for temp, dest in pending.items():
                    if temp.exists():
                        if dest.exists():
                            backup = Path(tmp) / dest.name
                            os.replace(dest, backup)
                            backups[dest] = backup
                        os.replace(temp, dest)
                        moved.append(dest)
            except Exception:
                for dest in reversed(moved):
                    if dest not in backups:
                        dest.unlink()
                for dest, backup in backups.items():
                    os.replace(backup, dest)
                raise
        finally:
            for path in pending:
                path.unlink(missing_ok=True)
