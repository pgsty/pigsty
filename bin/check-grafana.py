#!/usr/bin/env python3
# -*- coding: utf-8 -*- #
#==============================================================#
# File      :   check-grafana.py
# Desc      :   check Grafana dashboards and drill-down links offline
# Ctime     :   2026-12-12
# Mtime     :   2026-12-13
# Path      :   bin/check-grafana.py
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#
"""Check Pigsty's Grafana dashboards offline, including classic and v2 layouts."""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit


DASHBOARDS = Path(__file__).resolve().parents[1] / "files" / "grafana"

# Context required when drilling into one object. Dashboard menu links can
# still open an unfiltered view. Query comparison panels can cover a whole DB.
CONTEXT = {
    "pgcat-database": ("dsn",),
    "pgcat-schema": ("dsn", "schema"),
    "pgcat-query": ("dsn", "query"),
    "pgcat-table": ("dsn", "relname"),
    "pgsql-instance": ("ins",),
    "pgsql-database": ("ins", "datname"),
    "pgsql-databases": ("cls", "datname"),
    "pgsql-query": ("ins", "datname"),
    "pgsql-table": ("ins", "datname", "relname"),
    "pgsql-service": ("svc",),
    "node-disk": ("id", "disk"),
}


def objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from objects(child)


def check_grid(items, errors):
    # Collapsed rows and v2 tabs each have their own coordinate space.
    placed = []
    for name, x, y, w, h in items:
        if (not all(type(i) is int for i in (x, y, w, h))
                or min(x, y) < 0 or min(w, h) < 1 or x + w > 24):
            errors.append(f"{name}: invalid 24-column grid position {(x, y, w, h)}")
            continue
        for other, left, top, right, bottom in placed:
            if x < right and x + w > left and y < bottom and y + h > top:
                errors.append(f"{name}: overlaps {other}")
        placed.append((name, x, y, x + w, y + h))


def classic_panels(panels, errors):
    grid = []
    for panel in panels:
        pos = panel["gridPos"]
        grid.append((panel["id"], pos["x"], pos["y"], pos["w"], pos["h"]))
        yield panel
        if panel.get("panels"):
            yield from classic_panels(panel["panels"], errors)
    check_grid(grid, errors)


def v2_panels(spec, variables, errors):
    elements = spec["elements"]
    references = Counter()
    for obj in objects(spec["layout"]):
        kind = obj.get("kind")
        if kind in ("TabsLayoutTab", "RowsLayoutRow"):
            variables.update(v["spec"]["name"] for v in obj["spec"].get("variables", []))
        if kind == "GridLayout":
            grid = []
            for item in obj["spec"]["items"]:
                pos = item["spec"]
                grid.append((pos["element"]["name"], pos["x"], pos["y"], pos["width"], pos["height"]))
            check_grid(grid, errors)
        if kind == "ElementReference":
            references[obj["name"]] += 1
    for name in sorted(set(elements) | set(references)):
        if name not in elements:
            errors.append(f"layout references missing element {name}")
        elif references[name] != 1:
            errors.append(f"{name}: referenced {references[name]} times in layout")
    for element in elements.values():
        yield element["spec"]


def check_fields(panel, errors):
    for obj in objects(panel):
        steps = obj.get("steps")
        if isinstance(steps, list) and steps:
            # Grafana exports the base threshold as null or zero.
            values = [s.get("value") for s in steps]
            if values[0] is None or values[0] == 0:
                values = values[1:]
            if (any(type(v) not in (float, int) for v in values)
                    or values != sorted(set(values))):
                errors.append(f"{panel['id']}: invalid threshold sequence {values}")
        for key in ("color", "fixedColor"):
            color = obj.get(key)
            if isinstance(color, str) and color.startswith("#"):
                if not re.fullmatch(r"#(?:[a-fA-F0-9]{3,4}|[a-fA-F0-9]{6}|[a-fA-F0-9]{8})", color):
                    errors.append(f"{panel['id']}: malformed color {color}")


