import React, { useEffect, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import type { IntegrationState } from '../types/api';

export function parseNumericDraft(raw: string, integer = false): number | null {
  const trimmed = raw.trim();
  if (!trimmed || trimmed === '-' || trimmed === '.' || trimmed === '-.') {
    return null;
  }
  const parsed = integer ? parseInt(trimmed, 10) : Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

export function clampNumericValue(val: number, min?: number, max?: number, integer = false): number {
  let next = integer ? Math.round(val) : val;
  if (min !== undefined && next < min) next = min;
  if (max !== undefined && next > max) next = max;
  return next;
}

export const NumericInput: React.FC<{
  value: number;
  onChangeValue: (next: number) => void;
  fallback: number;
  min?: number;
  max?: number;
  integer?: boolean;
  placeholder?: string;
  className?: string;
  disabled?: boolean;
  ariaLabel?: string;
}> = ({
  value,
  onChangeValue,
  fallback,
  min,
  max,
  integer = false,
  placeholder,
  className = '',
  disabled = false,
  ariaLabel,
}) => {
  const [focused, setFocused] = useState(false);
  const [draft, setDraft] = useState<string>(() => (Number.isFinite(value) ? String(value) : ''));

  useEffect(() => {
    if (!focused) {
      setDraft(Number.isFinite(value) ? String(value) : '');
    }
  }, [value, focused]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const raw = e.target.value;
    const allowNegative = min === undefined || min < 0;
    const pattern = integer
      ? allowNegative
        ? /^-?\d*$/
        : /^\d*$/
      : allowNegative
        ? /^-?\d*\.?\d*$/
        : /^\d*\.?\d*$/;

    if (!pattern.test(raw)) return;
    setDraft(raw);
    const parsed = parseNumericDraft(raw, integer);
    if (parsed !== null) {
      onChangeValue(parsed);
    }
  };

  const handleBlur = () => {
    setFocused(false);
    const parsed = parseNumericDraft(draft, integer);
    const next = clampNumericValue(parsed !== null ? parsed : fallback, min, max, integer);
    setDraft(String(next));
    onChangeValue(next);
  };

  return (
    <input
      type="text"
      inputMode={integer ? 'numeric' : 'decimal'}
      value={draft}
      placeholder={placeholder ?? String(fallback)}
      disabled={disabled}
      aria-label={ariaLabel}
      onFocus={() => setFocused(true)}
      onChange={handleChange}
      onBlur={handleBlur}
      className={className}
    />
  );
};

export const KpiCard: React.FC<{
  label: string;
  value: string | number;
  sublabel?: string;
  icon?: React.ReactNode;
  accent?: 'default' | 'emerald' | 'amber' | 'rose' | 'indigo';
}> = ({ label, value, sublabel, icon, accent = 'default' }) => {
  const accentRing = {
    default: 'border-slate-200',
    emerald: 'border-emerald-200 bg-emerald-50/30',
    amber: 'border-amber-200 bg-amber-50/30',
    rose: 'border-rose-200 bg-rose-50/30',
    indigo: 'border-indigo-200 bg-indigo-50/30',
  }[accent];

  return (
    <div className={`bg-white border rounded-xl p-4 shadow-xs transition-colors ${accentRing}`}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">{label}</span>
        {icon && <div className="text-slate-400">{icon}</div>}
      </div>
      <div className="mt-2 text-2xl font-bold tracking-tight text-slate-900 font-mono">{value}</div>
      {sublabel && <div className="mt-1 text-xs text-slate-500">{sublabel}</div>}
    </div>
  );
};

export const SectionCard: React.FC<{
  title: string;
  subtitle?: string;
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}> = ({ title, subtitle, badge, actions, children, className = '' }) => (
  <section className={`bg-white border border-slate-200 rounded-xl shadow-xs ${className}`}>
    <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
      <div>
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          {badge}
        </div>
        {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
    <div className="p-5">{children}</div>
  </section>
);

export const StatusBadge: React.FC<{ state: IntegrationState | string }> = ({ state }) => {
  const styles: Record<string, string> = {
    Connected: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    Degraded: 'bg-amber-50 text-amber-700 border-amber-200',
    Disconnected: 'bg-rose-50 text-rose-700 border-rose-200',
    Simulated: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    Unavailable: 'bg-slate-100 text-slate-600 border-slate-200',
    low: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    moderate: 'bg-amber-50 text-amber-700 border-amber-200',
    high: 'bg-rose-50 text-rose-700 border-rose-200',
  };
  const cls = styles[state] || 'bg-slate-100 text-slate-700 border-slate-200';
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}`}>
      <span
        className={`w-1.5 h-1.5 rounded-full ${
          state === 'Connected' || state === 'low'
            ? 'bg-emerald-500'
            : state === 'Degraded' || state === 'moderate'
              ? 'bg-amber-500'
              : state === 'Simulated'
                ? 'bg-indigo-500'
                : state === 'Disconnected' || state === 'high'
                  ? 'bg-rose-500'
                  : 'bg-slate-400'
        }`}
      />
      {state}
    </span>
  );
};

export const SkeletonBlock: React.FC<{ className?: string }> = ({ className = 'h-32 w-full' }) => (
  <div className={`animate-pulse bg-slate-200/70 rounded-xl ${className}`} />
);

export const ErrorAlert: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="bg-rose-50 border border-rose-200 rounded-xl p-4 flex items-start justify-between gap-4">
    <div className="flex items-start gap-3">
      <AlertTriangle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
      <div>
        <h3 className="text-sm font-semibold text-rose-900">Data Unavailable</h3>
        <p className="text-xs text-rose-700 mt-1">{message}</p>
      </div>
    </div>
    {onRetry && (
      <button
        onClick={onRetry}
        className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg bg-white border border-rose-200 text-rose-700 hover:bg-rose-100 cursor-pointer"
      >
        <RefreshCw className="w-3.5 h-3.5" />
        Retry
      </button>
    )}
  </div>
);

export const ToastContainer: React.FC<{
  toasts: Array<{ id: number; title: string; tone: 'info' | 'success' | 'error' }>;
  onDismiss: (id: number) => void;
}> = ({ toasts, onDismiss }) => {
  if (toasts.length === 0) return null;
  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm">
      {toasts.map((t) => (
        <div
          key={t.id}
          onClick={() => onDismiss(t.id)}
          className={`px-4 py-2.5 rounded-lg shadow-lg border text-xs font-medium cursor-pointer transition-all ${
            t.tone === 'error'
              ? 'bg-rose-900 text-white border-rose-700'
              : t.tone === 'success'
                ? 'bg-emerald-900 text-white border-emerald-700'
                : 'bg-slate-900 text-white border-slate-700'
          }`}
        >
          {t.title}
        </div>
      ))}
    </div>
  );
};
