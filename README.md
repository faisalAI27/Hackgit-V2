# AidBridge AI

Core-logic backend pipeline for aid decisioning (no UI):

1. Ingest application + supporting docs
2. Extract fields (OCR stub over structured JSON/text)
3. Run consistency/fraud checks
4. Compute need score
5. Recommend allocation
6. Generate explainable decision report

## Requirements

- Python 3.11+

## Setup

```bash
cd aidbridge-ai
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .[dev,api]
```

## Environment

```bash
cp .env.example .env
```

Set at least:

- `OPENAI_API_KEY`
- `AIDBRIDGE_MAX_ALLOCATION`
- `AIDBRIDGE_STARTING_BUDGET`
- `AIDBRIDGE_POVERTY_LINE_MONTHLY_PER_PERSON`
- `AIDBRIDGE_STORAGE_BACKEND` (`sqlite` or `memory`)
- `AIDBRIDGE_SQLITE_PATH` (used when backend is `sqlite`)

## Run CLI Smoke Demo

```bash
aidbridge --sample
```

Or directly:

```bash
python -m aidbridge.cli --sample
```

## Run Tests

```bash
pytest -q
```

Fast fail on first error:

```bash
pytest -q --maxfail=1
```

Optional coverage:

```bash
pytest -q --cov=aidbridge --cov-report=term-missing
```

## Testing Notes

- All tests are deterministic (fixed timestamps, no random data, no network calls).
- OCR is tested in stub mode only (text/json inputs).
- CLI smoke test runs locally via `python -m aidbridge.cli --sample 1 --funds 50000`.

## Troubleshooting

- Import errors:
  - Ensure editable install is active: `pip install -e .[dev,api]`
  - Run tests from project root: `aidbridge-ai/`
- Pydantic validation errors:
  - Check CNIC format (`12345-1234567-1` or 13 digits)
  - Ensure numeric fields are non-negative (`monthly_income_claimed`, `dependents`, `requested_amount`)
- Fixture not found:
  - Verify `tests/conftest.py` exists and test file names start with `test_`
  - Confirm fixture names are unchanged (`fixed_form_low_income_large_family`, `dummy_storage`, etc.)
- Signature mismatch failures:
  - Re-check current function signatures in:
    - `src/aidbridge/tools/scoring.py`
    - `src/aidbridge/tools/validators.py`
    - `src/aidbridge/tools/allocation.py`
    - `src/aidbridge/tools/explain.py`
    - `src/aidbridge/pipeline.py`

## Project Notes

- Uses `src/` layout and package import-safe test config.
- Includes dependencies for OpenAI Agents SDK (`openai-agents`) and optional API serving (`fastapi`, `uvicorn`).
- Current OCR is a deterministic stub in `src/aidbridge/tools/ocr.py` for demo reliability.
