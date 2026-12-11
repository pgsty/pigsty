"""Select the rewind binary for a Mimus instance with pg_tde preloaded."""

import posixpath
import re

GUC_ESCAPES = {b"b": b"\b", b"f": b"\f", b"n": b"\n", b"r": b"\r", b"t": b"\t"}
# SplitDirectoriesString: only a leading quote quotes a path; "" escapes a quote.
PRELOAD_ENTRY = re.compile(rb'\s*(?:"((?:[^"]|"")*)"\s*|([^",\s][^,]*))(?=,|\Z)')


def _unescape_guc(match):
    escaped = match.group(1)
    if escaped is None:
        return b"'"
    if b"0" <= escaped[:1] <= b"7":
        return bytes([int(escaped, 8) & 0xff])
    return GUC_ESCAPES.get(escaped, escaped)


def pg_preloads_tde(value):
    libraries = str(value).encode("utf-8")
    # Older inventories supply a guc-file.l STRING, optionally followed by a comment.
    literal = re.fullmatch(rb"'((?:[^'\\\n]|\\.|'')*)'(?:[ \t\r]*#[^\n]*)?", libraries.strip(b" \t\r\n"))
    if literal:
        libraries = re.sub(rb"''|\\([0-7]{1,3}|.)", _unescape_guc, literal.group(1)).partition(b"\0")[0]

    # PostgreSQL discards the whole list on a syntax error, even after a valid entry.
    offset = 0
    found = False
    while True:
        entry = PRELOAD_ENTRY.match(libraries, offset)
        if entry is None:
            return False
        quoted, unquoted = entry.groups()
        name = unquoted.rstrip() if quoted is None else quoted.replace(b'""', b'"')
        # PostgreSQL truncates to MAXPGPATH - 1 bytes before canonicalizing the path.
        if posixpath.basename(posixpath.normpath(name[:1023])) in (b"pg_tde", b"pg_tde.so"):
            found = True
        if entry.end() == len(libraries):
            return found
        offset = entry.end() + 1


class FilterModule(object):
    def filters(self):
        return {"pg_preloads_tde": pg_preloads_tde}
