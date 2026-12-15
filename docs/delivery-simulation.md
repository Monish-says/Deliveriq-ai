# DeliverIQ AI — Interactive Geospatial Delivery Simulation

The simulation subsystem (`app/simulation/engine.py`, `app/api/simulations.py`, `frontend/src/pages/SimulatorPage.tsx`) pairs OSRM/ORS street routing with CatBoost baseline ETAs, continuous polyline progression, and mid-journey disruption modeling.

![DeliverIQ AI Delivery Simulation Workflow](./diagrams/06-delivery-simulation-workflow.svg)

---

## 1. End-to-End Flow

1. **Automatic Route Acquisition (`POST /api/v1/routes`):**
   - Queries OpenRouteService (when `OPENROUTESERVICE_API_KEY` is configured) or OSRM (`overview=full&geometries=geojson`) for genuine multi-point road geometry and street distance (`road_distance_km`).
   - Degrades cleanly to a labeled street-grid path (`is_fallback_geometry: true`) only when external routing services fail or time out. Never claims straight-line distance as road distance.
2. **ML Baseline Locking (`POST /api/v1/simulations`):**
   - Evaluates the acceptance-time CatBoost regressor (`ml_predicted_duration_min`) using road distance, operational presets/inputs, and optional Open-Meteo weather.
   - Locks `ml_predicted_duration_min` as an immutable baseline distinct from dynamic mid-run `scenario_adjusted_eta_min` (because the acceptance model was not trained as an in-transit remaining-time regressor).
3. **Polyline Interpolation & Bearing:**
   - Precomputes cumulative Haversine segment lengths across `active_geometry` (`compute_cumulative_distances`).
   - Interpolates exact `[lat, lon]` coordinates and compass bearing (`interpolate_along_route`) proportional to `elapsed_sim_min / scenario_adjusted_eta_min`.
   - Frontend uses Turf.js (`turf.lineSliceAlong`, `turf.along`, `turf.bearing`) inside a 60fps `requestAnimationFrame` loop synchronized with SSE (`/api/v1/simulations/{id}/stream`) and REST polling fallbacks.
4. **Disruption Injection (`POST /api/v1/simulations/{id}/events`):**
   - `sudden_rainfall` / Stormy condition shifts weather state and triggers animated map rain/storm overlays.
   - `route_disruption` / `traffic_congestion` shifts remaining street coordinates (`detour_km` added), draws a glowing red road stretch and animated roadblock marker (`Road Closure · Detour`), and updates `scenario_adjusted_eta_min`.
   - `prep_delay` and `workload_change` (`+1` stacked order) adjust remaining ETA deterministically using `simulation_seed`.

---

## 2. `SimulationStore` Lifecycle & Eviction (`app/simulation/engine.py`)

`SimulationStore` prevents unbounded memory growth in long-running FastAPI deployments:
- **TTL Expiration:** Stale runs expire after `SIMULATION_TTL_SEC` (`3600s` default) on read/write cleanup sweeps.
- **LRU Bounded Eviction:** Uses an `OrderedDict` capped at `SIMULATION_MAX_ITEMS` (`500` active runs); creating a new run when full evicts the least-recently-used ID while keeping active simulations untouched.
- **API Honesty:** Server payloads preserve `label = "SIMULATED DELIVERY"` so client interfaces never misrepresent synthetic dispatch telemetry as live courier GPS.
