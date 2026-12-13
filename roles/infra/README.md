# Role: infra

> Deploy Pigsty Infrastructure Components on Admin Nodes

| **Module**        | [INFRA](https://pigsty.io/docs/infra) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/infra/         |
| **Related Roles** | `repo`, `ca`, `node`, `haproxy`       |


## Overview

The `infra` role deploys the Pigsty infrastructure stack on admin nodes:

- **DNS**: Dnsmasq for local DNS resolution
- **Nginx**: Web server and reverse proxy
- **Victoria Metrics**: Time-series database for metrics
- **Victoria Logs**: Log aggregation and storage
- **Victoria Traces**: Distributed tracing backend
- **VMAlert**: Alert rule evaluation engine
- **Alertmanager**: Alert management and routing
- **Blackbox Exporter**: Probe-based monitoring
- **Grafana**: Visualization and dashboards


## Playbooks

| Playbook       | Description                        |
|----------------|------------------------------------|
| `deploy.yml`   | Full deployment (includes `infra`) |
| `infra.yml`    | Full infrastructure deployment     |
| `infra-rm.yml` | Remove infrastructure              |


## File Structure

```text
roles/infra/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role dependencies
├── tasks/
│   ├── main.yml              # Entry point
│   ├── user.yml              # [infra_user] Create infra users
│   ├── dir.yml               # [infra_dir] Create directories
│   ├── env.yml               # [infra_env] Environment setup
│   ├── pkg.yml               # [infra_pkg] Install packages
│   ├── cert.yml              # [infra_cert] Issue certificates
│   ├── dns.yml               # [dns] Dnsmasq setup
│   ├── nginx.yml             # [nginx] Nginx setup
│   ├── victoria.yml          # [victoria] Victoria Metrics/Logs
│   ├── alertmanager.yml      # [alertmanager] Alert management
│   ├── blackbox.yml          # [blackbox] Blackbox exporter
│   ├── grafana.yml           # [grafana] Grafana setup
│   └── register.yml          # [infra_register] Self-registration
└── templates/
    ├── dns/
    │   └── dnsmasq.conf      # Dnsmasq config
    ├── nginx/
    │   └── nginx.conf.j2     # Nginx main config
    ├── victoria/
    │   ├── vmalert.env       # VMAlert environment
    │   └── vmalert.svc       # VMAlert systemd service
    ├── prometheus/
    │   └── alertmanager.yml  # Alertmanager config
    └── ...
```


## Tags

### Tag Hierarchy

```text
infra (full role)
│
├── infra_user                 # Create infra group/users
│
├── infra_dir                  # Create directories
│   ├── infra_dir_data         # Create infra data dir (/data/infra)
│   ├── infra_dir_link         # Create /infra -> /data/infra symlink
│   └── infra_dir_create       # Create service data/conf directories
│
├── infra_env                  # Environment setup
│   ├── env_patroni            # Patroni CLI config
│   ├── env_pg                 # PostgreSQL client environment
│   │   ├── env_pgpass         # ~/.pgpass credentials
│   │   └── env_pgscv          # ~/.pg_service.conf definitions
│   ├── env_pgadmin            # pgAdmin server definitions
│   ├── env_etcd               # etcdctl environment & certs
│   ├── env_pglog              # pglog helper scripts
│   └── env_var                # Profile environment variables
│
├── infra_pkg                  # Install packages
│
├── infra_cert                 # Issue certificates
│   ├── infra_cert_issue       # Sign certificates
│   └── infra_cert_copy        # Copy certificates
│
├── dns                        # Dnsmasq DNS server
│   ├── dns_dir                # Create /etc/dnsmasq.d/pigsty
│   ├── dns_config             # Generate config
│   ├── dns_record             # DNS records
│   ├── dns_selinux            # Restore SELinux context
│   └── dns_launch             # Start service
│
├── nginx                      # Nginx web server
│   ├── nginx_dir              # Create Nginx & Lego directories
│   ├── nginx_clean            # Wipe /etc/nginx/conf.d when requested
│   ├── nginx_config           # Generate main & portal configs
│   ├── nginx_firewall         # SELinux boolean for reverse proxy
│   ├── nginx_cert             # SSL certificates signed by local CA
│   │   ├── nginx_cert_check   # Check existing certificates
│   │   ├── nginx_cert_issue   # Issue missing certificates
│   │   └── nginx_cert_copy    # Copy certificates to /etc/nginx/conf.d/cert
│   ├── nginx_static           # Static files & assets
│   │   ├── nginx_ca           # Publish CA certificate (/ca.crt)
│   │   ├── nginx_index        # Home portal page & assets
│   │   └── nginx_pev          # PostgreSQL Explain Visualizer (PEV2)
│   ├── nginx_launch           # Start service
│   ├── nginx_reload           # Reload Nginx configuration
│   ├── nginx_acme             # ACME / Lego certs [nginx_certbot]
│   └── nginx_exporter         # Metrics exporter
│
├── victoria                   # Victoria Metrics stack
│   ├── vmetrics               # VictoriaMetrics
│   │   ├── vmetrics_clean     # Clean old data
│   │   ├── vmetrics_config    # Generate config
│   │   └── vmetrics_launch    # Start service
│   ├── vlogs                  # VictoriaLogs
│   │   ├── vlogs_clean        # Clean old data
│   │   ├── vlogs_config       # Generate config
│   │   └── vlogs_launch       # Start service
│   ├── vtraces                # VictoriaTraces
│   │   ├── vtraces_clean      # Clean old data
│   │   ├── vtraces_config     # Generate config
│   │   └── vtraces_launch     # Start service
│   └── vmalert                # VMAlert
│       ├── vmalert_config     # Generate config
│       └── vmalert_launch     # Start service
│
├── alertmanager               # Alertmanager
│   ├── alertmanager_config    # Generate config
│   └── alertmanager_launch    # Start service
│
├── blackbox                   # Blackbox exporter
│   ├── blackbox_config        # Generate config
│   └── blackbox_launch        # Start service
│
├── grafana                    # Grafana
│   ├── grafana_clean          # Clean old data
│   ├── grafana_dir            # Ensure provisioning & dashboard dirs
│   ├── grafana_config         # Generate config
│   ├── grafana_launch         # Start service
│   └── grafana_provision      # Provision dashboards
│       ├── dashboard_sync     # Copy dashboard JSONs
│       └── dashboard_init     # Import dashboards & set home via grafana.py
│
└── infra_register             # Self-registration [register]
    ├── add_metrics            # Register infra scrape targets
    ├── add_logs               # Register Nginx Vector log source
    └── add_ds                 # Register Grafana datasources
```


## Key Variables

### DNS

| Variable               | Default | Description                |
|------------------------|---------|----------------------------|
| `dns_enabled`          | `true`  | Enable Dnsmasq             |
| `dns_port`             | `53`    | DNS listen port            |
| `dns_upstreams`        | `[]`    | Upstream DNS servers       |

With an empty `dns_upstreams`, dnsmasq forwards to the nameservers in `/etc/resolv.conf`.
With a non-empty list, Pigsty adds `no-resolv` to skip `/etc/resolv.conf` and writes one `server=` line per entry.

```yaml
dns_upstreams:
  - 10.0.0.53                     # forward everything else to this server
  - /corp.internal/10.1.1.53      # forward one domain to another server
```

Set it when dnsmasq may forward queries back to itself: the node address is on an interface
that comes up after dnsmasq (overlay network, VIP), or several infra nodes list each other in `node_dns_servers`.

- Use IP addresses rather than hostnames, a hostname is resolved through this node's own resolver.
- Keep one server without a domain, queries for other domains are refused without it.
- `server=` lines in `/etc/dnsmasq.d/` are added to this list, keep upstream servers in one place.
- Apply changes with `./infra.yml -t dns_config,dns_launch` to regenerate the configuration and restart dnsmasq.

### Nginx

| Variable                 | Default  | Description                                  |
|--------------------------|----------|----------------------------------------------|
| `nginx_enabled`          | `true`   | Enable Nginx                                 |
| `nginx_sslmode`          | `enable` | SSL mode (`disable`/`enable`/`enforce`)      |
| `nginx_port`             | `80`     | HTTP port                                    |
| `nginx_ssl_port`         | `443`    | HTTPS port                                   |
| `nginx_exporter_enabled` | `true`   | Enable `nginx_exporter`                      |
| `nginx_exporter_port`    | `9113`   | Nginx exporter listen port                   |
| `acme_sign`              | `false`  | Issue ACME certs via Lego during deployment  |
| `acme_curve`             | `ec384`  | Lego private key type (e.g. `ec384`/`rsa2048`) |
| `acme_options`           | `''`     | Extra CLI arguments passed to `lego`         |

TLS listeners allow TLS 1.2 and 1.3. TLS 1.2 uses ECDHE with AES-GCM or
ChaCha20. Nginx uses the OpenSSL default key exchange groups.

For each `infra_portal` entry using `endpoint.conf`, `proxy_read_timeout`
sets the idle interval between upstream reads in seconds (default `120`).
The Supabase portal uses `300`. With `overwrite_forwarded_headers: true`,
Nginx sets `X-Forwarded-Host/Proto/Port/For` from the local request and
clears `X-Forwarded-Prefix`. Use this when Nginx terminates client TLS, as
in the Keycloak and Supabase templates. The default (`false`) passes
`$http_host` as `X-Forwarded-Host` and appends the client address to
`X-Forwarded-For`. The `Host` header uses `$host` in both cases.

Portals with a public `domain` are enrolled in ACME by default (using the
lowercased `domain` as the certificate group name, plus any public `domains`
aliases). Pigsty's internal `*.pigsty` domains are always skipped and keep the
self-signed Pigsty CA certificate; other non-public names (such as `.local`,
`.internal`, `.localhost`, `.test`, single-label hostnames, and IP literals)
are skipped by default unless `acme` is explicitly set (for example, against a
private ACME CA via `acme_options`). Set `acme: false` (or `''`) on a portal to
exclude a public-looking domain from ACME, or give several portals the same
`acme` group name to share a SAN certificate (`acme: true` remains accepted).
Certificates are issued via local HTTP-01 challenges and stored per host in
`/var/lib/lego`. Run `make cert` on a single-node deployment; when `infra` has
multiple nodes, target the node reachable at the portal's DNS address (if
several nodes serve the same domain behind a VIP or load balancer, distribute
the issued certificate via `cert` and `key` or sync `/var/lib/lego`):

