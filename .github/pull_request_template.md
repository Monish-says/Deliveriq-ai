## Summary
<!-- Briefly describe the changes introduced in this Pull Request. -->

## Modules Touched
- [ ] ML, Data Pipeline & PostgreSQL (`app/ml/`, `sql/`, `scripts/`)
- [ ] FastAPI, Operations Analytics, Integrations & Simulator (`app/api/`, `app/integrations/`, `app/simulation/`, `app/database/repository.py`)
- [ ] React Frontend (`frontend/`)
- [ ] Documentation / CI (`docs/`, `.github/`)

## Verification Run
- `pytest -v`:
- `npm test -- --run` & `npm run build` (if frontend changed):

## Checklist
- [ ] No post-acceptance target leakage or sealed-test label usage introduced.
- [ ] Shared interfaces (`app/schemas/`, `app/database/repository.py`) remain backward-compatible.
- [ ] No `.env` files, credentials, `node_modules/`, `.venv/`, or local database files staged.
- [ ] Relevant documentation updated to match code behavior.
