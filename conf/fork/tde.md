# OpenBao and pg_tde on a single node

[fork/mimus](mimus.yml) and [fork/pgtde](pgtde.yml) start PostgreSQL with `pg_tde` preloaded
and encrypt the local pgBackRest repository with a separate passphrase.
The `vault` group reserves the same host for OpenBao.

| Template     | Database (`tde_database`) | Login (`tde_user`) | Key provider             |
|--------------|---------------------------|--------------------|--------------------------|
| `fork/mimus` | `mimus`                   | `dbuser_mimus`     | OpenBao KV v2 over HTTPS |
| `fork/pgtde` | `meta`                    | `dbuser_meta`      | OpenBao KV v2 over HTTPS |

Stop after step 1 for ordinary tables. Complete steps 2 and 3 for encrypted tables,
then step 4 for encrypted WAL. **Keep application traffic off until step 4 is complete**
if you need encryption from the first write.

Mimus selects `tde,mysql` and listens on loopback for MySQL. For Babelfish, keep `pg_tde`,
select only the Babelfish protocol and use the TDS login and its physical database.
Reconnect through TDS to verify encryption. This procedure leaves temporary objects unchanged.


## 1. Deploy PostgreSQL

Choose one template for a fresh installation. Include `localhost` for the CA play.

```bash
./bootstrap
./configure -c fork/mimus -g     # or ./configure -c fork/pgtde -g
bin/validate pigsty.yml
./deploy.yml -i pigsty.yml -l 'localhost,pg-meta'
```

The application login still creates ordinary heap tables. Back up
`files/pki/pgbackrest/<pg_cluster>/cipher` separately and check the initial backup.


## 2. Deploy OpenBao

Run this after PostgreSQL is up. Both templates define the `vault` group and TLS hostname.
This step leaves database settings and application logins unchanged.

```bash
./vault.yml -i pigsty.yml -l vault
```


## 3. Enable table encryption

The admin node must resolve `vault.pigsty` and have the original Pigsty CA and
`files/pki/vault/init.json`. Run [pgsql-tde.yml](../../pgsql-tde.yml) against the primary.
Only this playbook invokes the [pg_tde role](../../roles/pg_tde/).

```bash
./pgsql-tde.yml -i pigsty.yml -l pg-meta --check
./pgsql-tde.yml -i pigsty.yml -l pg-meta
```

`--check` checks the inventory, local files and database state on an existing deployment.
The full run performs these steps in order.

