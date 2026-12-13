# OpenBao and pg_tde on a single node

[fork/mimus](mimus.yml) and [fork/pgtde](pgtde.yml) start PostgreSQL with `pg_tde` preloaded. The `vault` group reserves a host for later use. The initial deployment leaves OpenBao, table encryption and WAL encryption off. It encrypts the local pgBackRest repository with an independent passphrase.

| Template | Physical database | DDL login | Key provider |
|---|---|---|---|
| `fork/mimus` | `mimus` | `dbuser_mimus` | OpenBao KV v2 over HTTPS |
| `fork/pgtde` | `meta` | `dbuser_meta` | OpenBao KV v2 over HTTPS |

Mimus still selects `tde,mysql` and listens on loopback for MySQL. For a Babelfish deployment keep `pg_tde`, select only the Babelfish protocol, and apply the encrypted DDL defaults to the actual TDS login in its physical database. Validate encryption through TDS after reconnecting. This recipe does not add encrypted temporary objects.

## 1. Deploy PostgreSQL

Choose one template for a new single-node installation. Include `localhost` for the CA play. If your data needs encryption from the first write, keep application traffic off until you finish all four steps.

```bash
./bootstrap
./configure -c fork/mimus -g     # or ./configure -c fork/pgtde -g
bin/validate pigsty.yml
./deploy.yml -i pigsty.yml -l 'localhost,pg-meta'
```

You can stop here. The application login creates ordinary heap tables. Back up `files/pki/pgbackrest/<pg_cluster>/cipher` separately and check the initial backup.

## 2. Optionally deploy OpenBao

Run this after PostgreSQL is up. Both templates already define the group and the TLS hostname. This step leaves database settings and application logins unchanged.

```bash
./vault.yml -i pigsty.yml -l vault
```

## 3. Optionally enable table encryption

Run the [TDE playbook](../../pgsql-tde.yml) against the running primary. Only this playbook invokes the [pg_tde role](../../roles/pg_tde/tasks/main.yml). It targets the `tde_database` and `tde_user` named in the template.

```bash
./pgsql-tde.yml -i pigsty.yml -l pg-meta --check
./pgsql-tde.yml -i pigsty.yml -l pg-meta
```

