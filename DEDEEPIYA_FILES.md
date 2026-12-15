# Member 2 File Ownership Manifest — Dedeepya

**Module:** Application & Operations Intelligence Engineering  
**GitHub Account:** To be connected after collaborator invitation to [`https://github.com/Monish-says/Deliveriq-ai`](https://github.com/Monish-says/Deliveriq-ai)  
**Upload Status:** **Withheld from the initial Monish GitHub push.** Preserved intact in the complete local workspace and GitLab (`origin`) deployment; queued for Dedeepya to review, test, commit, and merge via Pull Request under her own GitHub identity (see [DEDEEPIYA_ONBOARDING.md](./DEDEEPIYA_ONBOARDING.md)).

---

## 1. Technical Responsibilities

- FastAPI server lifecycle, REST/SSE routers, Pydantic endpoint wiring, `/health` and `/version` status probes
- Dynamic Delay Intelligence: threshold-gated operational recommendation engine comparing zones, traffic, rider batching, peak hours, and slow kitchens against live baselines
- Parameterized `city`, `city_zone`, `start_date`, `end_date` filtering across Delay, Zone, and Rider analytics
- City & spatial zone normalization integration across API option endpoints (`/api/v1/options`) and React controls
- External geospatial API integrations (`Open-Meteo` weather, `OSRM` / `OpenRouteService` road routing, `OpenFreeMap` tile style probe, optional `TomTom Orbis Traffic Flow` with `Simulated` fallback)
- Interactive Delivery Simulation engine (`SimulationStore` with TTL + LRU eviction, Haversine polyline distance/bearing interpolation, playback controls, SSE streaming, mid-journey disruption injection)
- Enterprise React + TypeScript + Vite SPA: DeliverIQ AI SVG branding, `NumericInput` controls, Recharts visualizations, MapLibre GL JS + Turf.js animated route simulation across all 8 views
- Automated backend API, simulation, UI, and integration test suites plus operations/simulation docs and live screenshots

---

## 2. Exact File Allocation (73 Files)

### FastAPI Entrypoint & REST/SSE APIs (`app/`)
| File Path | Role |
|---|---|
| `app/main.py` | FastAPI app factory, lifespan DB/model initialization, CORS middleware, static SPA mount & API router inclusion |
| `app/api/__init__.py` | API router package initialization |
| `app/api/system.py` | `GET /health` live PostgreSQL/model readiness checks and `GET /version` Git SHA/version telemetry |
| `app/api/predict.py` | `GET /api/v1/options` (zones/hubs/baselines) and `POST /api/v1/predict`, `/api/v1/explain` dispatch handlers |
| `app/api/analytics.py` | `GET /api/v1/analytics/*` (`overview`, `delays`, `zones`, `riders`, `festivals`, `model`, `data`) with dynamic filters |
| `app/api/integrations.py` | `GET /api/v1/integrations/status`, `POST /api/v1/routes`, `GET /api/v1/weather`, `GET /api/v1/traffic` |
| `app/api/simulations.py` | `POST /api/v1/simulations`, `GET`, `/control`, `/events`, and `/stream` Server-Sent Events endpoint |

### Shared Analytics Query Contract Inside Repository
| File Path | Role |
|---|---|
| *Inside `app/database/repository.py`* | **Shared Ownership Contract:** Dedeepya owns `get_overview()`, `get_delays()`, `_build_delay_recommendations()`, `get_zones()`, `get_riders()`, `get_model_and_festival_payload()`, and `get_data_intelligence()` parameterized analytics methods (file included in Monish's initial `app/database/` core because `app/ml/train.py` imports `export_training_and_val_frames()`; Dedeepya evolves analytics and recommendation rules via PRs) |

### External Weather, Routing, Traffic & Map Integrations (`app/integrations/`)
| File Path | Role |
|---|---|
| `app/integrations/__init__.py` | Integrations package initialization |
| `app/integrations/base.py` | Shared TTL cache and retry helper for resilient HTTP adapters |
| `app/integrations/weather.py` | Open-Meteo WMO forecast/current weather lookup & labeled fallback |
| `app/integrations/routing.py` | OSRM & OpenRouteService full GeoJSON road-geometry routing + street-grid fallback |
| `app/integrations/traffic.py` | Optional TomTom Orbis Traffic Flow adapter (`Simulated` scenario mode when unkeyed) |
| `app/integrations/map_style.py` | Live HTTP verification probe for configured MapLibre / OpenFreeMap vector tile style |

### Delivery Simulation Engine (`app/simulation/`)
| File Path | Role |
|---|---|
| `app/simulation/__init__.py` | Simulation package initialization |
| `app/simulation/engine.py` | Piecewise Haversine polyline interpolation, playback clock (`start`/`pause`/`resume`/`reset`/`set_speed`), event shocks, and TTL+LRU `SimulationStore` |

### React + TypeScript Frontend (`frontend/` — 29 Files)
| File Path | Role |
|---|---|
| `frontend/index.html` | Application HTML entry & metadata |
| `frontend/package.json` | Frontend dependencies (`react`, `maplibre-gl`, `@turf/turf`, `recharts`, `lucide-react`, `vitest`) |
| `frontend/package-lock.json` | Deterministic npm dependency lockfile |
| `frontend/tsconfig.json` | Strict TypeScript compiler configuration |
| `frontend/tsconfig.tsbuildinfo` | TypeScript incremental build cache configuration |
| `frontend/vite.config.ts` | Vite bundler & test configuration |
| `frontend/Dockerfile` | Nginx production container for standalone frontend builds |
| `frontend/nginx.conf` | Nginx SPA reverse proxy / fallback configuration |
| `frontend/vercel.json` | Optional Vercel static deployment routing rules |
| `frontend/.env.production.example` | Production `VITE_API_BASE_URL` & OpenFreeMap template |
| `frontend/public/favicon.svg` | Custom DeliverIQ AI vector browser favicon |
| `frontend/src/main.tsx` | React 19 DOM root mount |
| `frontend/src/App.tsx` | Sidebar layout shell, tab navigation across 8 modules, toast container |
| `frontend/src/index.css` | Tailwind v4 imports, MapLibre styles, animated CSS rain & heavy storm map layers |
| `frontend/src/vite-env.d.ts` | Vite client env type declarations |
| `frontend/src/api/client.ts` | Typed REST client for all FastAPI endpoints & analytics query builders |
| `frontend/src/types/api.ts` | Frontend TypeScript DTO interfaces mirroring Pydantic backend schemas |
| `frontend/src/utils/weatherPresets.ts` | Consistent manual weather preset mapping for temperature and rainfall inputs |
| `frontend/src/components/BrandLogo.tsx` | Original DeliverIQ AI emblem SVG, header logo, loading spinner & empty-state vectors |
| `frontend/src/components/UiPrimitives.tsx` | Reusable `NumericInput`, `KpiCard`, `SectionCard`, `StatusBadge`, `SkeletonBlock`, `ErrorAlert`, `ToastContainer` |
| `frontend/src/pages/OverviewPage.tsx` | Executive Overview KPIs, hourly dual-axis chart, zone delays, traffic & weather breakdowns |
| `frontend/src/pages/PredictPage.tsx` | Dynamic 32-feature ETA prediction form, Open-Meteo sync button, calibrated interval & TreeSHAP driver bars |
| `frontend/src/pages/SimulatorPage.tsx` | Interactive MapLibre + Turf.js simulator with auto OSRM routing, 60fps directional courier icon, storm overlay & crimson roadblock marker |
| `frontend/src/pages/DelayIntelPage.tsx` | Filterable (`city`, `city_zone`, date) dynamic recommendations, zone/rider/traffic/prep tables & charts |
| `frontend/src/pages/FestivalImpactPage.tsx` | Festival vs normal demand impact KPIs, zone sensitivity, distance error table & operating playbooks |
| `frontend/src/pages/ModelPerfPage.tsx` | Model comparison table, Actual vs Predicted scatter, residual histogram & segment MAE diagnostics |
| `frontend/src/pages/DataIntelPage.tsx` | Data quality table, monthly partitions, index benchmark visualization, filtered zone & rider summaries |
| `frontend/src/pages/SystemStatusPage.tsx` | Real-time subsystem status cards & backend version inspection |
| `frontend/src/__tests__/app.test.tsx` | Vitest suite verifying weather presets, query-string builders, `NumericInput` UX, and UI rendering |

### Deployment & App Helper Scripts / Configs (10 Files)
| File Path | Role |
|---|---|
| `scripts/build_frontend_prod.ps1` | PowerShell production React bundle builder injecting `VITE_API_BASE_URL` |
| `streamlit_app.py` | Optional zero-DB standalone Streamlit Cloud showcase wrapper |
| `.streamlit/config.toml` | Streamlit theme configuration |
| `packages.txt` | Debian system library (`libgomp1`) for Streamlit Cloud Linux runtime |
| `scripts/export_streamlit_snapshot.py` | Generates standalone analytics JSON snapshot for serverless demo environments |
| `scripts/prepare_hf_bundle.py` | Builds self-contained Hugging Face Space upload package |
| `scripts/deploy_hf_space.py` | CLI uploader for Hugging Face Spaces Docker SDK |
| `Dockerfile.cloudrun` | Google Cloud Run optional single-origin Docker build |
| `cloudbuild.yaml` | Google Cloud Build optional recipe |
| `.gcloudignore` | Google Cloud deployment ignore filter |

### Application, API, Simulation & App-Bundle Tests (`tests/` — 6 Files)
| File Path | Role |
|---|---|
| `tests/test_api.py` | FastAPI validation, `/health`, `/version`, `/predict`, `/explain`, threshold recommendation logic, filters, SSE & error handling |
| `tests/test_simulation.py` | Route interpolation, playback state transitions, TTL+LRU eviction, disruption detour geometry & ML baseline preservation |
| `tests/test_cloud_deploy.py` | Free-tier deployment configs (`render.yaml`, `firebase.json`, `frontend/vercel.json`) & CORS origin enforcement |
| `tests/test_cloudrun.py` | Optional Cloud Run build manifest & ignore validation |
| `tests/test_hf_bundle.py` | Standalone HF bundle exclusion & offline execution tests |
| `tests/test_streamlit.py` | Streamlit snapshot & offline fallback tests |

### Operations, API & Simulation Docs, Diagrams & UI Screenshots (13 Files)
| File Path | Role |
|---|---|
| `docs/api-reference.md` | Endpoint contracts, query parameters, and payload summaries across FastAPI routers |
| `docs/delay-intelligence.md` | Configurable threshold logic, baseline comparison rules & filter propagation |
| `docs/delivery-simulation.md` | Street routing, polyline interpolation, `SimulationStore` eviction & mid-run disruption rules |
| `docs/operations-recommendations.md` | Evidence-backed operational playbooks linked to SQL historical aggregates |
| `docs/diagrams/04-prediction-workflow.svg` | Live Prediction + TreeSHAP architecture flow |
| `docs/diagrams/05-delay-intelligence-workflow.svg` | Delay Intelligence filter-to-action workflow diagram |
| `docs/diagrams/06-delivery-simulation-workflow.svg` | Geospatial route simulation & disruption diagram |
| `docs/screenshots/overview.png` | Captured live UI screenshot — Executive Overview |
| `docs/screenshots/prediction-explain.png` | Captured live UI screenshot — Delivery Prediction + TreeSHAP |
| `docs/screenshots/live-simulator.png` | Captured live UI screenshot — Road-snapped Simulator, storm overlay & roadblock |
| `docs/screenshots/delay-intelligence.png` | Captured live UI screenshot — Delay Intelligence & Operations Analytics |
| `docs/screenshots/festival-impact.png` | Captured live UI screenshot — Festival-Season Distribution Shift |
| `docs/screenshots/model-performance.png` | Captured live UI screenshot — Model Performance & Diagnostics |
