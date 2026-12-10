#!/usr/bin/env bash
# Run from any directory with a local Docker engine. All database files live
# in the disposable container. The only host mount is the read-only driver.
set -euo pipefail
driver=$(cd "$(dirname "$0")/../files" && pwd)/pg-recovery
docker run --rm -i --network none --user postgres --tmpfs /pg:mode=1777 \
    -v "$driver:/driver:ro" --entrypoint bash "${POSTGRES_IMAGE:-postgres:18.7-bookworm}" -s <<'TEST'
set -euo pipefail
bin=$(pg_config --bindir)
mkdir -m 700 /pg/tmp
"$bin/initdb" -D /pg/data -A trust --no-locale >/dev/null
cat >> /pg/data/postgresql.auto.conf <<'CONF'
restore_command = '/bin/false'
recovery_target_name = 'missing'
recovery_target_action = 'shutdown'
CONF
touch /pg/data/recovery.signal
gen=$(cat /proc/sys/kernel/random/uuid)
printf '%s\n' "$gen" > /pg/data/pigsty-pitr.generation
printf 'plan-B restored %s\n' "$gen" > /pg/tmp/pitr.state
printf '%s\n' '100@LOG:  recovery stopping at restore point "old_A"' \
    '101@LOG:  shutdown at recovery target' >/pg/tmp/old-success
ln -s /pg/tmp/old-success /pg/tmp/recovery.log
cat > /pg/interrupt <<'HOOK'
set -T
trap 'case "$BASH_COMMAND" in *"-W start 9>&-"*) exit 79;; esac' DEBUG
HOOK
args=(/driver /pg/data 5499 "$bin" plan-B shutdown)
rc=0
BASH_ENV=/pg/interrupt bash "${args[@]}" recover || rc=$?
test "$rc" = 79
read -r _ phase current attempt _ < /pg/tmp/pitr.state
test "$phase" = replaying && test "$current" = "$gen"
test -f "/pg/tmp/recovery.$gen.$attempt.log" && test ! -s "/pg/tmp/recovery.$gen.$attempt.log"
ln -sfn /pg/tmp/old-success /pg/tmp/recovery.log
if timeout 75 bash "${args[@]}" recover; then echo 'accepted old shutdown evidence' >&2; exit 1; fi
read -r _ phase current next _ < /pg/tmp/pitr.state
test "$phase" = replaying && test "$current" = "$gen" && test "$next" != "$attempt"
test -s "/pg/tmp/recovery.$gen.$next.log"
if bash "${args[@]}" finish "$gen"; then echo 'allowed an unverified handoff' >&2; exit 1; fi
if "$bin/pg_ctl" -D /pg/data status; then exit 1; else test "$?" = 3; fi
echo 'PASS: stale shutdown log rejected before Patroni handoff'
TEST
