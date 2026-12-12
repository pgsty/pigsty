.PHONY: default up start down stop restart pull log info

default: up
start: up
up:
	docker compose up -d --wait --wait-timeout 300

stop: down
down:
	docker compose down

restart:
	docker compose restart

pull:
	docker compose pull

log:
	docker compose logs -f keycloak

info:
	docker compose ps
