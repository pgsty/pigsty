# Configuration Template

This directory (`conf`) contains pigsty config templates, Which will be used during [`configure`](https://pigsty.io/docs/concept/iac/configure) procedure.

Config templates can be designated using `./configure -c <conf>`, where the conf is a relative path to the `conf` directory. Bare names are searched in the root directory, then `ha/`, `fork/`, `app/`, `demo/`, and `build/`; explicit paths such as `fork/pgsql` are also accepted, with or without the `.yml` suffix. The OpenHalo kernel template is named `halo` so that `mysql` remains available for the standalone MySQL demo.

```bash
./configure                     # use the meta.yml config template by default
./configure -c meta             # use the meta.yml 1-node template explicitly
./configure -c rich             # use the 1-node template with a local extension cache and MinIO
./configure -c rich -v 19       # select PostgreSQL 19 with TimescaleDB
./configure -c slim             # use the minimal 1-node template

# use different kernels
./configure -c fork/pgsql       # PostgreSQL with TimescaleDB and PostGIS (15–19, up to 18 on EL8)
./configure -c fork/mssql       # Babelfish with SQL Server wire compatibility (PG 18 by default)
./configure -c fork/polar       # PolarDB PG kernel for Aurora / RAC flavor postgres (17)
./configure -c fork/ivory       # IvorySQL 6.0 with Oracle SQL and PL/SQL compatibility (PG 19)
./configure -c fork/halo        # OpenHalo Kernel for MySQL Compatibility (19)
./configure -c fork/pgtde       # Percona PostgreSQL Server with TDE (PG 19 by default)
./configure -c fork/oriole      # OrioleDB Kernel for OLTP Enhancement (16/17/18)
./configure -c fork/agens       # AgensGraph kernel for Graph DB workloads (18)
./configure -c fork/mongo       # 1-node PostgreSQL Mongo mode (DocumentDB + FerretDB APP, 16~19)
./configure -c fork/pgedge      # pgEdge for distributed PostgreSQL (15–19, up to 18 on EL8)
./configure -c fork/mimus       # Mimus kernel with TDE, MySQL, Babelfish, and Spock (19)
./configure -c supabase -g      # fresh Supabase installation (PostgreSQL 15–19, up to 18 on EL8)
./configure -c app/keycloak -g  # fresh Keycloak installation (PG 15–18 on supported Linux hosts)

# use multi-node HA templates
./configure -c ha/dual          # use the 2-node HA template
./configure -c ha/trio          # use the 3-node HA template
./configure -c ha/full          # use the 4-node HA template
./configure -c ha/safe          # use the 3-node security enhanced template
./configure -c ha/octo          # use the 8-node HA template
./configure -c ha/citus         # use the 13-node HA citus template (15~19)
./configure -c ha/simu          # use the 20-node HA prod template

# special configuration
./configure -c vibe             # 1-node vibe coding devbox
./configure -c infra            # 1-node Infra only config template
./configure -c docker           # 1-node docker coding environment
./configure -c demo/mysql       # Experimental MySQL 8.4 standalone + 3-node InnoDB Cluster
```

Pigsty will use the `meta.yml` single node config template if you do not specify a conf.

Omit `-v` to use the template's default. The `meta`, `rich`, `fat`, `docker`, `supabase` (`app/supa`),
`fork/pgsql`, `ha/citus`, `demo/demo` and `demo/saas` templates default to PostgreSQL 18.
Use `-v 19` on EL9/10, Debian 12/13 or Ubuntu 22/24/26. Native PostgreSQL on EL8 stops at 18.


----------

## Main Templates

These are 1-node config template, which can be used to install pigsty on a single node:

* [meta.yml](meta.yml) : **DEFAULT**,  1-node PostgreSQL online installation
* [pg19.yml](pg19.yml) : PostgreSQL 19 with PostGIS, pgvector and pg_repack (EL9/10 & Debian/Ubuntu; not available on EL8)
* [rich.yml](rich.yml) : feature-rich config with local repo, MinIO, and more examples (15–19)
* [slim.yml](slim.yml) : install postgres directly without monitoring and infra
* [fat.yml](fat.yml) : caches PG 15–18 packages and adds PG 19 packages when selected
* [infra.yml](infra.yml) : only install the infra components without postgres
* [vibe.yml](vibe.yml) : 1-node coding devbox with Apache AGE (15–18)
* [fork/mongo.yml](fork/mongo.yml) : 1-node PostgreSQL Mongo mode with DocumentDB + FerretDB APP (16~19, up to 18 on EL8)
* [docker.yml](docker.yml) : 1-node docker coding environment (15–19)

**Templates for exotic DBMS and kernels:**

* [fork/pgsql.yml](fork/pgsql.yml) : PostgreSQL with TimescaleDB and PostGIS (15–19, up to 18 on EL8)
* [fork/mssql.yml](fork/mssql.yml) : Babelfish with SQL Server wire compatibility (PG 18 by default, also supports PG 17)
* [fork/polar.yml](fork/polar.yml) : PolarDB PG kernel for Aurora / RAC flavor postgres (17)
* [fork/ivory.yml](fork/ivory.yml) : IvorySQL 6.0 (PG 19) with Oracle SQL and PL/SQL compatibility. Use `-v 18` for IvorySQL 5.6.
* [fork/halo.yml](fork/halo.yml) : OpenHalo Kernel for MySQL Compatibility (`pg_mode: mysql`, PG 19; not available on EL8)
* [fork/pgtde.yml](fork/pgtde.yml) : Percona PostgreSQL Server with [optional OpenBao and TDE](fork/tde.md) (PG 19 by default, use `-v 18` on EL8)
* [fork/oriole.yml](fork/oriole.yml) : OrioleDB Kernel for OLTP Enhancement (16/17/18)
* [fork/agens.yml](fork/agens.yml) : AgensGraph kernel for Graph DB workloads (18)
* [fork/pgedge.yml](fork/pgedge.yml) : pgEdge for distributed PostgreSQL (15–19, up to 18 on EL8)
* [fork/mimus.yml](fork/mimus.yml) : Mimus kernel with [optional OpenBao and TDE](fork/tde.md), MySQL enabled by default, Babelfish and Spock available (PG 19, EL9+ on Enterprise Linux)
* [supabase.yml](supabase.yml) : PostgreSQL configured for Supabase self-hosting (15–19)

You can add more nodes later, or use [HA config templates](#ha-templates) to plan it at the beginning.


--------

## HA Templates

You can configure pigsty to run on multiple nodes to form a high availability (HA) cluster.

* [ha/dual.yml](ha/dual.yml) : 2-node semi-ha deployment
* [ha/trio.yml](ha/trio.yml) : 3-node standard ha deployment
* [ha/full.yml](ha/full.yml) : 4-node standard deployment
* [ha/safe.yml](ha/safe.yml) : 3-node security enhanced setup
* [ha/octo.yml](ha/octo.yml) : 8-node HA deployment with shared Silo VIP
* [ha/citus.yml](ha/citus.yml) : 13-node distributive citus cluster (15~19, up to 18 on EL8)
* [ha/simu.yml](ha/simu.yml) : 20-node Production simulation


----------

## App Templates

You can run docker software/app with the following templates:

* [app/supa.yml](app/supa.yml) : launch single-node Supabase with Silo and PostgreSQL
* [app/keycloak.yml](app/keycloak.yml) : launch [Keycloak](../app/keycloak/) behind Nginx with PostgreSQL
* [app/odoo.yml](app/odoo.yml) : launch the odoo ERP system
* [app/dify.yml](app/dify.yml) : launch the dify AI workflow system
* [app/electric.yml](app/electric.yml) : launch the electric sync engine app
* [app/hindsight.yml](app/hindsight.yml) : launch the Hindsight agent memory app
* [app/immich.yml](app/immich.yml) : launch the Immich photo management app
* [app/insforge.yml](app/insforge.yml) : launch the InsForge backend platform
* [app/mattermost.yml](app/mattermost.yml) : launch the mattermost team messaging app
* [app/discourse.yml](app/discourse.yml) : launch Discourse with Pigsty PostgreSQL and embedded Redis
* [app/teable.yml](app/teable.yml) : launch the teable no-code database app
* [app/maybe.yml](app/maybe.yml) : launch the maybe personal finance app
* [app/jumpserver.yml](app/jumpserver.yml) : launch the JumpServer PAM / bastion host app
* [app/registry.yml](app/registry.yml) : launch the docker registry mirror

To run Silo as a standalone container, use its [Docker Compose template](../app/silo/README.md).

----------

## Demo Templates

In addition to the main templates, Pigsty provides a set of demo templates for different scenarios.

* [demo/bare.yml](demo/bare.yml) : minimal barebone 1-node starter config.
* [demo/el.yml](demo/el.yml) : four-node EL 8/9/10 sandbox reference configuration.
* [demo/debian.yml](demo/debian.yml) : four-node Debian/Ubuntu sandbox reference configuration.
* [demo/kernel.yml](demo/kernel.yml) : 10-node kernel matrix demo with one config file (PG 17~19; EL9/10 & Debian/Ubuntu).
* [demo/remote.yml](demo/remote.yml) : example config for monitoring a remote pgsql cluster or RDS PG.
* [demo/redis.yml](demo/redis.yml) : example config for redis clusters
* [demo/minio.yml](demo/minio.yml) : example config for a 4-node Silo cluster
* [demo/kafka.yml](demo/kafka.yml) : example config for Kafka KRaft clusters
* [demo/vault.yml](demo/vault.yml) runs a three-member OpenBao Raft cluster with a local HAProxy on all four nodes. An L2 VIP is optional. Run `vault.yml -l vault` after `deploy.yml`.
* [demo/saas.yml](demo/saas.yml) : feature-rich 1-node application template with a broad extension cache.
* [demo/wool.yml](demo/wool.yml) : low-cost Aliyun ECS demo template.
* [demo/demo.yml](demo/demo.yml) : config file for the pigsty [public demo](https://demo.pigsty.io)
* [demo/mysql.yml](demo/mysql.yml) : experimental MySQL 8.4 standalone + 3-node InnoDB Cluster example

----------

## Building Templates

The OSS build inventory is available only in the Pigsty source repository. Maintainers use it to build offline packages for EL 9/10, Debian 12/13, and Ubuntu 22.04/24.04/26.04. See [`conf/build/oss.yml`](https://github.com/pgsty/pigsty/blob/main/conf/build/oss.yml).