```bash
./infra.yml -i pigsty.yml -l 10.10.10.10 --list-hosts
./infra.yml -i pigsty.yml -l 10.10.10.10 -t nginx_config,nginx_reload,nginx_acme -e acme_sign=true
```

Set `acme_sign: true` to request certificates during deployment. Its default
is false. `lego.timer` runs `lego.service` twice daily to check groups already
issued on that host.
`acme_curve` defaults to `ec384`. A curve change takes effect on the next
request. `acme_options` passes additional CLI arguments to the current ACME
client (lego). Quote values containing spaces as on a shell command line.
Use `acme_curve` for the key type. The signing script is readable only by root.

Existing inventories can keep the portal field `certbot` and the `certbot_sign`
switch. The new fields take precedence when set, including `acme: false` and
`acme_options: ''`. A site with its own `cert` or `key` is skipped. Use the
`nginx_acme` tag for ACME tasks (`nginx_certbot` remains available). Ensure
`lego` v5+ is installed, translate any legacy `certbot_options` to
`acme_options`, and run `make cert` (or the `-l` playbook command above on
multi-node deployments) once on the issuing node to switch existing Certbot
portals to `lego.timer` renewal.


### Victoria Metrics

| Variable               | Default | Description                |
|------------------------|---------|----------------------------|
| `vmetrics_enabled`     | `true`  | Enable VictoriaMetrics     |
| `vmetrics_clean`       | `false` | Clean data during init     |
| `vmetrics_port`        | `8428`  | Listen port                |

