###############################################################
# Pigsty JumpServer App
###############################################################

SHELL := /bin/bash -e -o pipefail
DOCKER_COMPOSE := docker compose -f docker-compose.yml

# Resolve the actual published address, including shell and Compose overrides.
WEB_URL = $$($(DOCKER_COMPOSE) config --format json | jq -er '.services.web.ports[] | select(.target == 80) | (.host_ip // "") as $$ip | (if ($$ip == "" or $$ip == "0.0.0.0") then "127.0.0.1" elif $$ip == "::" then "[::1]" elif ($$ip | contains(":")) then "[\($$ip)]" else $$ip end) as $$host | "http://\($$host):\(.published)"')

WAIT_TIMEOUT ?= 600

default: up view
start: up

# Core now runs Celery. Never leave a second scheduler on the same database.
preflight:
	@$(DOCKER_COMPOSE) config --format json | jq -e '.services.core | (.image | split(":")[-1]) as $$tag | \
		(.environment.CURRENT_VERSION == $$tag and ($$tag | test("^v?([1-4][.]|5[.][0-2][.])") | not))' >/dev/null || \
		{ echo 'Set JUMPSERVER_VERSION and CURRENT_VERSION to the same JumpServer 5.3+ release.' >&2; exit 1; }
	@services="$$($(DOCKER_COMPOSE) ps --all --orphans --services)"; \
	if grep -Eq '^(celery|chen|kael)$$' <<<"$$services"; then \
		echo 'Legacy JumpServer services found. Back up the deployment and run make down with the old Compose file first. See README.md.' >&2; \
		exit 1; \
	fi

up: preflight
	$(DOCKER_COMPOSE) up -d --wait --wait-timeout $(WAIT_TIMEOUT)

run: preflight
	$(DOCKER_COMPOSE) up

view:
	@url="$(WEB_URL)"; echo "visit http://jump.pigsty or $$url"

pull:
	$(DOCKER_COMPOSE) pull

config:
	$(DOCKER_COMPOSE) config

restart migrate upgrade-db: preflight
	$(DOCKER_COMPOSE) stop
	$(DOCKER_COMPOSE) up -d --wait --wait-timeout $(WAIT_TIMEOUT)

stop:
	$(DOCKER_COMPOSE) stop

down:
	$(DOCKER_COMPOSE) down

clean:
	$(DOCKER_COMPOSE) rm -f
	@echo "application containers removed; JumpServer data remains under JUMPSERVER_DATA and PostgreSQL"

log logs:
	$(DOCKER_COMPOSE) logs -f

status ps:
	$(DOCKER_COMPOSE) ps

health:
	@url="$(WEB_URL)"; curl --noproxy '*' -fsS --max-time 10 "$$url/api/health/"

exec:
	$(DOCKER_COMPOSE) exec core bash

.PHONY: default start preflight up run view pull config restart stop down clean log logs status ps health migrate upgrade-db exec
