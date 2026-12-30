"""Materialize regular index blobs only, without smudge filters or checkout."""
from __future__ import annotations

import io
import subprocess
from pathlib import Path

CONFIG_NAMES = {".code-guard.yml", ".code-guard.yaml", ".code-guard.json"}


def _entries(repo):
    data = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=repo)
    for item in data.split(b"\0"):
        if not item:
            continue
        meta, raw = item.split(b"\t", 1)
        mode, oid, stage = meta.split()
        if stage != b"0":
            raise ValueError("索引含未解决的冲突")
        name = raw.decode()
        if mode.startswith(b"100"):
            yield name, oid


def _write_batch(repo, dest, batch):
    data = subprocess.check_output(
        ["git", "cat-file", "--batch"], cwd=repo,
        input=b"".join(oid + b"\n" for _, oid in batch),
    )
    stream = io.BytesIO(data)
    for name, oid in batch:
        identity, kind, size = stream.readline().split()
        if identity != oid or kind != b"blob":
            raise ValueError("无法读取暂存内容")
        path = dest / name
        path.resolve().relative_to(dest.resolve())
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(stream.read(int(size)))
        if stream.read(1) != b"\n":
            raise ValueError("暂存内容不完整")


def populate(repo, dest, include):
    batch = []
    for name, oid in _entries(repo):
        if name in CONFIG_NAMES or include(name):
            batch.append((name, oid))
        if len(batch) == 64:
            _write_batch(repo, dest, batch)
            batch.clear()
    if batch:
        _write_batch(repo, dest, batch)
