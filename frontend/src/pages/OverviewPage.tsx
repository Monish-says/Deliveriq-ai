import React, { useCallback, useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, Clock, AlertCircle, CheckCircle2, Database, Calendar } from 'lucide-react';
import { apiClient } from '../api/client';
import type { OverviewAnalyticsResponse } from '../types/api';
import { ErrorAlert, KpiCard, SectionCard, SkeletonBlock } from '../components/UiPrimitives';

export const OverviewPage: React.FC = () => {
  const [data, setData] = useState<OverviewAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const loadData = useCallback(async (s?: string, e?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getOverview(s || undefined, e || undefined);
      setData(res);
    } catch (err: any) {
      setError(err.message || 'Failed to load executive overview from PostgreSQL.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleFilter = (e: React.FormEvent) => {
    e.preventDefault();
    loadData(startDate, endDate);
  };

  const clearFilter = () => {
    setStartDate('');
    setEndDate('');
    loadData('', '');
  };

  return (
    <div className="space-y-6">
      {/* Header + Date filter */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Executive Operations Overview</h1>
          <p className="text-xs text-slate-500 mt-1">
            PostgreSQL-backed historical delivery telemetry, SLA performance, and model validation summary.
          </p>
        </div>

        <form onSubmit={handleFilter} className="flex flex-wrap items-center gap-2 bg-white border border-slate-200 rounded-xl px-3 py-2 shadow-xs">
          <Calendar className="w-4 h-4 text-slate-400" />
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="text-xs border border-slate-200 rounded-md px-2 py-1 text-slate-700"
            aria-label="Start date"
          />
          <span className="text-xs text-slate-400">to</span>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="text-xs border border-slate-200 rounded-md px-2 py-1 text-slate-700"
            aria-label="End date"
          />
          <button
            type="submit"
            className="px-3 py-1 bg-slate-900 text-white text-xs font-medium rounded-md hover:bg-slate-800 cursor-pointer"
          >
            Apply
          </button>
          {(startDate || endDate) && (
            <button
              type="button"
              onClick={clearFilter}
              className="px-2 py-1 text-xs text-slate-500 hover:text-slate-800 cursor-pointer"
            >
              Reset
            </button>
          )}
        </form>
      </div>

      {error && <ErrorAlert message={error} onRetry={() => loadData(startDate, endDate)} />}

      {loading ? (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {[...Array(5)].map((_, i) => (
              <SkeletonBlock key={i} className="h-28" />
            ))}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <SkeletonBlock className="h-80" />
            <SkeletonBlock className="h-80" />
          </div>
        </div>
      ) : data ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard
              label="Historical Orders"
              value={data.total_orders.toLocaleString()}
              sublabel={`${data.zone_summary.length > 0 ? '22 cities · 110 spatial zones' : 'Completed order telemetry'}`}
              icon={<Database className="w-4 h-4" />}
            />
            <KpiCard
              label="Avg Delivery Time"
              value={`${data.avg_delivery_time_min.toFixed(1)} min`}
              sublabel={`Median ${data.median_delivery_time_min.toFixed(1)} min · P90 ${data.p90_delivery_time_min.toFixed(1)} min`}
              icon={<Clock className="w-4 h-4" />}
            />
            <KpiCard
              label="Validation MAE"
              value={data.model_validation_mae !== null ? `${data.model_validation_mae.toFixed(2)} min` : 'Pending'}
              sublabel={data.model_name ? `Selected: ${data.model_name}` : 'Run training pipeline'}
              icon={<Activity className="w-4 h-4" />}
              accent="indigo"
            />
            <KpiCard
              label={`Delayed (>= ${data.delay_threshold_min}m)`}
              value={`${data.delayed_orders_pct.toFixed(1)}%`}
              sublabel="SLA breach threshold"
              icon={<AlertCircle className="w-4 h-4" />}
              accent={data.delayed_orders_pct > 25 ? 'rose' : 'amber'}
            />
            <KpiCard
              label="On-Time Delivery"
              value={`${data.on_time_rate_pct.toFixed(1)}%`}
              sublabel={`Completed < ${data.delay_threshold_min} min`}
              icon={<CheckCircle2 className="w-4 h-4" />}
              accent="emerald"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SectionCard
              title="Hourly Order Volume & Mean Delivery Duration"
              subtitle="Peak demand concentration vs SLA latency across 24 hours"
            >
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={data.hourly_trends}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="hour" tickFormatter={(v) => `${v}:00`} tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar yAxisId="left" dataKey="order_count" name="Orders" fill="#cbd5e1" radius={[3, 3, 0, 0]} />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="avg_delivery_min"
                      name="Avg Duration (min)"
                      stroke="#0284c7"
                      strokeWidth={2.5}
                      dot={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>

            <SectionCard
              title="Top Delayed City Zones"
              subtitle="Highest mean delivery duration zones from PostgreSQL"
            >
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.zone_summary.slice(0, 10)} layout="vertical" margin={{ left: 30 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="city_zone" width={150} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="avg_delivery_min" name="Avg Duration (min)" fill="#0f172a" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SectionCard title="Traffic Density Impact" subtitle="Order volume and duration by traffic tier">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.traffic_distribution}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="traffic_level" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="avg_delivery_min" name="Avg Duration (min)" fill="#0284c7" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>

            <SectionCard title="Weather Condition Breakdown" subtitle="Delivery duration impact across weather conditions">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.weather_distribution}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="weather_condition" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="avg_delivery_min" name="Avg Duration (min)" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>
          </div>
        </>
      ) : null}
    </div>
  );
};
