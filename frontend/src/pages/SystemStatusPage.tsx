import React, { useEffect, useState } from 'react';
import { RefreshCw, Server } from 'lucide-react';
import { apiClient } from '../api/client';
import type { IntegrationStatusItem } from '../types/api';
import { ErrorAlert, SectionCard, SkeletonBlock, StatusBadge } from '../components/UiPrimitives';

export const SystemStatusPage: React.FC = () => {
  const [items, setItems] = useState<IntegrationStatusItem[]>([]);
  const [version, setVersion] = useState<{
    app_name: string;
    app_version: string;
    environment: string;
    git_commit_sha: string;
    model_version: string;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [statusRes, verRes] = await Promise.all([
        apiClient.getIntegrationsStatus(),
        apiClient.getVersion(),
      ]);
      setItems(statusRes.items);
      setVersion(verRes);
    } catch (err: any) {
      setError(err.message || 'FastAPI backend unreachable.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">System & External Integration Status</h1>
          <p className="text-xs text-slate-500 mt-1">
            Real-time health checks across backend API, cloud PostgreSQL, ML inference, live weather, road routing, and vector map tiles.
          </p>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Re-check All
        </button>
      </div>

      {error && <ErrorAlert message={error} onRetry={load} />}

      {version && (
        <SectionCard title="Deployment & Build Version" subtitle="Served directly from /version endpoint">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
            <div>
              <div className="text-slate-400">Application</div>
              <div className="font-semibold text-slate-900 mt-0.5">{version.app_name} v{version.app_version}</div>
            </div>
            <div>
              <div className="text-slate-400">Environment</div>
              <div className="font-mono text-slate-900 mt-0.5">{version.environment}</div>
            </div>
            <div>
              <div className="text-slate-400">Git Commit SHA</div>
              <div className="font-mono text-slate-900 mt-0.5">{version.git_commit_sha}</div>
            </div>
            <div>
              <div className="text-slate-400">Model Version</div>
              <div className="font-mono text-sky-700 font-semibold mt-0.5">{version.model_version}</div>
            </div>
          </div>
        </SectionCard>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[...Array(6)].map((_, i) => <SkeletonBlock key={i} className="h-32" />)}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.map((item) => (
            <div key={item.name} className="bg-white border border-slate-200 rounded-xl p-4 shadow-xs space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Server className="w-4 h-4 text-slate-400" />
                  <div>
                    <div className="text-sm font-semibold text-slate-900">{item.name}</div>
                    <div className="text-[11px] text-slate-400">{item.category} · {item.provider}</div>
                  </div>
                </div>
                <StatusBadge state={item.status} />
              </div>
              <p className="text-xs text-slate-600">{item.message}</p>
              <div className="flex items-center justify-between pt-1 text-[11px] text-slate-400 font-mono">
                <span>{item.is_live_data ? 'Live source' : 'Fallback / Local'}</span>
                <span>Checked {new Date(item.last_checked).toLocaleTimeString()}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
