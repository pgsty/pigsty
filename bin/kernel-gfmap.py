#!/usr/bin/env python3
# -*- coding: utf-8 -*- #
#==============================================================#
# File      :   kernel-gfmap.py
# Desc      :   check or sync Grafana PostgreSQL kernel mappings
# Ctime     :   2026-12-11
# Mtime     :   2026-12-11
# Path      :   bin/kernel-gfmap.py
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#
"""Check the embedded Grafana kernel mappings, or synchronize them with --write."""

import argparse
import json
import re
import sys
from copy import deepcopy
from pathlib import Path


DASHBOARDS = Path(__file__).resolve().parents[1] / "files/grafana/pgsql"
_WS = re.compile(r"[ \t\r\n]*")


def read_utf8(path):
    with path.open("r", encoding="utf-8", newline="") as src:
        return src.read()


def write_utf8(path, content):
    with path.open("w", encoding="utf-8", newline="") as dst:
        dst.write(content)


def _skip_ws(source, pos):
    return _WS.match(source, pos).end()


def find_json_span(source, path):
    """Return the (start, end) character offsets of the JSON value at `path`."""
    decoder = json.JSONDecoder()
    pos = _skip_ws(source, 0)
    for step in path:
        if isinstance(step, str):
            if source[pos] != "{":
                raise ValueError(f"expected JSON object at offset {pos} for key {step!r}")
            pos = _skip_ws(source, pos + 1)
            match = None
            while source[pos] != "}":
                key, pos = decoder.raw_decode(source, pos)
                pos = _skip_ws(source, pos)
                if source[pos] != ":":
                    raise ValueError(f"expected ':' at offset {pos}")
                val_start = _skip_ws(source, pos + 1)
                if key == step:
                    match = val_start
                _, pos = decoder.raw_decode(source, val_start)
                pos = _skip_ws(source, pos)
                if source[pos] == ",":
                    pos = _skip_ws(source, pos + 1)
            if match is None:
                raise KeyError(f"JSON key {step!r} not found")
            pos = match
        elif isinstance(step, int):
            if source[pos] != "[":
                raise ValueError(f"expected JSON array at offset {pos} for index {step}")
            pos = _skip_ws(source, pos + 1)
            idx = 0
            match = None
            while source[pos] != "]":
                if idx == step:
                    match = pos
                    break
                _, pos = decoder.raw_decode(source, pos)
                pos = _skip_ws(source, pos)
                if source[pos] == ",":
                    pos = _skip_ws(source, pos + 1)
                idx += 1
            if match is None:
                raise IndexError(f"JSON array index {step} out of range")
            pos = match
        else:
            raise TypeError(f"unsupported path segment: {step!r}")
    _, end = decoder.raw_decode(source, pos)
    return pos, end


def version_fields(panels, prefix=("panels",)):
    for idx, panel in enumerate(panels):
        if not isinstance(panel, dict):
            continue
        panel_path = (*prefix, idx)
        yield from version_fields(panel.get("panels") or [], (*panel_path, "panels"))
        for transform in panel.get("transformations") or []:
            if not isinstance(transform, dict) or transform.get("id") != "organize":
                continue
            rename = (transform.get("options") or {}).get("renameByName") or {}
            field = rename.get("ver_str")
            panel_id = panel.get("id")
            if field == "Kernel":
                overrides = (panel.get("fieldConfig") or {}).get("overrides") or []
                ov_matches = [
                    (ov_idx, ov)
                    for ov_idx, ov in enumerate(overrides)
                    if isinstance(ov, dict) and ov.get("matcher") == {"id": "byName", "options": field}
                ]
                if len(ov_matches) != 1:
                    raise ValueError(
                        f"panel {panel_id} ({field}): expected 1 byName override, found {len(ov_matches)}"
                    )
                ov_idx, override = ov_matches[0]
                props = override.get("properties") or []
                prop_matches = [
                    (prop_idx, prop)
                    for prop_idx, prop in enumerate(props)
                    if isinstance(prop, dict) and prop.get("id") == "mappings"
                ]
                if len(prop_matches) != 1:
                    raise ValueError(
                        f"panel {panel_id} ({field}): expected 1 mappings property, found {len(prop_matches)}"
                    )
                prop_idx, prop = prop_matches[0]
                if not isinstance(prop.get("value"), list):
                    raise ValueError(f"panel {panel_id} ({field}): mappings value is not a list")
                yield (
                    panel_id,
                    field,
                    prop["value"],
                    (*panel_path, "fieldConfig", "overrides", ov_idx, "properties", prop_idx, "value"),
                )
            elif field == "Version" and panel.get("type") == "stat":
                defaults = (panel.get("fieldConfig") or {}).get("defaults") or {}
                mappings = defaults.get("mappings")
                if not isinstance(mappings, list):
                    raise ValueError(f"panel {panel_id} ({field}): defaults.mappings is not a list")
                yield (
                    panel_id,
                    field,
                    mappings,
                    (*panel_path, "fieldConfig", "defaults", "mappings"),
                )


