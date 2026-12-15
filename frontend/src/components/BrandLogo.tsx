import React from 'react';

export const DeliverIQMark: React.FC<{ className?: string }> = ({ className = 'w-8 h-8' }) => (
  <svg viewBox="0 0 48 48" fill="none" className={className} aria-label="DeliverIQ AI Emblem">
    <rect x="2" y="2" width="44" height="44" rx="11" fill="#0F172A" stroke="#1E293B" strokeWidth="2" />
    <path
      d="M12 32L21 17L29 25L37 14"
      stroke="#38BDF8"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
    <circle cx="12" cy="32" r="3.2" fill="#F8FAFC" />
    <circle cx="21" cy="17" r="3.2" fill="#0EA5E9" />
    <circle cx="37" cy="14" r="3.8" fill="#10B981" />
    <path d="M12 37.5H36" stroke="#334155" strokeWidth="2" strokeLinecap="round" />
  </svg>
);

export const DeliverIQLogo: React.FC<{ dark?: boolean }> = ({ dark = true }) => (
  <div className="flex items-center gap-2.5 select-none">
    <DeliverIQMark className="w-9 h-9 shrink-0" />
    <div className="leading-tight">
      <div className={`text-sm font-bold tracking-tight ${dark ? 'text-white' : 'text-slate-900'}`}>
        DELIVERIQ <span className="text-sky-400">AI</span>
      </div>
      <div className={`text-[10px] font-medium tracking-wider uppercase ${dark ? 'text-slate-400' : 'text-slate-500'}`}>
        Logistics Intelligence
      </div>
    </div>
  </div>
);

export const TelemetrySpinner: React.FC<{ label?: string }> = ({ label = 'Loading telemetry...' }) => (
  <div className="flex flex-col items-center justify-center py-12 gap-3 text-slate-500">
    <svg className="w-8 h-8 animate-spin text-sky-600" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.2" strokeWidth="2.5" />
      <path d="M12 3a9 9 0 0 1 9 9" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
    <span className="text-xs font-medium tracking-wide">{label}</span>
  </div>
);

export const EmptyStateGraphic: React.FC<{ title: string; subtitle: string }> = ({ title, subtitle }) => (
  <div className="flex flex-col items-center justify-center py-10 px-4 text-center border border-dashed border-slate-200 rounded-xl bg-slate-50/70">
    <svg viewBox="0 0 80 56" className="w-16 h-12 mb-3 text-slate-300" fill="none">
      <rect x="6" y="8" width="68" height="40" rx="6" stroke="currentColor" strokeWidth="2" />
      <path d="M16 36L30 24L42 32L56 18L64 25" stroke="#94A3B8" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="56" cy="18" r="3" fill="#38BDF8" />
    </svg>
    <p className="text-sm font-semibold text-slate-700">{title}</p>
    <p className="text-xs text-slate-500 mt-1 max-w-sm">{subtitle}</p>
  </div>
);
