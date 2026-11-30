API_DIR=apps/api
WEB_DIR=apps/web
RUST_DIR=crates/optimizer
RUST_CARGO ?= cargo
API_PYTHON = PYTHONPATH=. UV_CACHE_DIR=/tmp/uv-cache uv run python
STACK_WEB_PORT := $(if $(APIE_WEB_PORT),$(APIE_WEB_PORT),3000)
STACK_API_PORT := $(if $(APIE_API_PORT),$(APIE_API_PORT),8000)
STACK_WEB_BASE_URL := http://127.0.0.1:$(STACK_WEB_PORT)
STACK_API_BASE_URL := http://127.0.0.1:$(STACK_API_PORT)
DEMO_WEB_PORT ?= 3100
DEMO_API_PORT ?= 8100
DEMO_DB_PORT ?= 5433

.PHONY: \
	api-install \
	web-install \
	test \
	test-api \
	test-web \
	test-rust \
	clickhouse-bootstrap \
	verify-fmp \
	demo-smoke \
	stack-smoke \
	compose-up \
	compose-down \
	compose-logs \
	demo-boot \
	demo-reset \
	demo-rehearse \
	qa-all \
	api-dev \
	web-dev

api-install:
	cd $(API_DIR) && uv sync

web-install:
	npm install

test:
	cd $(API_DIR) && $(API_PYTHON) -m unittest discover -s tests -p "test_*.py"

test-api:
	cd $(API_DIR) && $(API_PYTHON) -m unittest discover -s tests -p "test_*.py"

test-web:
	npm run lint:web
	npm run build:web

test-rust:
	"$(RUST_CARGO)" test --manifest-path "$(RUST_DIR)/Cargo.toml"

clickhouse-bootstrap:
	cd $(API_DIR) && $(API_PYTHON) ../../scripts/bootstrap_clickhouse.py

verify-fmp:
	cd $(API_DIR) && $(API_PYTHON) -m unittest tests/test_market_provider_factory.py tests/test_fmp_market_provider.py tests/test_api_smoke.py
	cd $(API_DIR) && $(API_PYTHON) ../../scripts/verify_fmp.py

demo-smoke:
	cd $(API_DIR) && $(API_PYTHON) ../../scripts/demo_smoke.py

stack-smoke:
	WEB_BASE_URL="$${WEB_BASE_URL:-$(STACK_WEB_BASE_URL)}" API_BASE_URL="$${API_BASE_URL:-$(STACK_API_BASE_URL)}" python3 ./scripts/http_smoke.py

compose-up:
	docker compose up --build -d --wait

compose-down:
	docker compose down -v

compose-logs:
	docker compose logs --tail=200

demo-boot:
	APIE_WEB_PORT=$(DEMO_WEB_PORT) APIE_API_PORT=$(DEMO_API_PORT) APIE_DB_PORT=$(DEMO_DB_PORT) docker compose up --build -d --wait
	WEB_BASE_URL="$(if $(WEB_BASE_URL),$(WEB_BASE_URL),http://127.0.0.1:$(DEMO_WEB_PORT))" API_BASE_URL="$(if $(API_BASE_URL),$(API_BASE_URL),http://127.0.0.1:$(DEMO_API_PORT))" python3 ./scripts/http_smoke.py
	@printf "\nDemo is ready:\n- landing: http://127.0.0.1:$(DEMO_WEB_PORT)\n- onboarding: http://127.0.0.1:$(DEMO_WEB_PORT)/onboarding\n- dashboard: http://127.0.0.1:$(DEMO_WEB_PORT)/dashboard\n"

demo-reset:
	WEB_BASE_URL="$(if $(WEB_BASE_URL),$(WEB_BASE_URL),http://127.0.0.1:$(DEMO_WEB_PORT))" API_BASE_URL="$(if $(API_BASE_URL),$(API_BASE_URL),http://127.0.0.1:$(DEMO_API_PORT))" python3 ./scripts/http_smoke.py
	API_BASE_URL="$(if $(API_BASE_URL),$(API_BASE_URL),http://127.0.0.1:$(DEMO_API_PORT))" python3 -c "import json, os, urllib.request; req = urllib.request.Request(os.environ['API_BASE_URL'] + '/api/admin/jobs/demo_reset/run', data=b'', method='POST'); print(json.load(urllib.request.urlopen(req, timeout=20)))"
	WEB_BASE_URL="$(if $(WEB_BASE_URL),$(WEB_BASE_URL),http://127.0.0.1:$(DEMO_WEB_PORT))" API_BASE_URL="$(if $(API_BASE_URL),$(API_BASE_URL),http://127.0.0.1:$(DEMO_API_PORT))" python3 ./scripts/http_smoke.py

demo-rehearse: demo-boot
	@printf "\nRehearsal path:\n1. Open the landing page.\n2. Walk onboarding on /onboarding.\n3. Use /dashboard for evaluate, execute, and audit narrative.\n4. Run 'make demo-reset' before the live walkthrough.\n"

qa-all:
	cd $(API_DIR) && $(API_PYTHON) -m unittest discover -s tests -p "test_*.py"
	npm run lint:web
	npm run build:web
	"$(RUST_CARGO)" test --manifest-path "$(RUST_DIR)/Cargo.toml"
	cd $(API_DIR) && $(API_PYTHON) -m unittest tests/test_market_provider_factory.py tests/test_fmp_market_provider.py tests/test_api_smoke.py
	cd $(API_DIR) && $(API_PYTHON) ../../scripts/verify_fmp.py
	cd $(API_DIR) && $(API_PYTHON) ../../scripts/demo_smoke.py

api-dev:
	cd $(API_DIR) && uv run uvicorn app.main:app --reload --port 8000

web-dev:
	cd $(WEB_DIR) && npm run dev
