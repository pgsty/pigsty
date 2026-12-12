SHELL := /bin/bash -e -o pipefail

default: up

up:
	docker compose up -d
	@$(MAKE) --no-print-directory health

run: up

start: up

down:
	docker compose down

restart:
	docker compose restart

# The distroless image has no HTTP client. Probe the published address.
view health:
	@docker compose config --format json | python3 probe.py $@

log:
	docker logs -f pg_exporter

info:
	docker inspect pg_exporter | jq

stop:
	docker compose stop

clean:
	docker stop pg_exporter; docker rm -f pg_exporter

pull:
	docker compose pull

rmi:
	docker rmi $$(docker compose config --images)

save:
	mkdir -p /tmp/docker
	@images="$$(docker compose config --images)"; test -n "$$images"; \
	archive_path="/tmp/docker/pg_exporter.tgz"; \
	archive_tmp=$$(mktemp "$$archive_path.tmp.XXXXXX"); \
	trap 'rm -f -- "$$archive_tmp"' EXIT; \
	docker save $$images | gzip -9 -c > "$$archive_tmp"; \
	mv -f -- "$$archive_tmp" "$$archive_path"; \
	trap - EXIT

load:
	cat /tmp/docker/pg_exporter.tgz | gzip -d -c - | docker load

.PHONY: default up run view health log info stop clean pull rmi save load start down restart
