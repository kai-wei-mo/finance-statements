# finance-statements

Normalize bank statement CSVs into one categorized ledger, then explore it with a FastAPI + React UI.

## Layout

| Path | Purpose |
|------|---------|
| `statements/` | Drop bank exports here (`*.csv` / `*.CSV`). Optional `refunds/` and `replacements/`. |
| `config/` | `description_renames.json` + `description_categories.json` (same keys). Optional `card_accounts.json` for anniversary dates. |
| `output/` | Generated `statement.out.csv` and `benefits.json`. |
| `examples/` | Synthetic statements + config for a quick dry run. |
| `backend/` | Combine / API / `check_benefits.py`. |
| `frontend/` | Vite + React explorer (including a Benefits tab). |

Personal CSVs, mapping JSONs, and `output/` are gitignored. Copy the example JSON shapes from `examples/config/` when starting fresh.

## Local setup

```bash
cd backend
python3 -m venv venv
./venv/bin/pip install -r requirements.txt

cd ../frontend
npm install
```

## Personal data workflow

1. Put bank CSVs in `statements/` (filename stems: `chase-debit`, `chase-*`, `amex-*`, `c1-*`, `bilt-*`, `usbank-*`).
2. Put mapping JSONs in `config/`.
3. Combine, check card credits, and run the API:

```bash
cd backend
./venv/bin/python3 combine_statements.py
./venv/bin/python3 check_benefits.py
./venv/bin/uvicorn explorer.api:app --reload --port 8000
```

4. In another terminal:

```bash
cd frontend
npm run dev
```

Open http://localhost:5173 (`/api` proxies to port 8000).

## Credit-card benefit redemptions

`check_benefits.py` is a separate path from the combined ledger. Dining / Dunkin / Resy credits are stripped from `statement.out.csv`, so this reads raw CSVs in `statements/` and scores each issuer credit against its cap.

| Card | Tracked credits (facts checked 2026-08-16) |
|------|-----------------------------------------------|
| Amex Gold | $10/mo Uber Cash, $10/mo dining, $50 Resy per half, $7/mo Dunkin' ($424/yr), plus the limited-time $96 Uber One credit |
| Sapphire Preferred | $100 Chase Travel hotel / anniversary year, complimentary Apple TV year if activated by 2026-12-31 ($156), DoorDash $10/mo in-app, $120 Global Entry / TSA PreCheck / NEXUS every 4 years |
| Venture X | $300 Capital One Travel / anniversary year (checkout discount), $120 Global Entry / 4 years |

Uber Cash and the Venture X travel credit do **not** post as statement lines (applied in Uber / Capital One Travel). Those rows are marked `inferred`. Dunkin' / dining / Resy use posted credits, so a $3.50 Dunkin' month shows as `$3.50 / $7.00` partial.

Optional anniversary override: copy `examples/config/card_accounts.json` to `config/card_accounts.json` (`{"amex-gold": {"anniversary": "01-02"}}`). Otherwise the date is inferred from the annual-fee row.

JSON: `output/benefits.json`. Explorer tab: **Benefits**.

## Quick test with examples

```bash
cd backend
FINANCES_STATEMENTS_DIR=../examples/statements \
FINANCES_CONFIG_DIR=../examples/config \
FINANCES_OUTPUT_DIR=../examples/output \
./venv/bin/python3 combine_statements.py

FINANCES_STATEMENTS_DIR=../examples/statements \
FINANCES_CONFIG_DIR=../examples/config \
FINANCES_OUTPUT_DIR=../examples/output \
./venv/bin/python3 check_benefits.py --as-of 2025-03-31

FINANCES_OUTPUT_DIR=../examples/output \
./venv/bin/uvicorn explorer.api:app --reload --port 8000
```

Then `cd frontend && npm run dev` as above.

## Make

```bash
make            # combine + benefits, then serve locally
make pipeline   # refresh output/ only
make serve      # API :8000 and Vite :5173
make seal       # combine + benefits, write ../homelab-core-infra/finance-statements/secret.yaml, kubeseal
```

`make seal` needs `kubectl` + `kubeseal` pointed at the cluster. Commit only `sealed-finance-statements-data.yaml` in homelab-core-infra (plaintext `secret.yaml` is gitignored).

## Docker / Kubernetes

Single image for k8s (UI + API on :8000). Data is **not** baked in; mount pipeline outputs at `/app/output`.

```bash
docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t kaiweimo/finance-statements:0.1.0 \
  --push .
```

Private ingress lives in `homelab-core-infra` at **https://statements.home.chaewon.io**.
