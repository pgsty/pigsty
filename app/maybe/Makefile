###############################################################
# Pigsty Maybe App (Personal Finance Management)
###############################################################

SHELL := /bin/bash -e -o pipefail
DOCKER_COMPOSE := docker compose -f docker-compose.yml

# Resolve the actual published address, including shell and Compose overrides.
WEB_URL = $$($(DOCKER_COMPOSE) config --format json | jq -er '.services.web.ports[] | select(.target == 3000) | (.host_ip // "") as $$ip | (if ($$ip == "" or $$ip == "0.0.0.0") then "127.0.0.1" elif $$ip == "::" then "[::1]" elif ($$ip | contains(":")) then "[\($$ip)]" else $$ip end) as $$host | "http://\($$host):\(.published)"')

WAIT_TIMEOUT ?= 300

default: up view
start: up

up:
	$(DOCKER_COMPOSE) up -d --wait --wait-timeout $(WAIT_TIMEOUT)

run:
	$(DOCKER_COMPOSE) up

view:
	@url="$(WEB_URL)"; echo "visit http://maybe.pigsty or $$url"

pull:
	$(DOCKER_COMPOSE) pull

config:
	$(DOCKER_COMPOSE) config

restart:
	$(DOCKER_COMPOSE) restart

stop:
	$(DOCKER_COMPOSE) stop

down:
	$(DOCKER_COMPOSE) down

clean:
	$(DOCKER_COMPOSE) rm -f
	@echo "application containers removed; Maybe data remains under MAYBE_DATA and PostgreSQL"

log logs:
	$(DOCKER_COMPOSE) logs -f

status ps:
	$(DOCKER_COMPOSE) ps

health:
	@url="$(WEB_URL)"; curl --noproxy '*' -fsS --max-time 10 "$$url/up"

migrate:
	docker exec maybe-web ./bin/rails db:prepare

console:
	docker exec -it maybe-web ./bin/rails console

exec:
	docker exec -it maybe-web bash

.PHONY: default start up run view pull config restart stop down clean log logs status ps health migrate console exec
