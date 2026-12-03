#!/usr/bin/env python3
"""Copy stopped-stack state into a new, guarded shared-state directory."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys


MARKER = ".charts-state-ready"
LAYOUT = "charts-state-layout-v1"
METADATA_STATE = ".charts-metadata-backfill-state.json"


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _copy_file(source: Path, destination: Path, uid: int, gid: int) -> None:
    if not stat.S_ISREG(source.lstat().st_mode):
        raise ValueError(f"Not a regular file: {source}")
    before = _digest(source)
    with source.open("rb") as src, destination.open("xb") as dst:
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())
    shutil.copystat(source, destination, follow_symlinks=False)
    os.chown(destination, uid, gid)
    if before != _digest(destination) or before != _digest(source):
        raise ValueError(f"Source changed or copy verification failed: {source}")


def _copy_status(source: Path, destination: Path, uid: int, gid: int) -> None:
    if not stat.S_ISDIR(source.lstat().st_mode):
        raise ValueError(f"Not a directory: {source}")
    destination.mkdir(mode=0o700)
    for path in sorted(source.iterdir()):
        target = destination / path.name
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            _copy_status(path, target, uid, gid)
        else:
            _copy_file(path, target, uid, gid)
    shutil.copystat(source, destination, follow_symlinks=False)
    os.chown(destination, uid, gid)


def migrate(charts: Path, music: Path, target: Path, uid: int, gid: int,
            require_selection: bool, extra_state: tuple[str, ...] = ()) -> None:
    if not charts.is_dir() or not music.is_dir():
        raise ValueError("Both original Charts and Music directories must exist.")
    if charts.is_symlink() or music.is_symlink() or target.is_symlink():
        raise ValueError("Source and destination roots must not be symlinks.")
    if target.exists():
        raise ValueError(f"Destination already exists; inspect it first: {target}")
    if not target.parent.is_dir():
        raise ValueError(f"Destination parent does not exist: {target.parent}")
    resolved_target = target.resolve()
    if any(resolved_target.is_relative_to(root.resolve()) for root in (charts, music)):
        raise ValueError("The destination must be outside the original music directories.")
    for name in extra_state:
        if not name or Path(name).name != name or name in (".", ".."):
            raise ValueError(f"Extra state must be a filename in Charts: {name}")
        if name.endswith(".lock"):
            raise ValueError(f"Extra state cannot be a lock file: {name}")
        if not (charts / name).exists() and not (charts / name).is_symlink():
            raise ValueError(f"Extra state is missing: {name}")
    sources = {}
    for path in sorted(charts.iterdir()):
        name = path.name
        if not (name.startswith((".charts-", ".songrequest-", ".artist-data-",
                                ".artist-selection-"))
                or (name.startswith("missing") and name.endswith(".txt"))
                or name in extra_state
                or name in (".resync-requested", ".hitparade-resync-requested",
                            ".energy-resync-requested")):
            continue
        if name.endswith(".lock"):
            continue
        mode = path.lstat().st_mode
        if name == ".charts-status":
            if not stat.S_ISDIR(mode):
                raise ValueError(f"Status is not a directory: {path}")
        elif not stat.S_ISREG(mode):
            raise ValueError(f"State is not a regular file: {path}")
        sources[name] = path
    metadata = music / METADATA_STATE
    if metadata.exists() or metadata.is_symlink():
        if METADATA_STATE in sources:
            raise ValueError(f"Two sources for {METADATA_STATE}; resolve manually.")
        if not stat.S_ISREG(metadata.lstat().st_mode):
            raise ValueError(f"State is not a regular file: {metadata}")
        sources[METADATA_STATE] = metadata
    selection = sources.get(".charts-artist-selection.json")
    if require_selection:
        if selection is None:
            raise ValueError("Required artist selection is missing; nothing copied.")
        with selection.open(encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict) or not isinstance(data.get("artists"), dict):
            raise ValueError("Artist selection has an invalid structure.")
    if MARKER in sources:
        raise ValueError("A state-layout marker already exists in the source.")

    target.mkdir(mode=0o700)
    for name, source in sources.items():
        if name == ".charts-status":
            _copy_status(source, target / name, uid, gid)
        else:
            _copy_file(source, target / name, uid, gid)
        print(f"Copied and verified: {name}")
    os.chown(target, uid, gid)
    target.chmod(0o750)
    marker = target / MARKER
    with (target / (MARKER + ".tmp")).open("x", encoding="ascii") as file:
        file.write(LAYOUT + "\n")
        file.flush()
        os.fchown(file.fileno(), uid, gid)
        os.fchmod(file.fileno(), 0o640)
        os.fsync(file.fileno())
    print(f"State copied to {target}; original files remain unchanged.")
    os.replace(target / (MARKER + ".tmp"), marker)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--charts", required=True, type=Path)
    parser.add_argument("--music", required=True, type=Path)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--uid", required=True, type=int)
    parser.add_argument("--gid", required=True, type=int)
    parser.add_argument("--require-selection", action="store_true")
    parser.add_argument("--extra-state", action="append", default=[],
                        help="additional state filename in Charts (repeatable)")
    args = parser.parse_args()
    try:
        migrate(args.charts, args.music, args.target, args.uid, args.gid,
                args.require_selection, tuple(args.extra_state))
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Migration stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
