# `make deploy` is the production command. There is no database, so no migrate step.
DOCKER_COMPOSE ?= docker compose

.PHONY: build up deploy down restart ps logs shell test

build:   ## build the image
	$(DOCKER_COMPOSE) build

up:      ## build and start the stack
	$(DOCKER_COMPOSE) up -d --build --remove-orphans

deploy:  ## production deploy: build, start, wait until healthy
	@test -f .env || { echo "Missing .env: copy .env.example and fill it in" >&2; exit 1; }
	$(DOCKER_COMPOSE) build
	$(DOCKER_COMPOSE) up -d --wait --wait-timeout 180 --remove-orphans

down:    ## stop the stack
	$(DOCKER_COMPOSE) down

restart: ## restart the stack
	$(DOCKER_COMPOSE) restart

ps:      ## list the containers
	$(DOCKER_COMPOSE) ps

logs:    ## follow the logs
	$(DOCKER_COMPOSE) logs -f

shell:   ## shell in the container
	$(DOCKER_COMPOSE) exec web sh

test:    ## run all checks (needs the development setup in README.md)
	cd backend && ruff check . && ruff format --check . && pytest -q
	cd frontend && npm run lint && npm run typecheck && npm test
