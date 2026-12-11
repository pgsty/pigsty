# Role: cache

> Create Offline Package Cache Tarball for Distribution

| **Module**        | [INFRA](https://pigsty.io/docs/infra) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/setup/offline  |
| **Related Roles** | `repo`, `infra`                       |


## Overview

The `cache` role creates an **offline package tarball** from an existing local repository:

- Verify repository directories exist and are populated
- Copy the versioned Pigsty source release artifact when staged locally
- Clean up dirty/unwanted packages to reduce size
- Recreate YUM/APT repository metadata
- Create a compressed tarball containing packages and optional source
- Fetch tarball to control node for distribution

This enables:
- **Offline Installation**: Deploy Pigsty without internet access
- **Air-Gapped Environments**: Perfect for secure/isolated networks
- **Faster Deployment**: Skip package downloads on new installations
- **Version Consistency**: Same packages across all deployments


## Prerequisites

Before running the cache role:

1. **Pigsty must be installed** on the target node (infra node)
2. **Local repo must exist** at `{{ repo_home }}/{{ repo_name }}` (default: `/www/pigsty`)
3. **`rsync` must be installed** on both control and target nodes (for `synchronize` module)
4. **SOW 0.3.0 must be available** from the Pigsty INFRA repository
5. The repo should contain all required packages (run `./infra.yml -t repo` first)
6. To include source in an air-gapped build, stage `dist/<version>/pigsty-<version>.tgz` first


## Playbooks

| Playbook    | Description                    |
|-------------|--------------------------------|
| `cache.yml` | Create offline package tarball |

```bash
# Create offline package from infra node
./cache.yml -l infra

# Create from specific node
./cache.yml -l 10.10.10.10
```


## File Structure

```text
roles/cache/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role metadata & dependencies
├── tasks/
│   ├── main.yml              # Cache creation logic
│   └── info.yml              # SHA-256 checksum manifest generation
├── templates/
│   └── deb-trim.py           # DEB pinentry exclusive-dependency trimmer
└── README.md                 # This documentation
```


## Tags

### Tag Hierarchy

```text
cache (via cache.yml)          # 3-play workflow: dir -> package -> info
│
├── cache_dir                  # (Play 1, localhost) Ensure dist/<version> exists
│
├── cache                      # (Play 2, target node) Package cache role
│   ├── cache_id (always)      # Calculate output filename
│   ├── cache_check            # Verify repo directories exist
│   ├── cache_src              # Copy staged Pigsty source artifact when present
│   ├── cache_create           # Clean packages & recreate metadata
│   ├── cache_tgz              # Create compressed tarball
│   └── cache_fetch            # Fetch tarball to control node
│
└── cache_info                 # (Play 3, localhost) Write SHA256SUMS & checksums
```


## Key Variables

### Cache Settings

| Variable         | Default                                   | Description                            |
|------------------|-------------------------------------------|----------------------------------------|
| `cache_pkg_name` | `pigsty-pkg-${version}.${os}.${arch}.tgz` | Output filename pattern                |
| `cache_pkg_dir`  | `dist/${version}`                         | Output directory on control node       |
| `cache_tmp_dir`  | `/var/tmp`                                | Working directory on target node       |
| `cache_repo`     | `pigsty`                                  | Repo names to cache (CSV for multiple) |

### Referenced Variables

| Variable    | Default        | Description                              |
|-------------|----------------|------------------------------------------|
| `version`   | `v4.7.0`       | Pigsty version string                    |
| `repo_home` | `/www`         | Repository base directory (symlink)      |
| `repo_name` | `pigsty`       | Repository name                          |

### Filename Placeholders

The `cache_pkg_name` supports these placeholders:

| Placeholder  | Example     | Description                |
|--------------|-------------|----------------------------|
| `${version}` | `v4.7.0`    | Pigsty version             |
| `${os}`      | `el9`, `u26`, `d12` | OS code from node_id |
| `${arch}`    | `x86_64`, `aarch64` | CPU architecture     |


## Output

### Tarball Location

The cache tarball is created at:

```text
dist/<version>/pigsty-pkg-<version>.<os>.<arch>.tgz
```

After fetching the archives, `cache_info` writes SHA-256 digests for every
`*.tgz` in the output directory, including the staged source archive.
`bin/release` replaces the source archive on each build. After the final source
and OS archives are in place, run
`./cache.yml -i <build-inventory> -t cache_info --skip-tags always` to regenerate
the manifests on the control node. This skips fact gathering on the build hosts.
`SHA256SUMS` and `checksums` are identical regular files. To verify an archive
set, run `sha256sum -c SHA256SUMS` or `shasum -a 256 -c SHA256SUMS` there.
Consumers of the previous MD5 `checksums` format must switch to SHA-256.

### Examples by Platform

| Platform     | Output Filename                                 |
|--------------|-------------------------------------------------|
| EL9 x86_64   | `dist/v4.7.0/pigsty-pkg-v4.7.0.el9.x86_64.tgz`  |
| EL8 aarch64  | `dist/v4.7.0/pigsty-pkg-v4.7.0.el8.aarch64.tgz` |
| Ubuntu 22.04 | `dist/v4.7.0/pigsty-pkg-v4.7.0.u22.x86_64.tgz`  |
| Ubuntu 24.04 | `dist/v4.7.0/pigsty-pkg-v4.7.0.u24.x86_64.tgz`  |
| Ubuntu 26.04 | `dist/v4.7.0/pigsty-pkg-v4.7.0.u26.x86_64.tgz`  |
| Debian 12    | `dist/v4.7.0/pigsty-pkg-v4.7.0.d12.x86_64.tgz`  |

### Tarball Contents

```text
pigsty/                        # repo_name directory
├── *.rpm or *.deb             # Package files
├── pigsty-v4.7.0.tgz          # Pigsty source release artifact, when available
├── repodata/                  # YUM metadata (RPM only)
│   ├── repomd.xml
│   └── *-primary.xml.gz       # Plus filelists/other metadata
├── Packages                   # APT metadata (DEB only)
├── Packages.gz                # APT metadata (DEB only)
└── repo_complete              # Package checksum marker
```


## Pigsty Source Artifact

The cache role never packages the current checkout implicitly and never downloads
source from the network. If `dist/<version>/pigsty-<version>.tgz` exists on the
control node, it is copied into the repository; otherwise the task is skipped.
The source step runs only when `repo_name` is included in `cache_repo`, ensuring
the artifact is part of the resulting cache tarball. SOW scans RPM/DEB packages
only and preserves the TGZ as a plain repository asset.

To include the source artifact, stage it before creating the cache:

```bash
# Create this only when the current checkout is intentionally the release input
bin/release v4.7.0

./cache.yml -l infra
```

With the default `repo_home` and `repo_name`, after extracting the outer cache
archive the source contract is:

```text
/www/pigsty/pigsty-<version>.tgz
```

This stable path can be consumed by a later bootstrap enhancement without
guessing from the build checkout or requiring network access.


## Dirty Package Cleanup

When building the cache, some unwanted packages are automatically removed to reduce tarball size and avoid conflicts:

| Pattern             | Platform | Reason                                                       |
|---------------------|----------|--------------------------------------------------------------|
| `*.i686.rpm`        | All RPM  | 32-bit packages from multilib repos                          |
| `*i386.deb`         | DEB      | 32-bit packages not needed on x86_64                         |
| `patroni*3.0.4*`    | All      | Old version conflicts with newer patroni                     |
| `proj-data*`        | EL9+     | Large optional geospatial data (500MB+)                      |
| `pinentry` extras   | DEB      | Alternative `pinentry` frontends and their exclusive GUI deps |

All cleanup runs in place during `cache_create` (running `-t cache_tgz` alone
packages the repository as-is without re-trimming):

- On RPM platforms, `patroni-etcd-3.0.4-*.rpm` and (EL9+) `proj-data*` are
  removed before `sow create --pigsty` builds metadata (SOW's Pigsty mode
  handles 32-bit packages and `patroni` 3.0.4).
- For a single DEB repository, the trimmer reads the fresh `Packages` index
  and keeps `pinentry-curses` for `gpg-agent`. It removes alternative providers
  and their exclusive dependencies, while keeping shared dependencies,
  inventory requests, and packages such as `dbus-user-session` that require
  an exact version of a retained package. Use the same package requests for
  building and caching a custom repository. If a URL download cannot be
  identified by filename, the trimmer keeps all packages.
- Multi-repository archives keep all DEB providers to preserve cross-repository
  dependencies. SOW refreshes metadata a second time only after a deletion.

Documentation packages are retained because other RPMs may require them.
For example, EL10's `annobin-plugin-gcc` requires the matching `annobin-docs`
version; deleting it breaks offline dependency resolution.


## Repository Metadata

RPM and DEB caches are plain repositories generated atomically by
`sow create --pigsty`. Legacy synthetic module metadata is not published. On
EL8/9, repositories that intentionally replace packages from distribution
module streams opt in with `module_hotfixes` in their repository definition.


## Using the Cache

### Manual Extraction

```bash
# Extract to /www (repo_home) on target node
# /www is typically symlinked to /data/nginx
tar -xzf pigsty-pkg-v4.7.0.el9.x86_64.tgz -C /www

# Verify extraction
ls -la /www/pigsty/
```

### Bootstrap Installation (Recommended)

```bash
# Use offline package during bootstrap
./bootstrap -p /path/to/pigsty-pkg-v4.7.0.el9.x86_64.tgz

# or if you already put it at /var/tmp/pkg.tgz
./bootstrap   # /var/tmp/pkg.tgz is used by default

# Bootstrap will:
# 1. Extract tarball to /www/pigsty
# 2. Configure local repo
# 3. Install ansible and dependencies
```

### Offline Deployment Workflow

```bash
# On internet-connected build machine:
1. Install Pigsty normally:     ./bootstrap && ./configure && ./deploy.yml
2. Create offline package:      ./cache.yml -l infra

# Transfer tarball to air-gapped environment as /var/tmp/pkg.tgz

# On air-gapped target machine:
3. Bootstrap with package:      ./bootstrap
4. Configure:                   ./configure
5. Install:                     ./deploy.yml
```


## Common Commands

```bash
# Full cache creation from infra nodes
./cache.yml -l infra

# Create cache from specific host
./cache.yml -l 10.10.10.10

# Only recreate repo metadata (skip fetch)
./cache.yml -l infra -t cache_create

# Copy staged source, create tarball, fetch, and write SHA-256 manifests (skip metadata)
./cache.yml -l infra -t cache_dir,cache_src,cache_tgz,cache_fetch,cache_info

# Show cache info only
./cache.yml -l infra -t cache_info --skip-tags always

# Specify the archive version explicitly
./cache.yml -l infra -e version=v4.7.0

# Cache multiple repos
./cache.yml -l infra -e cache_repo=pigsty,minio
```



## See Also

- `repo`: Build local repository (must run before cache)
- `infra`: Full infrastructure deployment
- [Offline Installation](https://pigsty.io/docs/setup/offline): Complete offline setup guide
- [Bootstrap](https://pigsty.io/docs/setup/offline/#bootstrap): Bootstrap process documentation
