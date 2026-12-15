import React, { useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Database, Layers, MapPin, ShieldCheck, Users } from 'lucide-react';
import { apiClient } from '../api/client';
import type {
  DataIntelligenceResponse,
  OptionsResponse,
  RidersAnalyticsResponse,
  ZonesAnalyticsResponse,
} from '../types/api';
import { ErrorAlert, KpiCard, SectionCard, SkeletonBlock } from '../components/UiPrimitives';

export const DataIntelPage: React.FC = () => {
  const [data, setData] = useState<DataIntelligenceResponse | null>(null);
  const [zonesData, setZonesData] = useState<ZonesAnalyticsResponse | null>(null);
  const [ridersData, setRidersData] = useState<RidersAnalyticsResponse | null>(null);
  const [options, setOptions] = useState<OptionsResponse | null>(null);

  const [city, setCity] = useState('');
  const [cityZone, setCityZone] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const [loading, setLoading] = useState(true);
  const [sliceLoading, setSliceLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadStaticAndInitial = async () => {
    setLoading(true);
    setError(null);
    try {
      const [intel, opts] = await Promise.all([apiClient.getDataIntel(), apiClient.getOptions()]);
      setData(intel);
      setOptions(opts);
    } catch (err: any) {
      setError(err.message || 'Failed to load PostgreSQL data intelligence.');
    } finally {
      setLoading(false);
    }
  };

  const loadFilteredSlices = async () => {
    setSliceLoading(true);
    try {
      const filters = {
        city: city || undefined,
        city_zone: cityZone || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      };
      const [zRes, rRes] = await Promise.all([apiClient.getZones(filters), apiClient.getRiders(filters)]);
      setZonesData(zRes);
      setRidersData(rRes);
    } catch (err: any) {
      setError(err.message || 'Failed to load zone and rider aggregations.');
    } finally {
      setSliceLoading(false);
    }
  };

  useEffect(() => {
    loadStaticAndInitial();
  }, []);

  useEffect(() => {
    loadFilteredSlices();
  }, [city, cityZone, startDate, endDate]);

  const benchmarks = data?.benchmark_results?.comparisons || [];
  const availableZones = city ? options?.city_zones[city] || [] : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900 tracking-tight">Data Intelligence & Fleet Telemetry</h1>
        <p className="text-xs text-slate-500 mt-1">
          Spatial coverage, partition storage, attribute completeness, query benchmarks, and rider performance.
        </p>
      </div>

      {error && <ErrorAlert message={error} onRetry={loadStaticAndInitial} />}

      {loading ? (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[...Array(3)].map((_, i) => <SkeletonBlock key={i} className="h-28" />)}
          </div>
          <SkeletonBlock className="h-72" />
        </div>
      ) : data ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <KpiCard
              label="Total PostgreSQL Records"
              value={data.total_orders.toLocaleString()}
              sublabel="Partitioned monthly range table"
              icon={<Database className="w-4 h-4" />}
            />
            <KpiCard
              label="Active Spatial Coverage"
              value={`${zonesData?.cities.length || 22} Cities`}
              sublabel={`${zonesData?.zones.length || 110} operational delivery zones`}
              icon={<ShieldCheck className="w-4 h-4 text-emerald-600" />}
              accent="emerald"
            />
            <KpiCard
              label="Monthly Partition Slabs"
              value={data.monthly_partitions.length}
              sublabel="Indexed range partitions in PostgreSQL"
              icon={<Layers className="w-4 h-4 text-indigo-600" />}
              accent="indigo"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SectionCard title="Monthly PostgreSQL Range Partitions" subtitle="Row volume across partitioned 2022-02 .. 2023-01 slabs">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.monthly_partitions}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="month_partition" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="order_count" name="Orders" fill="#0f172a" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </SectionCard>

            <SectionCard title="Missing Data & Imputation Summary" subtitle="Preserved natural missingness handled by pipeline">
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-4">Column</th>
                      <th className="py-2 pr-4">Missing Count</th>
                      <th className="py-2 pr-4">Missing (%)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.missing_summary.map((m) => (
                      <tr key={m.column} className="border-b border-slate-100">
                        <td className="py-2 pr-4 font-mono text-slate-900">{m.column}</td>
                        <td className="py-2 pr-4 font-mono">{m.missing_count.toLocaleString()}</td>
                        <td className="py-2 pr-4 font-mono">{m.missing_pct.toFixed(2)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </SectionCard>
          </div>

          <SectionCard
            title="PostgreSQL Query Index Benchmarks"
            subtitle={
              benchmarks.length > 0
                ? `Measured across ${data.benchmark_results.total_rows?.toLocaleString() || data.total_orders.toLocaleString()} partitioned records`
                : 'Index execution benchmarks across historical order partitions'
            }
          >
            {benchmarks.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-4">Benchmark Query</th>
                      <th className="py-2 pr-4">Before (ms)</th>
                      <th className="py-2 pr-4">After (ms)</th>
                      <th className="py-2 pr-4">Speedup</th>
                      <th className="py-2 pr-4">Indexes Selected</th>
                      <th className="py-2 pr-4">Partitions Touched</th>
                    </tr>
                  </thead>
                  <tbody>
                    {benchmarks.map((b) => (
                      <tr key={b.query} className="border-b border-slate-100">
                        <td className="py-2 pr-4 font-mono font-medium text-slate-900">{b.query}</td>
                        <td className="py-2 pr-4 font-mono text-rose-700">{b.before_ms.toFixed(2)} ms</td>
                        <td className="py-2 pr-4 font-mono font-semibold text-emerald-700">{b.after_ms.toFixed(2)} ms</td>
                        <td className="py-2 pr-4 font-mono font-bold">{b.speedup_x}x</td>
                        <td className="py-2 pr-4 font-mono text-[11px]">{b.indexes_selected.join(', ') || 'Seq/Partition'}</td>
                        <td className="py-2 pr-4 font-mono text-[11px]">{b.partitions_touched_after.join(', ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-500">Benchmark JSON not yet generated.</p>
            )}
          </SectionCard>

          <SectionCard
            title="Spatial Zone & Rider Performance Breakdown"
            subtitle="Live zone throughput and fleet workload telemetry"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 mb-5 pb-4 border-b border-slate-200">
              <label className="block">
                <span className="text-[11px] font-medium text-slate-600">Canonical City</span>
                <select
                  value={city}
                  onChange={(e) => {
                    setCity(e.target.value);
                    setCityZone('');
                  }}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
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
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white disabled:bg-slate-100"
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
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                />
              </label>

              <label className="block">
                <span className="text-[11px] font-medium text-slate-600">End Date</span>
                <input
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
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
                  Reset Slice Filters
                </button>
              </div>
            </div>

            {sliceLoading ? (
              <SkeletonBlock className="h-56" />
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div>
                  <div className="flex items-center gap-1.5 mb-2 text-xs font-semibold text-slate-800">
                    <MapPin className="w-3.5 h-3.5 text-sky-600" />
                    Top Spatial Zones by Duration ({zonesData?.zones.length || 0} shown)
                  </div>
                  <div className="overflow-x-auto max-h-72 overflow-y-auto border border-slate-200 rounded-lg">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-slate-50 sticky top-0">
                        <tr className="border-b border-slate-200 text-slate-500">
                          <th className="py-2 px-3">Zone</th>
                          <th className="py-2 px-3">Orders</th>
                          <th className="py-2 px-3">Avg Dist</th>
                          <th className="py-2 px-3">Avg Dur</th>
                          <th className="py-2 px-3">Delay %</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(zonesData?.zones || []).slice(0, 15).map((z) => (
                          <tr key={z.city_zone} className="border-b border-slate-100">
                            <td className="py-1.5 px-3 font-medium text-slate-900">{z.city_zone}</td>
                            <td className="py-1.5 px-3 font-mono">{Number(z.total_orders ?? 0).toLocaleString()}</td>
                            <td className="py-1.5 px-3 font-mono">{z.avg_distance_km} km</td>
                            <td className="py-1.5 px-3 font-mono font-semibold">{z.avg_delivery_min}m</td>
                            <td className="py-1.5 px-3 font-mono text-rose-700">{z.delay_pct}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div>
                  <div className="flex items-center gap-1.5 mb-2 text-xs font-semibold text-slate-800">
                    <Users className="w-3.5 h-3.5 text-indigo-600" />
                    Highest-Duration Riders & Vehicle Tiers ({ridersData?.top_and_strained_riders.length || 0} shown)
                  </div>
                  <div className="overflow-x-auto max-h-72 overflow-y-auto border border-slate-200 rounded-lg">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-slate-50 sticky top-0">
                        <tr className="border-b border-slate-200 text-slate-500">
                          <th className="py-2 px-3">Rider ID</th>
                          <th className="py-2 px-3">Orders</th>
                          <th className="py-2 px-3">Avg Rating</th>
                          <th className="py-2 px-3">Avg Load</th>
                          <th className="py-2 px-3">Avg Dur</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(ridersData?.top_and_strained_riders || []).slice(0, 15).map((r) => (
                          <tr key={r.rider_id} className="border-b border-slate-100">
                            <td className="py-1.5 px-3 font-mono text-slate-900">{r.rider_id}</td>
                            <td className="py-1.5 px-3 font-mono">{Number(r.completed_orders ?? 0).toLocaleString()}</td>
                            <td className="py-1.5 px-3 font-mono">{r.avg_rating ?? '—'}</td>
                            <td className="py-1.5 px-3 font-mono">{r.avg_workload ?? '—'}</td>
                            <td className="py-1.5 px-3 font-mono font-semibold text-indigo-700">{r.avg_delivery_min}m</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}
          </SectionCard>
        </>
      ) : null}
    </div>
  );
};
