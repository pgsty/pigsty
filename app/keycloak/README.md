# Keycloak

[Keycloak 26.8.4](https://github.com/keycloak/keycloak/releases/tag/26.8.4) runs in production mode
(`start`) behind Pigsty Nginx. The [inventory](../../conf/app/keycloak.yml)
puts Nginx, one Keycloak process and PostgreSQL 18 on one host. This suits a
private deployment that can tolerate downtime during host failure and upgrades.
An HA database alone cannot keep the identity provider online.

## New installation

Run these commands only on a fresh Pigsty installation.

```bash
./configure -c app/keycloak -g
vi pigsty.yml
./deploy.yml
./docker.yml -l keycloak
./app.yml -l keycloak
```

Before deploying, replace `sso.pigsty` in `KC_HOSTNAME`, `infra_portal` and
`node_etc_hosts`. Arrange DNS and a trusted certificate for the public HTTPS
URL. Clients must trust the issuer at that exact URL. Keep the inventory
private and backed up. `-g` sets a database owner password and a separate
temporary administrator password. Both Keycloak passwords are blank in the
unconfigured template.

1. Keep the site private during setup. Log in at `https://sso.pigsty/admin/`
   as `temp-admin` using `KC_BOOTSTRAP_ADMIN_PASSWORD` from the inventory.
2. Create a named, permanent administrator in the master realm, require MFA,
   and verify that account in a separate session. Delete the temporary user.
3. Set `apps.keycloak.conf.KC_BOOTSTRAP_ADMIN_PASSWORD: ""` and run
   `./app.yml -l keycloak` to recreate the container. Clearing the setting
   does **not** remove the account. Bootstrap runs when the master realm is
   created. Follow the [recovery procedure](https://www.keycloak.org/server/bootstrap-admin-recovery)
   for an existing installation.
4. Check `make info` in `/opt/keycloak`. Check the issuer in
   `/realms/master/.well-known/openid-configuration` through public HTTPS.
   Test login, refresh and logout with a client in a dedicated realm before
   admitting users.

## Production checklist

- The [reverse proxy](https://www.keycloak.org/server/reverseproxy) is the
  only public entry point. Nginx terminates TLS and replaces forwarded headers.
  HTTP listens on host loopback port 8891. Readiness and metrics use container
  loopback port 9000. The default portal also serves the admin console and
  REST API. Restrict `/admin/` to your management network before opening the
  site. If another proxy terminates TLS, review trusted hops and headers first.
- Use the Pigsty primary service on 5436, with a direct session to the writer.
  `KC_DB_TLS_MODE=verify-server` checks both the CA and server identity.
  `KC_DB_URL_HOST` must appear in the PostgreSQL certificate on **each**
  possible primary. Set `KEYCLOAK_CA_FILE` to a readable PEM file. Adjust HBA
  for the HAProxy source addresses when moving the database.
- Use a dedicated UTF-8 database and owner without superuser rights. The
  [baseline](../../files/keycloak.sql) removes Pigsty's shared application
  grants before migration. Its role and database names match the inventory.
  Adapt both if renaming them. Review existing grants separately on an
  imported database. See [database configuration](https://www.keycloak.org/server/db).
- Budget for the 2 GiB container limit and a pool of up to 20 connections per
  instance. Measure login latency, connection usage and readiness under load.
  For HA plan multiple hosts, load balancing, cache discovery and failover
  tests. The fixed host port and local proxy assume a single instance.
- Back up PostgreSQL, the inventory, certificates and any custom providers or
  themes. Rehearse the upgrade on a restored copy. Stop the old version before
  first startup against the production database. Keycloak applies migrations at
  startup. Restore the matching database and configuration for rollback.
  A container restart alone does not apply changed environment variables.

## Single-host validation

On 2026-12-25 an isolated arm64 test of 26.8.4 applied 238 Liquibase
changesets to a fresh PostgreSQL 18 database. Database sessions used TLS.
Readiness and OIDC discovery passed with the expected HTTPS issuer.

On 2026-12-12, Keycloak 26.8.2 on a fresh Debian 13 arm64 VM with PostgreSQL 18.7 passed initial
migration, repeat deployment and two VM restarts. Tests checked database TLS,
HTTPS discovery through Nginx and administrator login. A client in a temporary
realm completed the authorization code flow with S256 PKCE, ID token signature
verification, UserInfo, refresh and logout. A separate restart test confirmed
that clearing the bootstrap password leaves the temporary account in place.
Test MFA, external identity providers and failover in your own deployment.
