# mshub-platform: a thin layer of shortcuts over docker compose.
# Source of truth: docker-compose.yml (+ override) and two env files
# (versions.env = version pins, tracked; .env = secrets and host settings, gitignored).

COMPOSE      := docker compose --env-file versions.env --env-file .env
# PROD: SKIPS the override → published images only.
COMPOSE_PROD := $(COMPOSE) -f docker-compose.yml

.DEFAULT_GOAL := help
.PHONY: help build up down restart logs ps pull deploy config schema validate-manifests test test-integration install-skill

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
	  | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

build: ## Build from local source and start (override.yml active)
	$(COMPOSE) up -d --build

up: ## Start (without building)
	$(COMPOSE) up -d

down: ## Stop the services
	$(COMPOSE) down

restart: ## down + build + up
	$(COMPOSE) down
	$(COMPOSE) up -d --build

logs: ## Follow the logs
	$(COMPOSE) logs -f --tail=100

ps: ## Service status
	$(COMPOSE) ps

pull: ## Prod: pull the published images
	$(COMPOSE_PROD) pull

deploy: ## Prod: pull and start (no build from source)
	$(COMPOSE_PROD) pull
	$(COMPOSE_PROD) up -d

config: ## Print the merged compose configuration (env resolved)
	$(COMPOSE) config

schema: ## Generate the manifest JSON Schema into mshub-docs/schemas/ (source: the mshub-hub model)
	mkdir -p mshub-docs/schemas
	cd mshub-hub && uv run --quiet python -m mshub_hub.schema ../mshub-docs/schemas/manifest.schema.json

validate-manifests: ## Validate services/*/mshub.yaml with the hub's model
	cd mshub-hub && uv run --quiet python -m mshub_hub.manifest $(patsubst %,../%,$(wildcard services/*/mshub.yaml))

test: ## Unit tests of the components
	cd mshub-hub && uv run --quiet pytest -q
	cd services/echo && uv run --quiet pytest -q
	cd services/sam3 && uv run --quiet pytest -q
	cd services/hunyuan3d && uv run --quiet pytest -q
	cd services/sam3d && uv run --quiet pytest -q
	cd mshub-cli && uv run --quiet pytest -q

test-integration: ## Hub tests against real Docker (copies of echo; the test image is removed afterwards)
	$(COMPOSE) --profile test run --rm --build hub-test; status=$$?; \
	docker rmi mshub-hub:test >/dev/null; docker image prune -f >/dev/null; exit $$status

install-skill: ## Install the mshub skill for this machine's Claude sessions (~/.claude/skills/mshub)
	mkdir -p "$(HOME)/.claude/skills/mshub"
	cp mshub-cli/skill/SKILL.md "$(HOME)/.claude/skills/mshub/SKILL.md"