### Victoria Logs

| Variable               | Default | Description                |
|------------------------|---------|----------------------------|
| `vlogs_enabled`        | `true`  | Enable VictoriaLogs        |
| `vlogs_clean`          | `false` | Clean data during init     |
| `vlogs_port`           | `9428`  | Listen port                |

### Victoria Traces

| Variable               | Default | Description                |
|------------------------|---------|----------------------------|
| `vtraces_enabled`      | `true`  | Enable VictoriaTraces      |
| `vtraces_clean`        | `false` | Clean data during init     |
| `vtraces_port`         | `10428` | Listen port                |

### VMAlert

| Variable               | Default | Description                |
|------------------------|---------|----------------------------|
| `vmalert_enabled`      | `true`  | Enable VMAlert             |
| `vmalert_port`         | `8880`  | Listen port                |

### Grafana

| Variable                 | Default         | Description                                  |
|--------------------------|-----------------|----------------------------------------------|
| `grafana_enabled`        | `true`          | Enable Grafana                               |
| `grafana_port`           | `3000`          | Listen port                                  |
| `grafana_clean`          | `false`         | Clean Grafana data and configuration on init  |
| `grafana_admin_username` | `admin`         | Admin username                               |
| `grafana_admin_password` | `pigsty`        | Initial admin password                       |
| `grafana_anon_enabled`   | `true`          | Allow anonymous access with the Viewer role   |
| `grafana_auth_proxy`     | `false`         | Enable authentication through a trusted proxy |
| `grafana_pgurl`          | `''`            | External PostgreSQL URL for Grafana's own data |
| `grafana_view_password`  | `DBUser.Viewer`  | Password for the `meta` PostgreSQL datasource |

