# Offer Strength Analyzer

Offer Strength Analyzer is a real estate decision-support service that combines deterministic scoring with AI-generated explanations to help both buyers and sellers understand offer competitiveness.

## Project Structure

```
backend/
  app/
    api/v1/           FastAPI routers for buyer and seller flows
    core/             Settings, AI integration helpers
    models/           Domain models shared across services
    schemas/          Pydantic request/response contracts
    services/         Rule-based scoring and negotiation logic
  tests/
    test_scoring.py   Deterministic unit tests for the scoring engine
frontend/
  examples/           TypeScript snippets demonstrating API usage
```

## Getting Started

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.app.main:app --reload
```

The service exposes FastAPI docs at `http://localhost:8000/docs`.

### Environment Variables

Create `backend/.env` with the following entries:

```
OPENAI_API_KEY=sk-...
# Optional overrides
OPENAI_MODEL=gpt-4o-mini
OPENAI_TIMEOUT_SECONDS=15
RE_API_BASE=https://api.realestateapi.com
RE_API_KEY=your-key
# Advisory tuning (optional)
DEFAULT_MORTGAGE_RATE=0.065
DEFAULT_MORTGAGE_TERM_YEARS=30
DEFAULT_INSURANCE_RATE=0.003
DEFAULT_MAINTENANCE_RATE=0.01
DEFAULT_CLOSING_COST_RATE=0.03
```

When `OPENAI_API_KEY` is omitted the API still responds, but explanations fall back to deterministic copy.

### Running the API

1. Install dependencies (only once): `python -m pip install -r requirements.txt`
2. Export env vars or populate `backend/.env`
3. Launch the dev server: `python -m uvicorn backend.app.main:app --reload`
4. Explore endpoints via `http://localhost:8000/docs`, or load the interactive UI at `http://localhost:8000/` (served from `frontend/static/`).

> Optional but recommended: isolate dependencies inside a virtual environment before step 1.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate
```

## Domain Flows

### Buyer inputs
- Property address, listing price, offer price
- Financing details: payment type, down payment %, credit score range, pre-approval flag
- Certainty levers: closing timeline, contingencies, earnest money, escalation clause

### Seller inputs
- Property address + listing price
- One or more offers (offer id, price, financing type, down payment, credit estimate, contingencies, earnest money, certainty flags)

### Scoring logic
- Weighted blend of price vs list, financing strength, credit, down payment, closing speed, contingency penalties, earnest money, and contract assurances (pre-approval + escalation clause)
- Deterministic classifications: Weak, Competitive, Strong, Very Strong
- Negotiation range + suggestions derived from rule adjustments

## API Overview

### `POST /api/v1/buyer/score`
Payload mirrors the buyer inputs above. Response includes:
- `overall_score` and `strength_classification`
- Score breakdown (per factor)
- Risk flags, negotiation suggestions, suggested counter range
- Market-backed insights: REAPI data provenance, fair value bands (conservative / fair / aggressive) with confidence, monthly cost + cash-to-close, structured risk assessment, negotiation intelligence, and a trust-focused recommendation summary.
- `ai_summary` (GPT-4o-mini explanation when enabled)

### `POST /api/v1/seller/compare`
Body accepts property details plus an array of offers. Response returns:
- Ranked offers with scores, classifications, and risk flags
- `best_offer_recommendation` summarizing why the top offer stands out
- AI summary highlighting price vs certainty trade-offs

See `backend/app/schemas/offer.py` for field-level validation.

## Frontend Reference

- `frontend/static/index.html` + `frontend/static/app.tsx` – production-less React + Tailwind experience mounted by FastAPI at `/`. Uses React 18 UMD builds, Babel Standalone (for JSX/TSX), and the rule-based APIs.
- `frontend/examples/OfferStrengthApp.tsx` – same UI as a TypeScript module if you prefer bundling with Vite/Create React App.
- `frontend/examples/buyerClient.tsx` / `sellerDashboard.tsx` – lightweight fetch helpers if you need terse integration points.

These files assume Tailwind-style utility classes but can be adapted to any styling system.

## AI Usage

All arithmetic and scoring live in `backend/app/services/scoring.py`. The AI client in `backend/app/core/ai_client.py` receives the structured, already-scored payloads and only produces natural language explanations. Set `OPENAI_API_KEY` in the environment to enable GPT-4o-mini responses. When the key is missing, the API gracefully falls back to deterministic copy.

## Testing

```bash
.venv\Scripts\python -m pytest backend/tests
# or
python -m pytest backend/tests
```

The included tests verify the scoring math and guard against accidental regressions.

## REAPI Integration
- `backend/app/services/reapi.py` wraps the Real Estate API, fetching listing snapshots (price, beds/baths, tax, HOA), market metrics (status, days-on-market, price reductions, heat), comparable sales with price-per-sqft, and metadata (source, last-updated, confidence notes).
- `backend/app/services/market_adapter.py` injects the fetched context into existing offer evaluations without changing deterministic score weights: list price anchors come from REAPI medians, risk flags incorporate market signals, and negotiation logic references local norms.
- `backend/app/services/advisory.py` layers the Fair Value Engine, Monthly Cost calculator, Offer Risk Engine, and Negotiation Intelligence on top of the rule-based score—producing conservative/fair/aggressive ranges, monthly ownership cost, structured risks, leverage signals, and trust-building recommendation summaries.
- Buyer and seller endpoints (`backend/app/api/v1/buyer.py`, `backend/app/api/v1/seller.py`) call the REAPI client transparently before invoking the deterministic scoring engine, preserving the original payloads while enriching outputs.
- Scoring remains deterministic; when REAPI is unreachable the system falls back to user-supplied values while flagging confidence notes so users understand data limitations.
