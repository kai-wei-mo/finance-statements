# Oneshot local run: refresh the ledger, then serve API + UI.
#   make            combine, check benefits, then serve
#   make pipeline   refresh output/ only (statement.out.csv + benefits.json)
#   make serve      API :8000 and UI :5173 (Ctrl-C stops both)
#   make seal       refresh ledger + benefits, write homelab secret.yaml, kubeseal
#
# UI:  http://127.0.0.1:5173
# API: http://127.0.0.1:8000

PYTHON ?= python3
API_PORT ?= 8000
WEB_PORT ?= 5173

CORE_INFRA ?= $(abspath ../homelab-core-infra)
SEAL_DIR ?= $(CORE_INFRA)/finance-statements
NAMESPACE ?= finance-statements
SECRET_NAME ?= finance-statements-data
KUBESEAL_CONTROLLER_NAME ?= sealed-secrets-controller
KUBESEAL_CONTROLLER_NAMESPACE ?= kube-system

.PHONY: run setup pipeline combine benefits serve seal

run: pipeline serve

setup:
	@test -x backend/venv/bin/python || $(PYTHON) -m venv backend/venv
	@test -x backend/venv/bin/uvicorn || backend/venv/bin/pip install -r backend/requirements.txt
	@test -x frontend/node_modules/.bin/vite || (cd frontend && npm ci)

pipeline: combine benefits

combine: setup
	cd backend && ./venv/bin/python3 combine_statements.py

benefits: combine
	cd backend && ./venv/bin/python3 check_benefits.py

serve: setup
	@echo "API  http://127.0.0.1:$(API_PORT)"
	@echo "UI   http://127.0.0.1:$(WEB_PORT)"
	@api=0; web=0; \
	cleanup() { \
	  trap '' INT TERM EXIT; \
	  if [ "$$api" -ne 0 ]; then kill "$$api" 2>/dev/null || true; fi; \
	  if [ "$$web" -ne 0 ]; then kill "$$web" 2>/dev/null || true; fi; \
	  wait 2>/dev/null || true; \
	}; \
	trap 'cleanup; exit 130' INT TERM; \
	trap 'cleanup' EXIT; \
	( cd backend && exec ./venv/bin/uvicorn explorer.api:app --reload --port $(API_PORT) ) & api=$$!; \
	( cd frontend && exec ./node_modules/.bin/vite --host 127.0.0.1 --port $(WEB_PORT) --strictPort ) & web=$$!; \
	while kill -0 "$$api" 2>/dev/null && kill -0 "$$web" 2>/dev/null; do sleep 1; done; \
	exit 1

seal: combine benefits
	@test -f output/statement.out.csv || (echo "missing output/statement.out.csv" && exit 1)
	@test -f output/benefits.json || (echo "missing output/benefits.json" && exit 1)
	@test -d "$(SEAL_DIR)" || (echo "missing $(SEAL_DIR) — clone homelab-core-infra next to this repo" && exit 1)
	mkdir -p "$(SEAL_DIR)"
	kubectl create secret generic $(SECRET_NAME) \
		--namespace=$(NAMESPACE) \
		--from-file=statement.out.csv=output/statement.out.csv \
		--from-file=benefits.json=output/benefits.json \
		--dry-run=client -o yaml > "$(SEAL_DIR)/secret.yaml"
	kubeseal \
		--controller-name=$(KUBESEAL_CONTROLLER_NAME) \
		--controller-namespace=$(KUBESEAL_CONTROLLER_NAMESPACE) \
		--format=yaml \
		< "$(SEAL_DIR)/secret.yaml" \
		> "$(SEAL_DIR)/sealed-$(SECRET_NAME).yaml"
	@echo "Wrote $(SEAL_DIR)/secret.yaml (gitignored)"
	@echo "Wrote $(SEAL_DIR)/sealed-$(SECRET_NAME).yaml"
