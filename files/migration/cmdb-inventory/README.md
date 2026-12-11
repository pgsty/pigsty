# Repair the CMDB dynamic inventory view

Use this migration on an existing CMDB whose `pigsty.inventory` view fails on an empty database or a group with no hosts. New databases use the corrected view in `files/cmdb.sql`. Running that full initialization script on an existing database replaces the `pigsty` and `pglog` schemas.

Run the following from this directory as the view owner, against a copy first. Set `target` to the reviewed libpq service. Keep the rollback file until acceptance is complete.

```bash
set -eu
umask 077
target='service=cmdb_review'
saved=$(mktemp -d)
psql -XqAtw -v ON_ERROR_STOP=1 -d "$target" -f save-rollback.sql > "$saved/rollback.sql"
test -s "$saved/rollback.sql"
```

Review the saved query against `inventory-view.sql`. Carry forward any site-specific filters or variable precedence before applying a customized migration. The migration checks the reviewed definition's fingerprint, refuses custom view options and waits up to five seconds for locks. It checks the declarations, groups and host memberships inside the transaction.

The replacement merges group variables by `ansible_group_priority` and group name, then applies inline host variables in declaration order. Older imports can give multiple declarations the same creation time. If those declarations set conflicting values on the same host, the last group name in `C` collation wins. Check those hosts against the original YAML inventory.

```bash
reviewed=$(awk 'NR == 1 && $2 == "cmdb-view-sha256" {print $3}' "$saved/rollback.sql")
psql -Xw -v reviewed_sha256="$reviewed" -d "$target" -f migrate.sql
pig inv cmdb check -d "$target"
```

Verify a known group with the deployment's CMDB-backed `ansible-inventory --graph`. To restore the original view, verify that this migration is still the last change to the view and run the following against the same database. The declarations present at rollback time are preserved.

```bash
psql -Xw -1 -v ON_ERROR_STOP=1 -d "$target" -c "SET LOCAL lock_timeout = '5s'" -f "$saved/rollback.sql"
psql -XqAtw -v ON_ERROR_STOP=1 -d "$target" -f save-rollback.sql > "$saved/readback.sql"
cmp "$saved/rollback.sql" "$saved/readback.sql"
```
