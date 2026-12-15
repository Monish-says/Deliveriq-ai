import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CloudRain, Cpu, Gauge, Sparkles } from 'lucide-react';
import { apiClient } from '../api/client';
import type { ExplainResponse, OptionsResponse, PredictionRequest, PredictionResponse } from '../types/api';
import { formatWeatherSourceBadge, getWeatherPresetForCondition } from '../utils/weatherPresets';
import { EmptyStateGraphic, TelemetrySpinner } from '../components/BrandLogo';
import { ErrorAlert, NumericInput, SectionCard, StatusBadge } from '../components/UiPrimitives';

export const PredictPage: React.FC<{ notify: (msg: string, tone?: 'info' | 'success' | 'error') => void }> = ({
  notify,
}) => {
  const [options, setOptions] = useState<OptionsResponse | null>(null);
  const [form, setForm] = useState<PredictionRequest>({
    city: 'Mumbai',
    urbanization_category: 'Metropolitan',
    city_zone: 'Mumbai - Central',
    distance_km: 5.8,
    estimated_prep_time_min: 14.0,
    order_hour: 20,
    order_day: 4,
    weather_condition: 'Rainy',
    temperature_c: 23.0,
    rainfall_mm: 4.5,
    traffic_level: 'High',
    rider_rating: 4.6,
    active_rider_orders: 2,
    vehicle_type: 'motorcycle',
    vehicle_condition: 1,
    order_type: 'Meal',
    is_festival: false,
    rider_hist_avg_20: 27.0,
    rider_hist_order_count: 35,
    zone_prev_hour_avg_delivery: 28.5,
    zone_prev_hour_order_count: 18,
    input_source: 'manual',
    weather_source: 'manual',
  });

  const [prediction, setPrediction] = useState<PredictionResponse | null>(null);
  const [explanation, setExplanation] = useState<ExplainResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [enriching, setEnriching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .getOptions()
      .then((opts) => {
        setOptions(opts);
        if (opts.cities.length > 0 && !opts.cities.includes(form.city)) {
          const c = opts.cities[0];
          const z = opts.city_zones[c]?.[0] || `${c} - Central`;
          setForm((prev) => ({
            ...prev,
            city: c,
            city_zone: z,
            zone_prev_hour_avg_delivery: opts.zone_baselines[z] || 26.5,
          }));
        }
      })
      .catch((err) => notify(`Failed to load options: ${err.message}`, 'error'));
  }, []);

  const handleCityChange = (city: string) => {
    const zones = options?.city_zones[city] || [`${city} - Central`];
    const zone = zones[0];
    setForm((prev) => ({
      ...prev,
      city,
      city_zone: zone,
      zone_prev_hour_avg_delivery: options?.zone_baselines[zone] || prev.zone_prev_hour_avg_delivery,
    }));
  };

  const handleWeatherConditionChange = (nextCond: string) => {
    const preset = getWeatherPresetForCondition(nextCond);
    setForm((prev) => ({
      ...prev,
      weather_condition: nextCond,
      temperature_c: preset.temperature_c,
      rainfall_mm: preset.rainfall_mm,
      weather_source: 'manual',
      input_source: 'manual',
    }));
  };

  const handleEnrichLiveConditions = async () => {
    const demoLoc = options?.demo_locations[form.city]?.[0];
    const lat = demoLoc?.lat ?? 19.122;
    const lon = demoLoc?.lon ?? 72.835;
    setEnriching(true);
    try {
      const [wx, tf] = await Promise.all([
        apiClient.lookupWeather(form.city, lat, lon),
        apiClient.lookupTraffic(lat, lon, form.traffic_level),
      ]);
      setForm((prev) => ({
        ...prev,
        weather_condition: wx.weather_condition,
        temperature_c: wx.temperature_c,
        rainfall_mm: wx.rainfall_mm,
        traffic_level: tf.traffic_level,
        weather_source: wx.is_live_data ? 'live_api' : 'simulated',
        input_source: wx.is_live_data ? 'enriched_open_meteo' : 'enriched_fallback',
      }));
      notify(
        wx.is_live_data
          ? `Live Open-Meteo weather applied (${wx.weather_condition}, ${wx.temperature_c}°C)`
          : `Fallback weather applied (${wx.note})`,
        wx.is_live_data ? 'success' : 'info'
      );
    } catch (err: any) {
      notify(err.message || 'Condition enrichment failed', 'error');
    } finally {
      setEnriching(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const [predRes, expRes] = await Promise.all([apiClient.predict(form), apiClient.explain(form)]);
      setPrediction(predRes);
      setExplanation(expRes);
    } catch (err: any) {
      setError(err.message || 'Prediction request failed.');
    } finally {
      setLoading(false);
    }
  };

  const zonesForCity = options?.city_zones[form.city] || [form.city_zone];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Delivery Duration Prediction & SHAP Explainability</h1>
          <p className="text-xs text-slate-500 mt-1">
            Real-time ETA forecasting powered by route distance, kitchen load, weather, and congestion signals.
          </p>
        </div>
        <button
          type="button"
          onClick={handleEnrichLiveConditions}
          disabled={enriching}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-xs cursor-pointer disabled:opacity-60"
        >
          <CloudRain className="w-4 h-4 text-sky-600" />
          {enriching ? 'Enriching...' : 'Sync Open-Meteo Weather & Traffic'}
        </button>
      </div>

      {error && <ErrorAlert message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Form Panel */}
        <SectionCard
          title="Order & Dispatch Parameters"
          subtitle="Available at prediction point (order acceptance)"
          className="lg:col-span-5"
        >
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <label className="block">
                <span className="text-xs font-medium text-slate-700">City</span>
                <select
                  value={form.city}
                  onChange={(e) => handleCityChange(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  {(options?.cities || [form.city]).map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Spatial Zone</span>
                <select
                  value={form.city_zone}
                  onChange={(e) => {
                    const nextZone = e.target.value;
                    setForm((prev) => ({
                      ...prev,
                      city_zone: nextZone,
                      zone_prev_hour_avg_delivery:
                        options?.zone_baselines[nextZone] ?? prev.zone_prev_hour_avg_delivery,
                    }));
                  }}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  {zonesForCity.map((z) => (
                    <option key={z} value={z}>
                      {z}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Urbanization Tier</span>
                <select
                  value={form.urbanization_category || 'Metropolitan'}
                  onChange={(e) => setForm({ ...form, urbanization_category: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  {(options?.urbanization_categories || ['Metropolitan', 'Urban', 'Semi-Urban']).map((u) => (
                    <option key={u} value={u}>
                      {u}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Order Type</span>
                <select
                  value={form.order_type}
                  onChange={(e) => setForm({ ...form, order_type: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  {(options?.order_types || ['Meal', 'Snack', 'Drinks', 'Buffet']).map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Distance (km)</span>
                <NumericInput
                  min={0.1}
                  max={50}
                  fallback={5.8}
                  placeholder="0.1 - 50 km"
                  value={form.distance_km}
                  onChangeValue={(v) => setForm((prev) => ({ ...prev, distance_km: v }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Est. Prep Time (min)</span>
                <NumericInput
                  min={2}
                  max={90}
                  fallback={14}
                  placeholder="2 - 90 min"
                  value={form.estimated_prep_time_min}
                  onChangeValue={(v) => setForm((prev) => ({ ...prev, estimated_prep_time_min: v }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Order Hour (0-23)</span>
                <NumericInput
                  integer
                  min={0}
                  max={23}
                  fallback={20}
                  placeholder="0 - 23"
                  value={form.order_hour}
                  onChangeValue={(v) => setForm((prev) => ({ ...prev, order_hour: v }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Day of Week</span>
                <select
                  value={form.order_day}
                  onChange={(e) => setForm({ ...form, order_day: parseInt(e.target.value, 10) })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  {['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'].map((d, idx) => (
                    <option key={d} value={idx}>
                      {d}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Weather</span>
                <select
                  value={form.weather_condition}
                  onChange={(e) => handleWeatherConditionChange(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  {(options?.weather_conditions || ['Sunny', 'Cloudy', 'Rainy', 'Stormy', 'Fog', 'Windy']).map((w) => (
                    <option key={w} value={w}>
                      {w}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Temperature (°C)</span>
                <NumericInput
                  min={-10}
                  max={55}
                  fallback={25}
                  placeholder="-10 - 55 °C"
                  value={form.temperature_c}
                  onChangeValue={(v) =>
                    setForm((prev) => ({
                      ...prev,
                      temperature_c: v,
                      weather_source: 'manual',
                      input_source: 'manual',
                    }))
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Rainfall (mm)</span>
                <NumericInput
                  min={0}
                  max={200}
                  fallback={0}
                  placeholder="0 - 200 mm"
                  value={form.rainfall_mm}
                  onChangeValue={(v) =>
                    setForm((prev) => ({
                      ...prev,
                      rainfall_mm: Math.max(0, v),
                      weather_source: 'manual',
                      input_source: 'manual',
                    }))
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Traffic Density</span>
                <select
                  value={form.traffic_level}
                  onChange={(e) => setForm({ ...form, traffic_level: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  {(options?.traffic_levels || ['Low', 'Medium', 'High', 'Jam']).map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Rider Rating (1-5)</span>
                <NumericInput
                  min={1}
                  max={5}
                  fallback={4.6}
                  placeholder="1.0 - 5.0"
                  value={form.rider_rating}
                  onChangeValue={(v) => setForm((prev) => ({ ...prev, rider_rating: v }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Active Rider Orders</span>
                <NumericInput
                  integer
                  min={1}
                  max={6}
                  fallback={1}
                  placeholder="1 - 6"
                  value={form.active_rider_orders}
                  onChangeValue={(v) => setForm((prev) => ({ ...prev, active_rider_orders: v }))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-mono"
                />
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Vehicle Type</span>
                <select
                  value={form.vehicle_type}
                  onChange={(e) => setForm({ ...form, vehicle_type: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  {(options?.vehicle_types || ['motorcycle', 'scooter', 'electric_scooter']).map((v) => (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-xs font-medium text-slate-700">Vehicle Condition (0-3)</span>
                <select
                  value={form.vehicle_condition}
                  onChange={(e) => setForm({ ...form, vehicle_condition: parseInt(e.target.value, 10) })}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  <option value={0}>0 · Needs Service</option>
                  <option value={1}>1 · Standard</option>
                  <option value={2}>2 · Good</option>
                  <option value={3}>3 · Optimal</option>
                </select>
              </label>
            </div>

            <details className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5">
              <summary className="text-[11px] font-semibold text-slate-700 cursor-pointer select-none">
                Advanced Historical Priors (As-Of Rider & Zone Windows)
              </summary>
              <div className="grid grid-cols-2 gap-2.5 mt-2.5">
                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Rider Avg Last 20 (min)</span>
                  <NumericInput
                    min={5}
                    max={120}
                    fallback={27.0}
                    placeholder="5 - 120 min"
                    value={form.rider_hist_avg_20 ?? 27.0}
                    onChangeValue={(v) => setForm((prev) => ({ ...prev, rider_hist_avg_20: v }))}
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-xs font-mono bg-white"
                  />
                </label>
                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Rider Hist Order Count</span>
                  <NumericInput
                    integer
                    min={0}
                    max={100000}
                    fallback={35}
                    placeholder="0 - 100000"
                    value={form.rider_hist_order_count}
                    onChangeValue={(v) => setForm((prev) => ({ ...prev, rider_hist_order_count: v }))}
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-xs font-mono bg-white"
                  />
                </label>
                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Zone Prev 1h Avg (min)</span>
                  <NumericInput
                    min={5}
                    max={120}
                    fallback={28.5}
                    placeholder="5 - 120 min"
                    value={form.zone_prev_hour_avg_delivery ?? 28.5}
                    onChangeValue={(v) => setForm((prev) => ({ ...prev, zone_prev_hour_avg_delivery: v }))}
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-xs font-mono bg-white"
                  />
                </label>
                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Zone Prev 1h Orders</span>
                  <NumericInput
                    integer
                    min={0}
                    max={50000}
                    fallback={18}
                    placeholder="0 - 50000"
                    value={form.zone_prev_hour_order_count}
                    onChangeValue={(v) => setForm((prev) => ({ ...prev, zone_prev_hour_order_count: v }))}
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1 text-xs font-mono bg-white"
                  />
                </label>
              </div>
            </details>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
              <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.is_festival}
                  onChange={(e) => setForm({ ...form, is_festival: e.target.checked })}
                  className="rounded border-slate-300 text-sky-600"
                />
                Active Festival Surge Window
              </label>
              <span
                className={`text-[10px] font-semibold px-2 py-0.5 rounded border ${formatWeatherSourceBadge(form.weather_source).toneClass}`}
              >
                {formatWeatherSourceBadge(form.weather_source).label}
              </span>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 px-4 bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold rounded-lg shadow-xs flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60"
            >
              <Cpu className="w-4 h-4" />
              {loading ? 'Running Classical ML Inference...' : 'Predict Delivery Time & Explain'}
            </button>
          </form>
        </SectionCard>

        {/* Results & SHAP Panel */}
        <div className="lg:col-span-7 space-y-5">
          {loading ? (
            <SectionCard title="Running Inference">
              <TelemetrySpinner label="Computing prediction and exact TreeSHAP feature contributions..." />
            </SectionCard>
          ) : prediction && explanation ? (
            <>
              <SectionCard
                title="ML Prediction Result"
                badge={<StatusBadge state={prediction.delay_risk_level} />}
                subtitle={`ID: ${prediction.prediction_id} · ${prediction.model_name} (${prediction.model_version}) · Weather: ${prediction.weather_source}`}
              >
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div className="p-4 rounded-xl bg-slate-900 text-white">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">Predicted Duration</div>
                    <div className="text-3xl font-bold font-mono mt-1">
                      {prediction.predicted_delivery_time_min.toFixed(1)}{' '}
                      <span className="text-sm font-normal text-slate-300">min</span>
                    </div>
                  </div>
                  <div className="p-4 rounded-xl bg-slate-50 border border-slate-200">
                    <div className="text-[11px] uppercase tracking-wider text-slate-500">Calibrated P15–P85 Band</div>
                    <div className="text-xl font-bold font-mono text-slate-900 mt-1">
                      {prediction.expected_range_low_min.toFixed(1)} – {prediction.expected_range_high_min.toFixed(1)} min
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5">Calibrated P15–P85 delivery window</div>
                  </div>
                  <div className="p-4 rounded-xl bg-slate-50 border border-slate-200">
                    <div className="text-[11px] uppercase tracking-wider text-slate-500">SLA Status</div>
                    <div className="text-xl font-bold text-slate-900 mt-1 flex items-center gap-2">
                      <Gauge className="w-5 h-5 text-sky-600" />
                      {prediction.is_likely_delayed ? 'Likely Delayed' : 'Within SLA'}
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5">
                      Threshold: {prediction.delay_threshold_min} min · {new Date(prediction.prediction_timestamp).toLocaleTimeString()}
                    </div>
                  </div>
                </div>

                <div className="mt-4 p-3.5 rounded-lg bg-sky-50 border border-sky-200 text-xs text-slate-800 leading-relaxed flex items-start gap-2.5">
                  <Sparkles className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
                  <span>{prediction.summary_explanation}</span>
                </div>

                <details className="mt-3 rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                  <summary className="text-[11px] font-semibold text-slate-700 cursor-pointer select-none">
                    Model Input Feature Summary ({Object.keys(prediction.input_summary || {}).length} predictors)
                  </summary>
                  <div className="mt-2.5 grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px]">
                    {Object.entries(prediction.input_summary || {}).map(([k, v]) => (
                      <div key={k} className="bg-white border border-slate-200 rounded px-2 py-1">
                        <div className="font-mono text-slate-500 truncate">{k}</div>
                        <div className="font-mono font-semibold text-slate-900">{String(v)}</div>
                        <div className="text-[10px] text-slate-400">
                          {prediction.feature_sources?.[k] || 'model_feature'}
                        </div>
                      </div>
                    ))}
                  </div>
                </details>
              </SectionCard>

              <SectionCard
                title="Key ETA Drivers (Minutes vs Baseline)"
                subtitle={`Network expected baseline: ${explanation.base_value_min.toFixed(1)} min`}
              >
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={explanation.contributions.slice(0, 10)} layout="vertical" margin={{ left: 45, right: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis type="category" dataKey="display_name" width={175} tick={{ fontSize: 10 }} />
                      <Tooltip formatter={(v: any) => [`${Number(v) >= 0 ? '+' : ''}${v} min`, 'SHAP Impact']} />
                      <Bar dataKey="contribution_min" radius={[0, 4, 4, 0]}>
                        {explanation.contributions.slice(0, 10).map((entry, idx) => (
                          <Cell
                            key={idx}
                            fill={entry.contribution_min >= 0 ? '#dc2626' : '#059669'}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </SectionCard>
            </>
          ) : (
            <SectionCard title="Prediction & Attribution Output">
              <EmptyStateGraphic
                title="Ready for Delivery Prediction"
                subtitle="Configure city, route distance, kitchen prep time, weather, and traffic on the left, then run classical ML inference to inspect the ETA and SHAP drivers."
              />
            </SectionCard>
          )}
        </div>
      </div>
    </div>
  );
};