def reference_mappings(dashboards):
    overview_path = dashboards / "pgsql-overview.json"
    overview = json.loads(read_utf8(overview_path))
    matches = [
        rules
        for panel, field, rules, _ in version_fields(overview.get("panels") or [])
        if (panel, field) == (70, "Kernel")
    ]
    if len(matches) != 1:
        raise ValueError(
            f"expected 1 Kernel mapping in {overview_path.name} panel 70, found {len(matches)}"
        )
    kernel = matches[0]
    if not kernel:
        raise ValueError("PGSQL Overview panel 70 has no kernel mappings")
    version = deepcopy(kernel)
    for rule in version:
        result = (rule.get("options") or {}).get("result")
        if isinstance(result, dict):
            result.pop("text", None)
    return {"Kernel": kernel, "Version": version}


def replace_array(source, path, old, new):
    # A dashboard dump has its own compact layout. Replace only the target
    # JSON array at `path` and preserve the rest of the exported file byte for byte.
    start, end = find_json_span(source, path)
    actual, actual_end = json.JSONDecoder().raw_decode(source, start)
    if actual != old or actual_end != end:
        raise ValueError(f"unexpected JSON value at {path}")
    line = source[source.rfind("\n", 0, start) + 1:start]
    indent = line[:len(line) - len(line.lstrip())]
    rows = [
        indent + "  " + json.dumps(item, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
        for item in new
    ]
    body = "[\n" + ",\n".join(rows) + "\n" + indent + "]" if rows else "[]"
    return source[:start] + body + source[end:]


def sync_dashboards(dashboards, write=False):
    if not dashboards.is_dir():
        raise ValueError(f"dashboard directory not found: {dashboards}")
    reference = reference_mappings(dashboards)
    stale = []
    checked_panels = 0
    checked_files = 0
    for path in sorted(dashboards.glob("*.json")):
        original = source = read_utf8(path)
        dashboard = json.loads(source)
        if not isinstance(dashboard, dict):
            continue
        fields = list(version_fields(dashboard.get("panels") or []))
        if fields:
            checked_files += 1
        for panel_id, field, current, json_path in fields:
            checked_panels += 1
            expected = reference[field]
            if current != expected:
                stale.append(f"{path.name} panel {panel_id} ({field})")
                if write:
                    source = replace_array(source, json_path, current, expected)
                    current[:] = deepcopy(expected)
        if source != original:
            if json.loads(source) != dashboard or read_utf8(path) != original:
                raise ValueError(f"dashboard changed while synchronizing {path}")
            write_utf8(path, source)
    return stale, checked_panels, checked_files, len(reference["Kernel"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-w", "--write", action="store_true",
        help="update out-of-sync dashboard JSON files in place",
    )
    parser.add_argument(
        "-d", "--dir", type=Path, default=DASHBOARDS,
        help=f"PGSQL dashboard directory (default: {DASHBOARDS})",
    )
    args = parser.parse_args()
    try:
        stale, checked_panels, checked_files, rule_count = sync_dashboards(
            args.dir, write=args.write
        )
    except (OSError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not stale:
        print(
            f"ok: {checked_panels} panels across {checked_files} dashboards in sync "
            f"({rule_count} mappings)"
        )
        return 0
    prefix = "updated: " if args.write else "out of sync: "
    for item in stale:
        print(prefix + item)
    return 0 if args.write else 1


if __name__ == "__main__":
    raise SystemExit(main())
