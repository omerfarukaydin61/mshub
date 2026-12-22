# mshub-platform — docker compose için ince kısayol katmanı.
# Gerçek kaynak: docker-compose.yml (+ override) ve iki env dosyası
# (versions.env = sürüm pinleri / takip edilen; .env = sırlar-host, gitignore'da).

COMPOSE      := docker compose --env-file versions.env --env-file .env
# PROD: override'ı ATLAR → yalnız yayınlanmış image'lar.
COMPOSE_PROD := $(COMPOSE) -f docker-compose.yml

.DEFAULT_GOAL := help
.PHONY: help build up down restart logs ps pull deploy config schema validate-manifests test test-integration install-skill

help: ## Bu yardım listesini göster
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
	  | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

build: ## Yerel kaynaktan derle + ayağa kaldır (override.yml aktif)
	$(COMPOSE) up -d --build

up: ## Ayağa kaldır (build etmeden)
	$(COMPOSE) up -d

down: ## Servisleri durdur
	$(COMPOSE) down

restart: ## down + build + up
	$(COMPOSE) down
	$(COMPOSE) up -d --build

logs: ## Logları izle
	$(COMPOSE) logs -f --tail=100

ps: ## Servis durumu
	$(COMPOSE) ps

pull: ## Prod: yayınlanmış image'ları çek
	$(COMPOSE_PROD) pull

deploy: ## Prod: çek + ayağa kaldır (kaynaktan build yok)
	$(COMPOSE_PROD) pull
	$(COMPOSE_PROD) up -d

config: ## Birleşik compose yapılandırmasını (env çözülmüş) yazdır
	$(COMPOSE) config

schema: ## Manifest JSON Schema'sını mshub-docs/semalar/'a üret (kaynak: mshub-hub modeli)
	mkdir -p mshub-docs/semalar
	cd mshub-hub && uv run --quiet python -m mshub_hub.schema ../mshub-docs/semalar/manifest.schema.json

validate-manifests: ## services/*/mshub.yaml'ları hub'ın modeliyle doğrula
	cd mshub-hub && uv run --quiet python -m mshub_hub.manifest $(patsubst %,../%,$(wildcard services/*/mshub.yaml))

test: ## Bileşenlerin birim testleri
	cd mshub-hub && uv run --quiet pytest -q
	cd services/echo && uv run --quiet pytest -q
	cd services/sam3 && uv run --quiet pytest -q
	cd services/hunyuan3d && uv run --quiet pytest -q
	cd services/sam3d && uv run --quiet pytest -q
	cd mshub-cli && uv run --quiet pytest -q

test-integration: ## Hub'ın gerçek Docker'a karşı testleri (echo kopyaları; test imajı sonra silinir)
	$(COMPOSE) --profile test run --rm --build hub-test; status=$$?; \
	docker rmi mshub-hub:test >/dev/null; docker image prune -f >/dev/null; exit $$status

install-skill: ## mshub skill'ini bu PC'nin Claude oturumlarına kur (~/.claude/skills/mshub)
	mkdir -p "$(HOME)/.claude/skills/mshub"
	cp mshub-cli/skill/SKILL.md "$(HOME)/.claude/skills/mshub/SKILL.md"