1. Check the primary, login and existing providers. Create separate 32-byte database and WAL keys
   under `tde/<pg_cluster>` using create-only writes. [KV v2](https://openbao.org/docs/secrets/kv/kv-v2/) keeps the version history.
2. Install a read-only token outside PGDATA. The [provider](https://docs.percona.com/pg-tde/global-key-provider-configuration/vault.html)
   stores the token and CA file paths. OpenBao admin credentials stay on the admin node.
3. Verify both keys, save a Raft snapshot and check pgBackRest archiving.
4. Set the encrypted table defaults for `tde_user` in `tde_database`. Other logins and databases keep their settings.

Reruns check existing key identities. Investigate missing keys, unexpected providers or policy
conflicts before continuing. **Never recreate a missing key under its old name.**

Reconnect application sessions and recycle pooled connections. Verify the login defaults.

```sql
SHOW default_table_access_method;  -- tde_heap
SHOW pg_tde.enforce_encryption;    -- on
```

Check persistent tables and indexes with `public.pg_tde_is_encrypted`. Existing heap tables stay
unencrypted. Plan [table rewrites](https://docs.percona.com/pg-tde/test.html) separately and allow for locks,
extra disk space and WAL. WAL can contain plaintext until step 4.


## 4. Enable WAL encryption

Complete [server key registration](https://docs.percona.com/pg-tde/wal-encryption.html) in step 3 first.
The archive helpers leave WAL encryption off. Uncomment `pg_tde.wal_encrypt: 'on'` under
`pg_parameters` in the generated `pigsty.yml` and preserve the other settings.

**The restart interrupts service on this single node.** Use `-d meta` for Percona.

```bash
bin/validate pigsty.yml
./pgsql.yml -i pigsty.yml -l pg-meta -t pg_param
sudo -u postgres patronictl -c /etc/patroni/patroni.yml restart pg-meta --force
sudo -u postgres /usr/pgsql/bin/psql -X -d mimus -v ON_ERROR_STOP=1 \
  -c 'SELECT pg_is_in_recovery()' \
  -c 'SHOW pg_tde.wal_encrypt' -c 'SHOW archive_command' \
  -c 'SELECT public.pg_tde_verify_key(), public.pg_tde_verify_server_key()'
```

PostgreSQL can accept connections during recovery. Wait for Patroni to report a primary and
for `pg_is_in_recovery()` to return `false`. Check that WAL encryption is `on`, the archive
command uses `pg_tde_archive_decrypt` and both key checks succeed.

Take a new full backup. Earlier WAL segments and backups keep their original encryption state.

```bash
sudo -u postgres pgbackrest --stanza=pg-meta check
sudo -u postgres pgbackrest --stanza=pg-meta --type=full --no-expire-auto backup
sudo -u postgres pgbackrest --stanza=pg-meta verify
```


## Key custody

### pgBackRest passphrase

The first configuration generates `files/pki/pgbackrest/<pg_cluster>/cipher`. Once the cluster
directory exists, the template requires that file. Restore it before switching admin nodes
or reconfiguring the repository. If an older template used `files/pki/vault/<pg_cluster>.pgbackrest`,
copy the original passphrase to the new path with mode `0600` before rendering the template.
Keep the inventory, PKI and rendered configuration private. Avoid `--diff` on templates with secrets.

### OpenBao snapshots

The initial VAULT snapshot predates the TDE keys. Step 3 saves a new Raft snapshot in
`/data/vault/backup` and a copy on the admin node at `files/pki/vault/backup/vault-tde-<pg_cluster>.snap`.
Keep a copy off the database host. Take a fresh snapshot after every key change.

Store the matching `files/pki/vault/unseal.key` separately from the snapshot. Keep the CA and
TLS configuration for recovery. Store `init.json` offline after provisioning. It contains the
initial root token and recovery shares. Rerunning `pgsql-tde.yml` requires this file.
See the [VAULT recovery notes](../../roles/vault/README.md).

### Database token

The database uses `/etc/pg-tde/openbao.token`. The admin node keeps a protected copy at
`files/pki/vault/<pg_cluster>.token`. The role requests a [one-year lifetime](https://openbao.org/docs/concepts/tokens/)
and requires at least 30 days of remaining validity. Monitor expiry and replace the token in advance.

Issue a new reader token under the same policy, replace both files atomically, verify both keys
and test a fresh restore before revoking the old token. Use new names when rotating keys.
Retain every version needed by the oldest usable backup and WAL.


## Recovery

1. Restore OpenBao. Check TLS, key access, provider paths and the repository passphrase before
   starting PostgreSQL.
2. Test a cold recovery. WAL replay can restore encrypted tables from a backup taken before
   activation while `pg_tde.wal_encrypt` remains `off`. PostgreSQL reads its configuration from
   the restored backup and the current deployment settings. Check the WAL setting and repeat
   step 4 if needed.
3. Verify both keys and read a small, nonempty encrypted table with the
   [read-only administrator probe](../../roles/pgsql/test/tde-readiness.sql). A successful
   `SELECT 1` alone cannot confirm key access. Test application writes before reopening traffic.


## Scope

The role installs a Patroni systemd drop-in to keep OpenBao running through final WAL archiving.
PostgreSQL, OpenBao and the local repository share one failure domain. The role rejects
multi-member deployments. Do not apply it to an existing file-key provider or an unencrypted repository.

For HA, use a separate [three-member OpenBao deployment](../demo/vault.yml) and a shared
encrypted backup repository. Replace the local-only repository mapping with a complete shared
entry. Provision key access on every member before cloning, including the WAL restore process.
Use the same absolute paths. Verify archive replay without streaming and test PITR across a promotion.
