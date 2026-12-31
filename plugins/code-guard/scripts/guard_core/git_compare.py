"""Compare regular Git blobs with working files under one effective policy."""
from hashlib import sha256
from itertools import batched
from pathlib import Path
import subprocess

from .common_checks import find_import_cycles
from .config import load_config
from .index_view import read_blobs
from .runner import analyze_source, detect_language, is_excluded
from .relocations import fingerprints
from .snapshot import summarize_files


def _git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root)


def _entries(root, commit):
    for item in _git(root, "ls-tree", "-rz", commit).split(b"\0"):
        if item.startswith(b"100"):
            info, name = item.split(b"\t", 1)
            yield name.decode(), info.split()[2]


def _working_files(root, include):
    names = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for raw in sorted(set(names.split(b"\0"))):
        name = raw.decode()
        if not include(name):
            continue
        path = root / name
        if path.is_file() and path.resolve() == path:
            yield name, path.read_bytes()


def _analyze(path, source, config):
    signatures = {}

    def observe(analysis, source, parsed):
        signatures.update(fingerprints(analysis, source, parsed))

    return analyze_source(path, source, config, observe=observe), signatures


def _snapshot(root, scope, sources, config, cache):
    files, identities = {}, {}
    for path, data in sources:
        # One comparison, one policy. Path matters for rules and import resolution.
        source = data.decode("utf-8", errors="ignore").replace("\r\n", "\n")
        key = path, sha256(source.encode("utf-8")).digest()
        if key not in cache:
            cache[key] = _analyze(path, source, config)
        files[path], signatures = cache[key]
        identities.update(signatures)
    cycles = find_import_cycles(files, set(files), config)
    return summarize_files(root, scope, files.values(), cycles, config, identities)


def git_snapshots(root, ref, target, config_path):
    if _git(root, "rev-parse", "--show-prefix").strip():
        raise ValueError("--repo must be the Git working tree root")
    commit = _git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    scope = Path(target or ".")
    if target == "" or scope.anchor or ".." in scope.parts:
        raise ValueError("--target must be repository-relative")
    config = load_config(root, config_path)

    def include(name):
        return Path(name).is_relative_to(scope) and detect_language(name) and not is_excluded(name, config)

    entries = (entry for entry in _entries(root, commit) if include(entry[0]))
    blobs = (blob for batch in batched(entries, 64) for blob in read_blobs(root, batch))
    cache = {}
    before = _snapshot(root, scope.as_posix(), blobs, config, cache)
    after = _snapshot(root, scope.as_posix(), _working_files(root, include), config, cache)
    if not before["files"] and not after["files"]:
        raise ValueError("No supported files in either revision")
    return commit, before, after