The [KV v2 engine](https://openbao.org/docs/secrets/kv/kv-v2/) keeps version history. The vault service uses `vault.pigsty` and the Pigsty CA. The controller must resolve this name and have the initial `files/pki/vault/init.json`. The play checks the current database and providers, seeds separate 32-byte database and WAL keys in `tde/<pg_cluster>` using create-only writes, installs a narrowly scoped reader outside PGDATA and verifies both keys. OpenBao admin credentials stay on the controller. The registered provider stores a token file path and CA path. See [Percona's provider interface](https://docs.percona.com/pg-tde/global-key-provider-configuration/vault.html) and [OpenBao token lifetimes](https://openbao.org/docs/concepts/tokens/).

`--check` performs preflight only on an already deployed host. A repeat run checks the identity of existing keys. Investigate a missing key, an unexpected provider or a policy conflict before continuing. Never recreate a missing encryption key under its old name.

After both keys, the post-key snapshot and archiving have been checked, the role sets encrypted DDL defaults for this login in this database. Reconnect application sessions and recycle pooled connections. Check `SHOW default_table_access_method` and `SHOW pg_tde.enforce_encryption` for `tde_heap` and `on`. Other logins and databases keep their settings. Check persistent tables and indexes with `public.pg_tde_is_encrypted`.

Existing heap tables stay unencrypted. Plan [table rewrites](https://docs.percona.com/pg-tde/test.html) separately, allowing for locks, extra disk space and WAL. WAL can contain plaintext until the next step. Earlier WAL and backups keep their original encryption state.

## 4. Optionally enable WAL encryption

Register the [server key before enabling WAL encryption](https://docs.percona.com/pg-tde/wal-encryption.html). After the key play succeeds, uncomment `pg_tde.wal_encrypt: 'on'` under `pg_parameters` in the generated `pigsty.yml`. Preserve the other settings. The archive helpers alone do not switch on WAL encryption. The following restart interrupts a single-node database. Use `-d meta` for Percona.

```bash
bin/validate pigsty.yml
./pgsql.yml -i pigsty.yml -l pg-meta -t pg_param
sudo -u postgres patronictl -c /etc/patroni/patroni.yml restart pg-meta --force
sudo -u postgres /usr/pgsql/bin/psql -X -d mimus -v ON_ERROR_STOP=1 \
  -c 'SELECT pg_is_in_recovery()' \
  -c 'SHOW pg_tde.wal_encrypt' -c 'SHOW archive_command' \
  -c 'SELECT public.pg_tde_verify_key(), public.pg_tde_verify_server_key()'
```

After a restart, PostgreSQL can accept connections during recovery. Wait for Patroni to report a primary and for `pg_is_in_recovery()` to return `false`. Require WAL encryption to be `on`, the archive command to use `pg_tde_archive_decrypt`, and both key checks to succeed. Take a new full backup. Initial backups and WAL segments precede this transition.

```bash
sudo -u postgres pgbackrest --stanza=pg-meta check
sudo -u postgres pgbackrest --stanza=pg-meta --type=full --no-expire-auto backup
sudo -u postgres pgbackrest --stanza=pg-meta verify
```

## Key custody and restoration

- A restore can replay WAL across the point where you enabled TDE. PostgreSQL configuration still comes from the restored backup and the current deployment settings. In particular, a backup taken before activation can recover encrypted tables while `pg_tde.wal_encrypt` remains `off`. Check both keys, the table probe and the WAL setting before reopening traffic. If necessary, reapply step 4 first.
- The first configuration generates `files/pki/pgbackrest/<pg_cluster>/cipher`. If the cluster directory exists, the template must find the saved file. Restore the original before switching controllers or reconfiguring an existing repository. For an older template using `files/pki/vault/<pg_cluster>.pgbackrest`, preserve the original passphrase at the new location with mode `0600` before rendering the new template. Keep the inventory, PKI and rendered configuration private. Avoid `--diff` on secret-bearing templates.
- The post-key Raft snapshot is saved in `/data/vault/backup` with a controller copy under `files/pki/vault/backup/vault-tde-<pg_cluster>.snap`. Copy it off the database host. Securely escrow the matching `files/pki/vault/unseal.key` separately from the snapshot. The initial snapshot taken during VAULT deployment predates the TDE keys. Take another snapshot after every key change. Keep the CA and TLS configuration for recovery. Store `init.json` offline after provisioning. This file contains the initial root token and recovery shares. A rerun of the provisioning play requires it. See the [VAULT recovery notes](../../roles/vault/README.md).
- The database token in `/etc/pg-tde/openbao.token` has a matching protected controller copy in `files/pki/vault/<pg_cluster>.token`. Monitor expiry and replace it before the one-year lifetime elapses. Issue a new reader under the same policy, replace the files atomically, verify both keys and a fresh restore, then revoke the old token. Retain all key versions needed by the oldest usable backup and WAL. Rotate to fresh key names.
- Restore OpenBao and check TLS, key access, provider paths and the repository passphrase before starting PostgreSQL. Validate a cold recovery, encrypted table reads and application writes. A successful `SELECT 1` can coexist with an unreadable encrypted table. Use the [read-only administrator probe](../../roles/pgsql/test/tde-readiness.sql) with a small, nonempty encrypted table.
- The single-node role installs a Patroni systemd drop-in to keep local OpenBao up through final WAL archiving. PostgreSQL, OpenBao and the local repository share one failure domain. The role rejects multi-member use. Do not apply it to an existing file-key provider or an existing unencrypted repository.
- For HA, move OpenBao to a separate [three-member deployment](../demo/vault.yml) and use a shared encrypted backup repository. Provision key access on every database member before cloning, including the WAL restore process. Define the full shared-repository entry when changing the default local-only repository mapping. Use the same absolute paths. Confirm archive replay with streaming unavailable and test PITR across a promotion.
