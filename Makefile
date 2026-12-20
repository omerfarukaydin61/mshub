# mshub-platform — docker compose için ince kısayol katmanı.
# Gerçek kaynak: docker-compose.yml (+ override) ve iki env dosyası
# (versions.env = sürüm pinleri / takip edilen; .env = sırlar-host, gitignore'da).

COMPOSE      := docker compose --env-file versions.env --env-file .env
# PROD: override'ı ATLAR → yalnız yayınlanmış image'lar.
COMPOSE_PROD := $(COMPOSE) -f docker-compose.yml

.DEFAULT_GOAL := help
.PHONY: help build up down restart logs ps pull deploy config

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
