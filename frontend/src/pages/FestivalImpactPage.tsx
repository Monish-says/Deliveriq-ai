import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Flame } from 'lucide-react';
import { apiClient } from '../api/client';
import type { FestivalsAnalyticsResponse } from '../types/api';
import { ErrorAlert, KpiCard, SectionCard, SkeletonBlock, StatusBadge } from '../components/UiPrimitives';

export const FestivalImpactPage: React.FC = () => {
  const [data, setData] = useState<FestivalsAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiClient.getFestivals());
    } catch (err: any) {
      setError(err.message || 'Failed to load festival analytics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const normalRow = data?.normal_vs_festival.find((r) => r.condition.startsWith('Normal'));
  const festRow = data?.normal_vs_festival.find((r) => r.condition.startsWith('Festival'));
  const shift = data?.model_shift_metrics || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900 tracking-tight">Festival-Season Distribution Shift</h1>
        <p className="text-xs text-slate-500 mt-1">
          Comparison of normal vs festival demand surges, congestion delays, and model ETA stability.
        </p>
      </div>

      {error && <ErrorAlert message={error} onRetry={load} />}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => <SkeletonBlock key={i} className="h-28" />)}
        </div>
      ) : data ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiCard
              label="Normal Mean Duration"
              value={normalRow ? `${normalRow.avg_delivery_min} min` : '—'}
              sublabel={normalRow ? `Delay rate ${normalRow.delay_pct}% · ${normalRow.order_count.toLocaleString()} orders` : ''}
            />
            <KpiCard
              label="Festival Mean Duration"
              value={festRow ? `${festRow.avg_delivery_min} min` : '—'}
              sublabel={festRow ? `Delay rate ${festRow.delay_pct}% · ${festRow.order_count.toLocaleString()} orders` : ''}
              accent="rose"
              icon={<Flame className="w-4 h-4 text-rose-500" />}
            />
            <KpiCard
              label="Normal Condition MAE"
              value={shift.normal_condition_mae !== undefined ? `${Number(shift.normal_condition_mae).toFixed(2)} min` : '—'}
              sublabel="Baseline operating conditions"
              accent="emerald"
            />
            <KpiCard
              label="Festival Shift MAE"
              value={
                shift.simulated_festival_shift_metrics?.mae !== undefined
                  ? `${Number(shift.simulated_festival_shift_metrics.mae).toFixed(2)} min`
                  : '—'
              }
              sublabel={
                shift.mae_delta_simulated_shift !== undefined
                  ? `Surge delta: ${shift.mae_delta_simulated_shift >= 0 ? '+' : ''}${shift.mae_delta_simulated_shift} min`
                  : 'Peak demand scenario'
              }
              accent="indigo"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SectionCard title="Operational Metrics: Normal vs Festival" subtitle="Mean duration, prep duration, and active order load">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.normal_vs_festival}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="condition" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="avg_delivery_min" name="Avg Delivery (min)" fill="#0f172a" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="avg_est_prep_min" name="Avg Est Prep (min)" fill="#0284c7" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="delay_pct" name="Delayed (%)" fill="#dc2626" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>

            <SectionCard title="Zone Sensitivity Under Festival Surge" subtitle="Normal vs festival duration across top impacted zones">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.festival_by_zone.slice(0, 8)}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="city_zone" tick={{ fontSize: 9 }} interval={0} angle={-18} textAnchor="end" height={55} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="normal_avg_min" name="Normal Avg (min)" fill="#64748b" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="festival_avg_min" name="Festival Avg (min)" fill="#e11d48" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>
          </div>

          {shift.error_by_distance_festival && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <SectionCard title="Model MAE by Distance Band (Normal vs Festival)" subtitle="Evaluation error shift across delivery distance tiers">
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-2 pr-3">Distance Band</th>
                        <th className="py-2 pr-3">Festival Count</th>
                        <th className="py-2 pr-3">Festival Avg Min</th>
                        <th className="py-2 pr-3">Festival MAE</th>
                      </tr>
                    </thead>
                    <tbody>
                      {shift.error_by_distance_festival.map((r: any) => (
                        <tr key={r.group} className="border-b border-slate-100">
                          <td className="py-2 pr-3 font-medium">{r.group}</td>
                          <td className="py-2 pr-3 font-mono">{r.count.toLocaleString()}</td>
                          <td className="py-2 pr-3 font-mono">{r.avg_actual_min} min</td>
                          <td className="py-2 pr-3 font-mono font-semibold text-indigo-700">{r.mae} min</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </SectionCard>

              <SectionCard title="Festival Operating Strategies" subtitle="Capacity and routing recommendations derived from peak-season telemetry">
                <div className="space-y-3">
                  {data.recommendations.map((rec) => (
                    <div key={rec.id} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-900">{rec.title}</span>
                        <StatusBadge state={rec.severity} />
                      </div>
                      <p className="text-xs text-slate-600 mt-1">{rec.finding}</p>
                      <p className="text-xs text-slate-900 font-medium mt-1">{rec.recommendation}</p>
                    </div>
                  ))}
                </div>
              </SectionCard>
            </div>
          )}
        </>
      ) : null}
    </div>
  );
};
