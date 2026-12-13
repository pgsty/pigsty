#!/usr/bin/env python3
"""Read Kafka storage IDs, server settings and recovery files without starting Kafka."""

import json
import os
import sys
from pathlib import Path


def read(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"expected a regular file at {path}")
    try:
        value = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    if not value.strip():
        raise ValueError(f"empty file {path}")
    return value


def properties(path):
    return dict(line.split("=", 1) for line in read(path).splitlines()
                if "=" in line and not line.startswith("#"))


def inspect(root, node, wipe=False, etc=Path("/etc/kafka")):
    storage = (root / "metadata", root / "data")
    for directory in (root, *storage, etc):
        if directory.resolve() != directory or (directory.exists() and not directory.is_dir()):
            raise ValueError(f"expected a dedicated directory at {directory}")
    meta, logs = [properties(path / "meta.properties") for path in storage]
    if meta or logs:
        if (not meta.get("cluster.id") or meta["cluster.id"] != logs.get("cluster.id")
                or not all(record.get("node.id") == str(node) and record.get("directory.id")
                           for record in (meta, logs))):
            raise ValueError(f"metadata and data must identify the same cluster and node {node}")
    elif any(path.exists() and any(path.iterdir()) for path in storage):
        raise ValueError(f"nonempty Kafka storage without valid meta.properties at {root}")
    mounted = os.path.ismount(root)
    if root.exists() and (wipe or not meta):
        other = set(os.listdir(root)) - {"data", "metadata"}
        if other and not (mounted and other == {"lost+found"}):
            raise ValueError(f"unrelated files or directories under {root}")
    config = properties(etc / "server.properties")
    keys = ("listeners", "process.roles", "log.dirs", "metadata.log.dir")
    return dict(meta=meta, mounted=mounted, manifest=read(etc / "manifest.yml"), secrets=read(etc / "secrets.yml"),
                config={key: config.get(key) for key in keys} if config else {})


if __name__ == "__main__":
    try:
        print(json.dumps(inspect(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "wipe")))
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
