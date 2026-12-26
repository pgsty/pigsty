# Pigsty Docker

Run Pigsty in Docker containers with full systemd support.

Works on both **macOS** (Docker Desktop) and **Linux**.

- Docker Hub: https://hub.docker.com/r/pgsty/pigsty
- [Docker deployment guide](https://pigsty.io/docs/setup/docker/)
- GitHub: https://github.com/pgsty/pigsty

------

## Quick Start

Check that host ports 2222, 8080, 8443, and 5432 are available, or change them in [`.env`](.env). From a Git checkout, build and launch the v4.7.1 image locally.

```bash
cd ~/pigsty/docker
make build launch
```

If the matching tag is available on [Docker Hub](https://hub.docker.com/r/pgsty/pigsty/tags), `make launch` can pull it on first use.

------

## Image

The local `linux/arm64` build is about **1.5 GB** (`docker image inspect pgsty/pigsty:v4.7.1` reports `Size` in bytes). It includes Debian 13.8, systemd, SSH, PIG 1.15.0, and Ansible. Docker Hub lists compressed pull sizes by tag and architecture.

- Supports **amd64** (x86_64) and **arm64** (Apple Silicon, AWS Graviton)
- The build uses the Pigsty version as its image tag (`v4.7.1`). The release workflow can also publish `latest`.
- Configuration pre-generated with docker template
- Ready to deploy with `./deploy.yml`

The Dockerfile pins Debian 13.8 to the [multi-platform index for `trixie-20261218`](https://github.com/docker-library/repo-info/blob/353994f3bf69c63654c1542efa470d912fa2ade0/repos/debian/remote/trixie-20261218.md).
It includes both `linux/amd64` and `linux/arm64`. `make test` reads the same image reference from the Dockerfile.

The image contains the deployment tools and Pigsty source. New builds default to PostgreSQL 19. For an existing volume, [pin the installed major](../conf/README.md#existing-clusters) before deploying.

> Web Portal & PostgreSQL are available after **Deployment** (`./deploy.yml`)

------

## Configuration

Configure ports via environment variables or [`.env`](.env) file:

| Variable            | Default  | Container | Description |
|---------------------|----------|-----------|-------------|
| `PIGSTY_VERSION`    | v4.7.1   | -         | Image tag   |
| `PIGSTY_SSH_PORT`   | 2222     | 22        | SSH access  |
| `PIGSTY_HTTP_PORT`  | 8080     | 80        | Nginx HTTP  |
| `PIGSTY_HTTPS_PORT` | 8443     | 443       | Nginx HTTPS |
| `PIGSTY_PG_PORT`    | 5432     | 5432      | PostgreSQL  |

------

## Accessing Services

| Service    | URL / Command                                                    | Credentials        |
|------------|------------------------------------------------------------------|--------------------|
| SSH        | `ssh root@localhost -p 2222`                                     | `pigsty`           |
| Web Portal | http://localhost:8080                                            | -                  |
| Grafana    | http://localhost:8080/ui                                         | `admin` / `pigsty` |
| PostgreSQL | `psql postgres://dbuser_dba:DBUser.DBA@localhost:5432/postgres`  | `DBUser.DBA`       |

> Web Portal & PostgreSQL are available after **Deployment** (`./deploy.yml`)


------

## Commands Reference

### Docker Compose (Recommended)

```bash
make up           # Start container
make down         # Stop and remove
make exec         # Enter container
make config       # Run ./configure (optional)
make deploy       # Run ./deploy.yml
make launch       # up + config + deploy
```

### Build Image

```bash
make build        # Build image locally
make buildnc      # Build without cache
make push         # Build and push multi-arch image
```

Builds require a Git checkout, Git, and GNU tar (`brew install gnu-tar` on macOS).
Each build runs `bin/release` to package tracked source from the current working
tree, including local edits, into the ignored `pigsty.tgz` build input. Add new
source files to Git before building. The Docker context includes only this
archive and the Dockerfile; local runtime data and PKI files are excluded.

The default versions are `VERSION=v4.7.1` and `PIG_VERSION=1.15.0`. The build
downloads the selected PIG release's Debian package for the target architecture
and verifies it against the release's SHA-256 manifest. `VERSION`
must match the source checkout (a prerelease suffix is allowed), while `TAG`
can name a development image independently:

```bash
make build TAG=dev
```

To include [PIG 1.15.0](https://github.com/pgsty/pig/releases/tag/v1.15.0) in a local image, run
`make build TAG=dev PIG_VERSION=1.15.0`. The build uses the standalone DEB for the selected architecture.

Pull request CI uses the same source packaging step, so it can build a candidate
before its release tarball is published. For a direct Docker build, run
`make source` first and pass matching `VERSION` (without `v`) and `PIG_VERSION`
build arguments when overriding the defaults.

### Alternative (docker run)

```bash
make run          # Run with docker run
make clean        # Stop and remove
make purge        # Remove + delete ./data
```

### Container Access

```bash
make exec         # Bash into container
make ssh          # SSH into container
make log          # View logs
make status       # systemd status
make ps           # Process list
```

------

## Manual Run

If you prefer `docker run` over `docker compose`:

```bash
mkdir -p ./data
docker run -d --privileged --name pigsty --hostname pigsty \
  -p 2222:22 -p 8080:80 -p 8443:443 -p 5432:5432 \
  -v ./data:/data \
  pgsty/pigsty:v4.7.1

docker exec -it pigsty ./configure -c docker -g --ip 127.0.0.1
docker exec -it pigsty ./deploy.yml
```

------

## Requirements

- Docker 20.10+ (Docker Engine on Linux / Docker Desktop on macOS)
- At least 1 vCPU / 2GB+ RAM
- 20GB+ disk space