def inspect_dashboard(raw, errors):
    v2 = raw.get("kind") == "Dashboard"
    if v2:
        uid = raw["metadata"]["name"]
        spec = raw["spec"]
        variables = {v["spec"]["name"] for v in spec.get("variables", [])}
        panels = v2_panels(spec, variables, errors)
    else:
        uid = raw["uid"]
        variables = {v["name"] for v in raw.get("templating", {}).get("list", [])}
        panels = classic_panels(raw["panels"], errors)

    ids, views = set(), set()
    for panel in panels:
        pid = panel["id"]
        if type(pid) is not int or pid <= 0 or pid in ids:
            errors.append(f"invalid or duplicate panel ID {pid}")
        ids.add(pid)
        if panel.get("type") == "row":
            continue
        views.add(pid)
        if v2:
            queries = [q["spec"] for q in panel["data"]["spec"]["queries"]]
        else:
            queries = panel.get("targets", [])
        refs = [q["refId"] for q in queries]
        if len(set(refs)) != len(refs) or not all(refs):
            errors.append(f"{pid}: duplicate or empty query refId")
        check_fields(panel, errors)
    if not uid or not views:
        errors.append("dashboard needs a UID and at least one panel")
    return uid, variables, views


def check_link(url, origin, catalog, errors):
    parts = urlsplit(url)
    uid = parts.path.split("/")[2]
    if uid not in catalog:
        errors.append(f"unknown dashboard {uid}")
        return
    variables, views = catalog[uid]
    # A multi-select variable may legitimately occur more than once.
    query = re.sub(r"\$\{(\w+):queryparam\}", r"var-\1=\1", parts.query)
    keys = set()
    supplied = set()
    for name, value in parse_qsl(query, keep_blank_values=True):
        if name in ("from", "to", "viewPanel") and name in keys:
            errors.append(f"{uid}: duplicate parameter {name}")
        keys.add(name)
        if name.startswith("var-") and name[4:] not in variables:
            errors.append(f"{uid}: unknown variable {name}")
        if name.startswith("var-") and value:
            supplied.add(name[4:])
        if name == "viewPanel" and re.sub("^panel-", "", value) not in views:
            errors.append(f"{uid}: missing panel {value}")
    if "viewPanel" in keys or any(k.startswith("var-") for k in keys):
        required = set(CONTEXT.get(uid, ()))
        if uid == origin == "pgsql-query":
            required.add("query")
        for name in sorted(required - supplied):
            errors.append(f"{uid}: missing drill-down parameter var-{name}")
    for name in set(re.findall(r"\$\{?([a-zA-Z_]\w*)", url)):
        if not name.startswith("__") and name not in catalog[origin][0]:
            errors.append(f"link to {uid} uses undefined source variable {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", "--dir", type=Path, default=DASHBOARDS, help="dashboard root")
    root = parser.parse_args().dir
    catalog, links, errors = {}, [], {}
    for path in sorted(root.rglob("*.json")):
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        issues = errors[path.relative_to(root)] = []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            uid, variables, panels = inspect_dashboard(raw, issues)
            if uid in catalog:
                issues.append(f"duplicate dashboard UID {uid}")
            catalog[uid] = variables, set(map(str, panels))
            for obj in objects(raw):
                url = obj.get("url")
                if isinstance(url, str) and url.startswith("/d/"):
                    links.append((url, uid, issues))
        except (KeyError, TypeError, ValueError, OSError, AttributeError) as exc:
            issues.append(f"invalid dashboard: {exc}")
    if not catalog:
        print(f"no dashboards found under {root}", file=sys.stderr)
        return 1
    for url, uid, issues in links:
        check_link(url, uid, catalog, issues)
    for path, issues in errors.items():
        for issue in issues:
            print(f"{path}: {issue}", file=sys.stderr)
    if any(errors.values()):
        return 1
    count = sum(len(views) for _, views in catalog.values())
    print(f"ok: {len(catalog)} dashboards, {count} panels, {len(links)} internal links")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