Anonymous access is enabled by default. Set `grafana_anon_enabled: false` in
`all.vars` or the `infra` group's variables to require authentication:

```yaml
grafana_anon_enabled: false
```

Render the configuration and restart Grafana for the change to take effect:

```bash
./infra.yml -l infra -t grafana_config,grafana_launch
```

Use `-l <infra-node>` to apply the change to a single node. The `grafana_config`
tag alone only writes the configuration. `grafana_auth_proxy` remains independent:
enable it as needed when authentication is provided by a trusted reverse proxy.

`grafana_view_password` authenticates the PostgreSQL datasource, not visitors to
Grafana. Disabling anonymous access protects Grafana; other infrastructure
endpoints still need their own network or portal access controls.

### Blackbox Exporter

| Variable               | Default | Description                |
|------------------------|---------|----------------------------|
| `blackbox_enabled`     | `true`  | Enable Blackbox Exporter   |
| `blackbox_port`        | `9115`  | Listen port                |

### Alertmanager

| Variable               | Default | Description                |
|------------------------|---------|----------------------------|
| `alertmanager_enabled` | `true`  | Enable Alertmanager        |
| `alertmanager_port`    | `9059`  | Listen port                |

### Monitoring Discovery

INFRA prepares file-based discovery directories for the active `minio`,
`mysql`, and `kafka` modules; there is no standalone MongoDB target directory.
The MINIO module registers Silo through `/minio/metrics/v3`, with samples that
carry a non-empty `bucket` label dropped to keep cardinality bounded.

Full parameter list: [INFRA Configuration](https://pigsty.io/docs/infra/param)


## Service Ports

| Service          | Default Port | Description           |
|------------------|--------------|-----------------------|
| Dnsmasq          | 53           | DNS service           |
| Nginx            | 80/443       | HTTP/HTTPS            |
| Nginx Exporter   | 9113         | Nginx metrics         |
| VictoriaMetrics  | 8428         | Metrics database      |
| VictoriaLogs     | 9428         | Log aggregation       |
| VictoriaTraces   | 10428        | Distributed tracing   |
| VMAlert          | 8880         | Alert evaluation      |
| Alertmanager     | 9059         | Alert management      |
| Blackbox         | 9115         | Probe exporter        |
| Grafana          | 3000         | Visualization         |


## See Also

- `repo`: Software repository
- `ca`: Certificate authority
- `node`: Node provisioning
- [INFRA Architecture](https://pigsty.io/docs/concept/arch/infra): Architecture documentation
- [INFRA Configuration](https://pigsty.io/docs/infra/config): Configuration documentation
