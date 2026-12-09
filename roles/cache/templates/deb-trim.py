#!/usr/bin/env python3
"""Trim alternative pinentry providers and their exclusive DEB dependencies."""
import re
from collections import defaultdict
from email.parser import Parser
from fnmatch import fnmatchcase
from pathlib import Path
{% set aliases = package_map | default({}, true) %}
{% set major = pg_version | default(18, true) | string %}
{% set packages = repo_packages | default(repo_packages_default | default([])) %}
{% set extras = repo_extra_packages | default(repo_extra_packages_default | default([])) %}

REQUESTED = [
{% for groups in [packages, extras] %}
{% for group in ([groups] if groups is string else groups or []) %}
{% for token in group.replace(',', ' ').split() %}
{% set expanded = aliases.get(token, token).replace('${pg_version}', major).replace('$v', major) %}
{% for name in expanded.replace(',', ' ').split() %}
    {{ name | to_json }},
{% endfor %}
{% endfor %}
{% endfor %}
{% endfor %}
]

{% set urls = repo_url_packages | default([], true) %}
URL_FILENAMES = [
{% for item in ([urls] if urls is string or urls is mapping else urls) %}
    {{ ((item if item is string else item.name | default(item.url)).split('?')[0].split('#')[0] | basename) | to_json }},
{% endfor %}
]

EXACT_VERSION_RE = re.compile(r"\(\s*=\s*[^=<>)]+\)")


def parse_packages(index):
    records = []
    if not index.is_file():
        return records
    for block in re.split(r"\r?\n\r?\n+", index.read_text(encoding="utf-8", errors="replace").strip()):
        if not block.strip():
            continue
        pkg = Parser().parsestr(block)
        if pkg["Package"] and pkg["Filename"]:
            records.append(pkg)
    return records


def iter_dep_groups(pkg):
    for field in ("Depends", "Pre-Depends"):
        for group in pkg.get(field, "").split(","):
            raw_terms = [t.strip() for t in group.split("|") if t.strip()]
            if raw_terms:
                yield raw_terms


def dep_name(raw_term):
    return re.split(r"[\s:(]", raw_term.strip(), maxsplit=1)[0]


def reachable(graph, roots):
    seen = set(roots)
    stack = list(seen)
    while stack:
        more = graph[stack.pop()] - seen
        seen.update(more)
        stack.extend(more)
    return seen


def requested_keep(providers, files, repo):
    keep = set()
    for token in set(REQUESTED):
        pattern = token.partition("=")[0].partition("/")[0].partition(":")[0]
        if not pattern:
            continue
        if any(c in pattern for c in "*?["):
            for key, names in providers.items():
                if fnmatchcase(key, pattern):
                    keep.update(names)
        else:
            keep.update(providers.get(pattern, ()))
    for basename in URL_FILENAMES:
        if not basename.endswith(".deb") and (repo / basename).is_file():
            continue
        pattern = re.sub(r"\$\{[^}]+\}", "*", basename)
        matches = {n for n in files if any(fnmatchcase(fn, pattern) for fn in files[n])}
        if not matches:
            # get_url can use a server-supplied filename. Keep the full repo
            # when the inventory doesn't identify the downloaded file.
            return set(files)
        keep.update(matches)
    return keep


def trim_pinentry():
    repo = Path(".")
    packages = parse_packages(repo / "Packages")
    if not packages:
        return []

    providers = defaultdict(set)
    files = defaultdict(set)
    for pkg in packages:
        name = pkg["Package"]
        files[name].add(Path(pkg["Filename"]).name)
        providers[name].add(name)
        for virtual in pkg.get("Provides", "").split(","):
            if virtual.strip():
                providers[dep_name(virtual)].add(name)

    bad = providers["pinentry"] - {"pinentry-curses"}
    if "gpg-agent" not in files or "pinentry-curses" not in files or not bad:
        return []

    pinentry_group = ["pinentry-curses", "pinentry"]
    if not any(pinentry_group in iter_dep_groups(pkg) for pkg in packages if pkg["Package"] == "gpg-agent"):
        return []

    graph = defaultdict(set)
    exact_deps = defaultdict(set)
    for pkg in packages:
        name = pkg["Package"]
        for raw_terms in iter_dep_groups(pkg):
            if name == "gpg-agent" and raw_terms == pinentry_group:
                raw_terms = ["pinentry-curses"]
            for raw in raw_terms:
                targets = providers[dep_name(raw)]
                graph[name].update(targets)
                if EXACT_VERSION_RE.search(raw):
                    exact_deps[name].update(targets)

    branch = reachable(graph, bad)
    keep = (files.keys() - branch) | {"gpg-agent", "pinentry-curses"}
    keep.update(requested_keep(providers, files, repo))

    # Protect branch siblings version-locked (= ...) to retained packages
    # (e.g. dbus-user-session -> dbus-daemon, libx11-xcb1 -> libx11-6).
    kept = reachable(graph, keep)
    while True:
        locked = {n for n in (branch - kept - bad) if exact_deps[n] & kept}
        if not locked:
            break
        kept = reachable(graph, kept | locked)

    removed = []
    for name in sorted(branch - kept):
        for filename in sorted(files[name]):
            path = repo / filename
            if path.is_file():
                if not removed:
                    (repo / "repo_complete").unlink(missing_ok=True)
                path.unlink()
                removed.append(filename)
    return removed


if __name__ == "__main__":
    removed = trim_pinentry()
    if removed:
        print(f"trimmed {len(removed)} exclusive pinentry packages")
