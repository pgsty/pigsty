SHELL := /bin/bash -e -o pipefail

WAIT_TIMEOUT ?= 600

default: up view

DOCKER_IMAGE_DIR=/tmp/docker/

up: view
	docker compose up -d --wait --wait-timeout $(WAIT_TIMEOUT)

start: up

restart:
	docker compose restart

view:
	@docker compose config --format json | jq -er '.services.hindsight.ports[] | "host port \(.published) -> container port \(.target)"'

log:
	docker compose logs -f

info:
	docker compose ps

health:
	docker compose exec -T hindsight python3 -c 'import os, urllib.request as http; port = os.getenv("HINDSIGHT_API_PORT", "8888"); http.urlopen(f"http://127.0.0.1:{port}/health/ready", timeout=5).close()'
	docker compose exec -T hindsight python3 -c 'from urllib.request import urlopen; urlopen("http://127.0.0.1:9999/api/banks?limit=1", timeout=5).close()'

stop:
	docker compose stop

down:
	docker compose down

clean:
	docker compose rm
	@echo "application containers removed; PostgreSQL data and the hindsight-cache volume are preserved"

pull:
	docker compose pull

save:
	mkdir -p $(DOCKER_IMAGE_DIR)
	@images="$$(docker compose config --images)"; test -n "$$images"; \
	archive_path="$(DOCKER_IMAGE_DIR)/hindsight.tgz"; \
	archive_tmp=$$(mktemp "$$archive_path.tmp.XXXXXX"); \
	trap 'rm -f -- "$$archive_tmp"' EXIT; \
	docker save $$images | gzip -c -9 > "$$archive_tmp"; \
	mv -f -- "$$archive_tmp" "$$archive_path"; \
	trap - EXIT

tarball: save
	tar -cvf /tmp/hindsight.tgz -C /tmp/docker hindsight.tgz

load:
	cat $(DOCKER_IMAGE_DIR)/hindsight.tgz | gzip -d -c - | docker load

.PHONY: default up view log info health down stop clean pull save tarball load start restart
