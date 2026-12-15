# DeliverIQ AI — Known Limitations & Engineering Boundaries

1. **Public vs Synthetic Corpus Balance**
   - The public Zomato dataset (`allenborochin/zomato_delivery_EDA`) contains `38,964` raw records (`38,129` with valid `Time_Orderd` timestamps) spanning `2022-02-11` to `2022-04-06`.
   - To achieve the Track B 500,000-row database scale and 12 monthly range partitions (`2022-02` to `2023-01`), `461,871` records are stochastically generated (`is_synthetic = true`, `data_source = 'deliveriq_synthetic_v1'`).
   - Because public Zomato timestamps terminate in April 2022, chronological validation (`2022-10`..`2022-12`) and sealed test (`2022-12`..`2023-01`) evaluate on synthetic records; an independent chronological holdout check on the `38,129` real Zomato rows alone is separately reported in `docs/evaluation.md`.

2. **Public Dataset Missing Telemetry**
   - The Zomato CSV provides categorical `Weather_conditions` but no numeric `temperature_c` or `rainfall_mm` sensor readings (`NaN` preserved honestly for imputation), and no explicit pre-acceptance `estimated_prep_time_min` (modeled cleanly from pre-acceptance priors without reading `Time_Order_picked`).
   - `multiple_deliveries` (0–3 additional stops) is explicitly mapped to `active_rider_orders = multiple_deliveries + 1`.

3. **Routing & Traffic Fallbacks**
   - Without a paid `TOMTOM_API_KEY`, live road-segment traffic is unavailable and the platform explicitly displays `Simulated` scenario traffic controls.
   - Public OSRM demonstration servers impose rate limits; production deployments should configure an OpenRouteService key or a self-hosted OSRM instance. When routing providers fail or time out, the simulator uses a clearly labeled street-grid approximation (`is_fallback_geometry: true`).

4. **Simulation vs Live GPS**
   - All movement in the Live Delivery Simulator is piecewise linear interpolation along returned route geometry driven by a deterministic scenario clock, explicitly labeled `SIMULATED DELIVERY`. It is not live courier GPS telemetry.
   - Mid-journey dynamic disruptions adjust `scenario_adjusted_eta_min` via documented operational penalty rules while preserving the original order-acceptance ML prediction (`ml_predicted_duration_min`), because the acceptance-time model was not trained as an in-transit remaining-time regressor.
