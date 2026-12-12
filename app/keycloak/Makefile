WAIT_TIMEOUT ?= 300

.PHONY: default up start down stop restart pull log info health

default: up
start: up
up:
	docker compose up -d --wait --wait-timeout $(WAIT_TIMEOUT)

stop:
	docker compose stop

down:
	docker compose down

health:
	@docker compose ps --format '{{.Health}}' keycloak | grep -qx healthy

restart:
	docker compose restart

pull:
	docker compose pull

log:
	docker compose logs -f keycloak

info:
	docker compose ps
