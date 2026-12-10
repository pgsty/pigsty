# Role: repo

> Build and Serve Local Software Repository

| **Module**        | [INFRA](https://pigsty.io/docs/infra) |
|-------------------|---------------------------------------|
| **Docs**          | https://pigsty.io/docs/infra/admin/repo |
| **Related Roles** | `infra`, `cache`                      |


## Overview

The `repo` role creates a local software repository for offline installation:

- Check for existing local repo
- Download packages from upstream if needed
- Clean up dirty/unwanted packages
- Create APT/YUM repository metadata
- Serve repository via Nginx

This enables:
- **Offline Installation**: No internet access required after setup
- **Faster Deployment**: Local packages are much faster than upstream
- **Version Control**: Consistent package versions across all nodes
- **Air-Gapped Support**: Perfect for secure/isolated environments


## Playbooks

| Playbook     | Description                         |
|--------------|-------------------------------------|
| `deploy.yml` | Full deployment (includes repo)     |
| `infra.yml`  | Full infrastructure (includes repo) |


## File Structure

```text
roles/repo/
├── defaults/
│   └── main.yml              # Default variables
├── meta/
│   └── main.yml              # Role metadata & dependencies
├── tasks/
│   ├── main.yml              # Entry point: check -> prepare/build -> nginx
│   ├── build.yml             # [repo_build] Download packages & create repo
│   └── nginx.yml             # [repo_nginx] Setup temporary Nginx server
└── templates/
    ├── nginx.conf.j2         # Nginx main configuration
    ├── default.conf.j2       # Nginx server block for repo
    └── index.html.j2         # Repo landing page (shown during install)
```


## Tags

### Tag Hierarchy

```text
repo                           # Full role execution
│
├── repo_check                 # Check if repo already exists
│
├── repo_prepare               # Use existing repo if found
│
├── repo_build                 # Build repo from scratch (if not exists)
│   ├── repo_dir               # [repo_new] Create repo & ACME directories
│   ├── repo_upstream          # [repo_new] Configure upstream repos
│   │   ├── repo_remove        # Backup existing repo files
│   │   └── repo_add           # Add upstream repo definitions
│   ├── repo_url_pkg           # [repo_new] Download packages from URLs
│   ├── repo_cache             # [repo_new] Refresh package cache
│   ├── repo_boot_pkg          # [repo_new] Install bootstrap packages
│   ├── repo_pkg               # [repo_new] Download all required packages
│   ├── repo_create            # [repo_new] Create repo metadata (+ cleanup)
│   └── repo_use               # Configure system to use built repo
│
└── repo_nginx                 # Setup temporary Nginx server
```


## Key Variables

### Repository Settings

| Variable        | Default                 | Description                                          |
|-----------------|-------------------------|------------------------------------------------------|
| `repo_enabled`  | `true`                  | Enable local repo creation                           |
| `repo_name`     | `pigsty`                | Repository name                                      |
| `repo_home`     | `/www`                  | Repository base directory                            |
| `repo_endpoint` | `http://${admin_ip}:80` | Access URL for the repository                        |
| `repo_remove`   | `true`                  | Remove existing upstream repo files                  |
| `repo_modules`  | `infra,node,pgsql`      | Modules to include (`infra` is always added for SOW) |

> Note: On a fresh installation, the role creates `/www` as a symbolic link to
> `/data/nginx`. An existing directory or symlink is preserved. Keep `repo_home`
> aligned with `nginx_home` (`/www` by default) so Nginx serves the local repo.

SOW is required to rebuild repository metadata. Refresh offline archives and
existing local repositories made before this change, or install SOW 0.3.0 from
the Pigsty INFRA repository before running `repo_create` or `cache_create`.

### Package Sources

| Variable              | Default | Description                             |
|-----------------------|---------|-----------------------------------------|
| `repo_upstream`       | `[...]` | Upstream repo definitions (OS-specific) |
| `repo_packages`       | `[...]` | Package list to download                |
| `repo_extra_packages` | `[]`    | Additional packages to include          |
| `repo_url_packages`   | `[]`    | Direct URL downloads (binaries, etc.)   |

For RPM repositories, `module_hotfixes` is opt-in. Declare it explicitly in
the repository `meta` only when that repository intentionally supplies packages
that replace an EL module stream:

```yaml
- name: example
  # ... releases, arch, and baseurl ...
  meta: { module_hotfixes: 1 }
```

System repositories keep native DNF module filtering. The aggregate Pigsty
local repository is marked as a hotfix repository when it is configured.


## Repository Structure

```text
/www/                         # Usually a symlink -> /data/nginx on fresh installs
├── acme/                     # ACME HTTP-01 challenge webroot
└── pigsty/                   # repo_name
    ├── *.rpm                 # RPM packages (EL)
    ├── *.deb                 # DEB packages (Debian/Ubuntu)
    ├── repodata/             # YUM metadata (EL only)
    │   ├── repomd.xml
    │   └── *-primary.xml.gz  # Plus filelists/other metadata
    ├── Packages              # APT metadata (Debian/Ubuntu)
    ├── Packages.gz           # APT metadata (Debian/Ubuntu)
    └── repo_complete         # Completion marker (SHA-256 checksums)
```


## Workflow

### First Run (No Existing Repo)

```text
repo_check ─────► repo_build ─────────────────────────► repo_nginx
     │                │                                      │
     │                ├── repo_dir (create directories)      │
     │                ├── repo_upstream (add sources)        │
     │                ├── repo_url_pkg (download URLs)       │
     │                ├── repo_cache (refresh cache)         │
     │                ├── repo_boot_pkg (install tools)      │
     │                ├── repo_pkg (download packages)       │
     │                ├── repo_create (build metadata)       │
     │                └── repo_use (configure local repo)    │
     │                                                       │
     └─► repo_complete not found                    Start Nginx
```

### Subsequent Runs (Repo Exists)

```text
repo_check ─────► repo_prepare ─────► repo_nginx
     │                 │                   │
     │                 │                   │
     └─► repo_complete found         Start Nginx if not running
                       │
              Configure local repo file
```


## Dirty Package Cleanup

When downloading packages from upstream repositories, some unwanted packages may be pulled in.
These "dirty" packages are automatically cleaned up before creating repository metadata:

| Pattern           | Platform       | Reason                                      |
|-------------------|----------------|---------------------------------------------|
| `*.i686.rpm`      | All RPM        | 32-bit packages from multilib repos         |
| `*i386.deb`       | Debian/Ubuntu  | 32-bit packages not needed on x86_64        |
| `patroni*3.0.4*`  | All            | Old version conflicts with newer patroni    |

These packages can cause:
- Package conflicts during installation
- Unnecessary disk space usage
- Confusion when multiple versions exist

The cleanup and metadata publication happen atomically in `repo_create`
through `sow create --pigsty`.

Documentation packages are retained because other RPMs may require them.
For example, EL10's `annobin-plugin-gcc` requires the matching `annobin-docs`.


## Common Commands

```bash
# Full repo setup
./infra.yml -t repo

# Check and use existing repo only
./infra.yml -t repo_check,repo_prepare

# Force rebuild repo (even if exists)
# repo-build
./infra.yml -t repo_build -e repo_build=true

# Rebuild without downloading (use existing packages)
./infra.yml -t repo_build -e repo_packages=[] -e repo_url_packages=[]

# Only recreate repo metadata
./infra.yml -t repo_create

# Add upstream repo definitions
./infra.yml -t repo_upstream

# Download specific packages
./infra.yml -t repo_pkg -e repo_packages='["nginx","postgresql17"]'

# Setup/restart repo nginx
./infra.yml -t repo_nginx

# create offline package from the repo
./cache.yml
```



## See Also

- `infra`: Infrastructure deployment
- `cache`: Create offline package cache
- `node`: Node preparation (uses repo)
- [Offline Install](https://pigsty.io/docs/setup/offline): Offline installation guide
- [Repo Config](https://pigsty.io/docs/infra/admin/repo): Detailed configuration guide
