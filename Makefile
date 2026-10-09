# Oneshot local run: refresh the ledger, then serve API + UI.
#   make            combine, chart, check benefits, then serve
#   make pipeline   refresh output/ only
#   make serve      API :8000 and UI :5173 (Ctrl-C stops both)
#
# UI:  http://127.0.0.1:5173
# API: http://127.0.0.1:8000

PYTHON ?= python3
API_PORT ?= 8000
WEB_PORT ?= 5173

.PHONY: run setup pipeline combine visualize benefits serve

run: pipeline serve

setup:
	@test -x backend/venv/bin/python || $(PYTHON) -m venv backend/venv
	@test -x backend/venv/bin/uvicorn || backend/venv/bin/pip install -r backend/requirements.txt
	@test -x frontend/node_modules/.bin/vite || (cd frontend && npm ci)

pipeline: combine visualize benefits

combine: setup
	cd backend && ./venv/bin/python3 combine_statements.py

visualize: combine
	cd backend && ./venv/bin/python3 visualizer.py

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
