WAIT_TIMEOUT ?= 300

default: up view

IMG_DIR=/tmp/docker/supabase

up:
	docker compose up -d --wait --wait-timeout $(WAIT_TIMEOUT)
start: up

stop:
	docker compose stop

down:
	docker compose down

view:
	@echo "visit https://supa.pigsty for supabase studio"

log:
	docker compose logs -f

info:
	docker compose ps

health:
	@docker compose ps --format '{{.Health}}' api-gw | grep -qx healthy

restart:
	docker compose restart

clean:
	docker compose rm

edit:
	vi .env

pull:
	docker compose -f docker-compose.yml pull
	docker compose -f docker-compose.yml -f docker-compose.kong.yml pull api-gw

dump: save
save:
	bash bin/dump

# copy to target machine: scp -r /tmp/docker xxx:/tmp/docker
tz: tarball
tarball: save
	tar -cvf /tmp/supabase.tgz -C /tmp/docker supabase

copy:
	ssh 10.10.10.10 'mkdir -p /tmp/docker/supabase'
	rsync -avz /tmp/docker/supabase/ 10.10.10.10:/tmp/docker/supabase/

load:
	bash bin/load

.PHONY: default up down start stop view log info restart clean edit pull dump save load tz tarball health
