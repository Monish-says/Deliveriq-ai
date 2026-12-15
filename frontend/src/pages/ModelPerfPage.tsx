import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Award } from 'lucide-react';
import { apiClient } from '../api/client';
import type { ModelAnalyticsResponse } from '../types/api';
import { ErrorAlert, SectionCard, SkeletonBlock, StatusBadge } from '../components/UiPrimitives';

export const ModelPerfPage: React.FC = () => {
  const [data, setData] = useState<ModelAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiClient.getModelAnalytics());
    } catch (err: any) {
      setError(err.message || 'Model evaluation metrics unavailable.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900 tracking-tight">Model Performance & Diagnostics</h1>
        <p className="text-xs text-slate-500 mt-1">
          Out-of-time regression benchmark across baseline and gradient-boosted ETA models.
        </p>
      </div>

      {error && <ErrorAlert message={error} onRetry={load} />}

      {loading ? (
        <div className="space-y-4">
          <SkeletonBlock className="h-44" />
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <SkeletonBlock className="h-72" />
            <SkeletonBlock className="h-72" />
          </div>
        </div>
      ) : data ? (
        <>
          <SectionCard
            title="Candidate Model Comparison (Out-of-Time Evaluation)"
            subtitle={`Selected production model: ${data.selected_model} (${data.model_version})`}
            badge={<StatusBadge state="Connected" />}
          >
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2.5 pr-4">Model</th>
                    <th className="py-2.5 pr-4">Val MAE (Primary)</th>
                    <th className="py-2.5 pr-4">RMSE</th>
                    <th className="py-2.5 pr-4">R²</th>
                    <th className="py-2.5 pr-4">Median AE</th>
                    <th className="py-2.5 pr-4">Within ±5m</th>
                    <th className="py-2.5 pr-4">Within ±10m</th>
                    <th className="py-2.5 pr-4">Train Time</th>
                  </tr>
                </thead>
                <tbody>
                  {data.model_comparison.map((row) => {
                    const isWinner = row.model === data.selected_model;
                    return (
                      <tr key={row.model} className={`border-b border-slate-100 ${isWinner ? 'bg-sky-50/70' : ''}`}>
                        <td className="py-2.5 pr-4 font-semibold text-slate-900 flex items-center gap-1.5">
                          {isWinner && <Award className="w-3.5 h-3.5 text-sky-600" />}
                          {row.model}
                        </td>
                        <td className="py-2.5 pr-4 font-mono font-bold text-slate-900">{row.mae.toFixed(3)} min</td>
                        <td className="py-2.5 pr-4 font-mono">{row.rmse.toFixed(3)} min</td>
                        <td className="py-2.5 pr-4 font-mono">{row.r2.toFixed(4)}</td>
                        <td className="py-2.5 pr-4 font-mono">{row.medae.toFixed(3)} min</td>
                        <td className="py-2.5 pr-4 font-mono">{row.within_5_min_pct.toFixed(1)}%</td>
                        <td className="py-2.5 pr-4 font-mono">{row.within_10_min_pct.toFixed(1)}%</td>
                        <td className="py-2.5 pr-4 font-mono text-slate-500">{row.train_seconds}s</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </SectionCard>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SectionCard title="Actual vs Predicted Duration" subtitle="Sampled out-of-time evaluation deliveries">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 10, right: 15, bottom: 10, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" dataKey="actual_min" name="Actual (min)" unit="m" tick={{ fontSize: 11 }} />
                    <YAxis type="number" dataKey="predicted_min" name="Predicted (min)" unit="m" tick={{ fontSize: 11 }} />
                    <Tooltip cursor={{ strokeDasharray: '3 3' }} />
                    <Scatter data={data.actual_vs_predicted_sample} fill="#0284c7" fillOpacity={0.65} />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>

            <SectionCard title="Validation Residual Distribution (Actual − Predicted)" subtitle="Error concentration around zero residual">
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.residual_histogram}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="bin_mid" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Orders" fill="#0f172a" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <SectionCard title="Error by Traffic Tier" subtitle="Validation MAE across congestion levels">
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.error_by_traffic}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="group" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="mae" name="MAE (min)" fill="#0284c7" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>

            <SectionCard title="Error by Weather" subtitle="Validation MAE across meteorological regimes">
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.error_by_weather}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="group" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="mae" name="MAE (min)" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>

            <SectionCard title="Top High-Error Zones" subtitle="Highest validation MAE city zones">
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.error_by_zone.slice(0, 7)} layout="vertical" margin={{ left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" tick={{ fontSize: 10 }} />
                    <YAxis type="category" dataKey="group" width={135} tick={{ fontSize: 9 }} />
                    <Tooltip />
                    <Bar dataKey="mae" name="MAE (min)" fill="#4f46e5" radius={[0, 4, 4, 0]} />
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
