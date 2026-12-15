import React, { useCallback, useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { CheckCircle2, Lightbulb } from 'lucide-react';
import { apiClient } from '../api/client';
import type {
  DelaysAnalyticsResponse,
  ModelAnalyticsResponse,
  OptionsResponse,
  RidersAnalyticsResponse,
  ZonesAnalyticsResponse,
} from '../types/api';
import { ErrorAlert, SectionCard, SkeletonBlock, StatusBadge } from '../components/UiPrimitives';

export const DelayIntelPage: React.FC = () => {
  const [city, setCity] = useState<string>('');
  const [cityZone, setCityZone] = useState<string>('');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');

  const [options, setOptions] = useState<OptionsResponse | null>(null);
  const [delays, setDelays] = useState<DelaysAnalyticsResponse | null>(null);
  const [zonesData, setZonesData] = useState<ZonesAnalyticsResponse | null>(null);
  const [ridersData, setRidersData] = useState<RidersAnalyticsResponse | null>(null);
  const [modelIntel, setModelIntel] = useState<ModelAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const filters = {
      city: city || undefined,
      city_zone: cityZone || undefined,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
    };
    try {
      const [dRes, zRes, rRes, mRes] = await Promise.all([
        apiClient.getDelays(filters),
        apiClient.getZones(filters),
        apiClient.getRiders(filters),
        apiClient.getModelAnalytics().catch(() => null),
      ]);
      setDelays(dRes);
      setZonesData(zRes);
      setRidersData(rRes);
      setModelIntel(mRes);
    } catch (err: any) {
      setError(err.message || 'Failed to load delay intelligence.');
    } finally {
      setLoading(false);
    }
  }, [city, cityZone, startDate, endDate]);

  useEffect(() => {
    apiClient.getOptions().then(setOptions).catch(() => {});
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const availableZones = city ? options?.city_zones[city] || [] : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900 tracking-tight">Delay Intelligence & Operations Analytics</h1>
        <p className="text-xs text-slate-500 mt-1">
          Threshold-gated bottleneck discovery across spatial corridors, congestion levels, and fleet workload.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 bg-white p-4 rounded-xl border border-slate-200 shadow-xs">
        <label className="block">
          <span className="text-[11px] font-medium text-slate-600">Canonical City</span>
          <select
            value={city}
            onChange={(e) => {
              setCity(e.target.value);
              setCityZone('');
            }}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
          >
            <option value="">All Canonical Cities</option>
            {(options?.cities || []).map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="text-[11px] font-medium text-slate-600">Spatial Delivery Zone</span>
          <select
            value={cityZone}
            onChange={(e) => setCityZone(e.target.value)}
            disabled={!city}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 disabled:bg-slate-100"
          >
            <option value="">{city ? 'All Sectors in City' : 'Select City First'}</option>
            {availableZones.map((z) => (
              <option key={z} value={z}>{z}</option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="text-[11px] font-medium text-slate-600">Start Date</span>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
          />
        </label>

        <label className="block">
          <span className="text-[11px] font-medium text-slate-600">End Date</span>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
          />
        </label>

        <div className="flex items-end">
          <button
            type="button"
            onClick={() => {
              setCity('');
              setCityZone('');
              setStartDate('');
              setEndDate('');
            }}
            className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Reset Filters
          </button>
        </div>
      </div>

      {error && <ErrorAlert message={error} onRetry={loadAll} />}

      {loading ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <SkeletonBlock className="h-72" />
          <SkeletonBlock className="h-72" />
        </div>
      ) : delays ? (
        <>
          {/* Evidence-Backed Recommendations */}
          <SectionCard
            title="Evidence-Backed Operational Recommendations"
            subtitle={`Analyzed ${delays.total_orders_analyzed.toLocaleString()} orders against SLA >= ${delays.delay_threshold_min} min (current delay rate: ${delays.overall_delay_rate_pct.toFixed(1)}%)`}
          >
            {delays.recommendations.length === 0 ? (
              <div className="p-4 rounded-xl border border-emerald-200 bg-emerald-50 text-xs text-emerald-800 flex items-center gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>{delays.status_note}</span>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {delays.recommendations.map((rec) => (
                  <div key={rec.id} className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                        <Lightbulb className="w-4 h-4 text-amber-500" />
                        {rec.title}
                      </span>
                      <StatusBadge state={rec.severity} />
                    </div>
                    <p className="text-xs text-slate-600">{rec.finding}</p>
                    <p className="text-xs text-slate-800 font-medium">{rec.recommendation}</p>
                    <div className="pt-1.5 border-t border-slate-200/80 space-y-1 text-[11px] text-slate-500 font-mono">
                      <div>
                        {rec.metric_label}: <span className="font-bold text-slate-900">{rec.metric_value}</span>
                        {rec.comparison_baseline && (
                          <span className="ml-2 text-slate-500">(Baseline: {rec.comparison_baseline})</span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-400">
                        Scope: {rec.affected_zone || rec.affected_city || 'Network'} · {rec.relevant_period}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </SectionCard>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SectionCard title="Delay Rate by Traffic Density" subtitle="Percentage of deliveries exceeding SLA threshold">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={delays.by_traffic}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="delay_pct" name="Delayed (%)" fill="#dc2626" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>

            <SectionCard title="Rider Workload Impact (Active Orders)" subtitle="Duration & delay escalation across concurrent stops">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={delays.by_workload}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="active_orders"
                      tickFormatter={(v) => `${v} ${Number(v) === 1 ? 'order' : 'orders'}`}
                      tick={{ fontSize: 11 }}
                    />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="avg_delivery_min" name="Avg Duration (min)" fill="#0284c7" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>
          </div>

          {modelIntel && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <SectionCard title="Global Model Feature Importance (%)" subtitle={`From ${modelIntel.selected_model}`}>
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={modelIntel.global_feature_importance.slice(0, 10)} layout="vertical" margin={{ left: 30 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis type="category" dataKey="display_name" width={165} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="importance_pct" name="Importance (%)" fill="#0f172a" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </SectionCard>

              <SectionCard title="Feature Sensitivity (MAE Impact)" subtitle="Predictive latency sensitivity across operational factors">
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={modelIntel.permutation_importance.slice(0, 10)} layout="vertical" margin={{ left: 30 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis type="category" dataKey="display_name" width={165} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="mae_increase_min" name="MAE Increase (min)" fill="#4f46e5" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </SectionCard>
            </div>
          )}

          <SectionCard title="High-Prep-Time Restaurants" subtitle="Restaurants with consistently elevated kitchen preparation durations">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-4">Restaurant ID</th>
                    <th className="py-2 pr-4">City Zone</th>
                    <th className="py-2 pr-4">Orders</th>
                    <th className="py-2 pr-4">Avg Est Prep</th>
                    <th className="py-2 pr-4">Avg Actual Prep</th>
                    <th className="py-2 pr-4">Avg Total Delivery</th>
                  </tr>
                </thead>
                <tbody>
                  {delays.slow_restaurants.map((r) => (
                    <tr key={`${r.restaurant_id}-${r.city_zone}`} className="border-b border-slate-100">
                      <td className="py-2 pr-4 font-mono font-medium text-slate-900">{r.restaurant_id}</td>
                      <td className="py-2 pr-4">{r.city_zone}</td>
                      <td className="py-2 pr-4 font-mono">{r.order_count}</td>
                      <td className="py-2 pr-4 font-mono">{r.avg_est_prep_min} min</td>
                      <td className="py-2 pr-4 font-mono">{r.avg_actual_prep_min ?? '—'} min</td>
                      <td className="py-2 pr-4 font-mono font-semibold text-rose-700">{r.avg_delivery_min} min</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </SectionCard>

          {zonesData && ridersData && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <SectionCard
                title="Filtered Zone Delay Profile"
                subtitle="Zone-level delay breakdown under active filters"
              >
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={zonesData.zones.slice(0, 8)} layout="vertical" margin={{ left: 30 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" tick={{ fontSize: 10 }} />
                      <YAxis type="category" dataKey="city_zone" width={145} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="delay_pct" name="Delay Rate (%)" fill="#e11d48" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </SectionCard>

              <SectionCard
                title="Rider Workload & Rating Stratification"
                subtitle="Delivery duration across rider rating tiers"
              >
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={ridersData.by_rating_band}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="rating_band" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="avg_delivery_min" name="Avg Delivery (min)" fill="#0f766e" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </SectionCard>
            </div>
          )}
        </>
      ) : null}
    </div>
  );
};
