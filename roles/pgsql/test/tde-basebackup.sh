#!/usr/bin/env bash
#==============================================================#
# File      :   tde-basebackup.sh
# Desc      :   test WAL selection for Patroni and PITR replica clones
# Ctime     :   2026-12-13
# Mtime     :   2026-12-13
# Path      :   roles/pgsql/test/tde-basebackup.sh
# Deps      :   bash, sed, diff
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export work guc source_state

# Stub both clients so the test runs offline.
cat >"$work/psql" <<'SH'
#!/usr/bin/env bash
set -eu
echo "${!#}" >>"$work/probes"
[[ "$*" == *'dbname=replication replication=true'* && "${!#}" == "SHOW $guc" ]] || exit 2
case "$source_state" in
    missing) echo 'ERROR:  42704' >&2; exit 1 ;;
    failed)  echo off; exit 1 ;;
    *)       echo "$source_state" ;;
esac
SH
cat >"$work/pg_basebackup" <<'SH'
#!/usr/bin/env bash
printf '%s\n' "$@" >>"$work/calls"
exit "${result:-0}"
SH
chmod +x "$work/psql" "$work/pg_basebackup"

# Check both kernel settings and preserve pg_basebackup arguments and exit status.
dsn='host=source port=5432 user=replicator'
args=('--pgdata=/path with spaces' -X stream "--dbname=$dsn" --checkpoint=fast --progress)
for guc in pg_tde.wal_requires_tde mimus_wal_requires_tde; do
    sed -e "s/^bin=.*/bin=\$work/" -e "s/^guc=.*/guc=$guc/" "$root/templates/pg-tde-basebackup" >"$work/run"
    for source_state in on off; do
        method=fetch
        if [[ $source_state == off ]]; then method=stream; fi
        [[ $(bash "$work/run" --wal-method-for "$dsn") == "$method" ]]
        : >"$work/calls"
        bash "$work/run" "${args[@]}"
        printf '%s\n' "${args[0]}" -X "$method" "${args[@]:3}" | diff - "$work/calls"
    done
    : >"$work/calls"
    for source_state in missing failed unknown; do
        : >"$work/probes"
        if bash "$work/run" --wal-method-for "$dsn" 2>/dev/null; then exit 1; fi
        if bash "$work/run" "${args[@]}" 2>/dev/null; then exit 1; fi
        printf 'SHOW %s\n' "$guc" "$guc" | diff - "$work/probes"
    done
    source_state=off
    if bash "$work/run" "${args[0]}" -X stream 2>/dev/null; then exit 1; fi
    [[ ! -s "$work/calls" ]]
    bash "$work/run" --version
    [[ $(<"$work/calls") == --version ]]
    : >"$work/calls"
    rc=0
    result=7 bash "$work/run" "${args[@]}" || rc=$?
    [[ $rc == 7 ]]
    printf '%s\n' "${args[@]}" | diff - "$work/calls"
done

# Kernels without a TDE setting skip the replication probe.
: >"$work/probes"
: >"$work/calls"
sed -e "s/^bin=.*/bin=\$work/" -e 's/^guc=.*/guc=/' "$root/templates/pg-tde-basebackup" >"$work/run"
bash "$work/run" "${args[@]}"
[[ ! -s "$work/probes" ]]
printf '%s\n' "${args[@]}" | diff - "$work/calls"
echo 'PASS pg_tde replica WAL selection and failure handling'
