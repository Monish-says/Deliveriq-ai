import React, { useState } from 'react';
import {
  LayoutDashboard,
  Cpu,
  MapPin,
  AlertOctagon,
  Flame,
  BarChart3,
  Database,
  Activity,
  Menu,
  X,
} from 'lucide-react';
import { DeliverIQLogo } from './components/BrandLogo';
import { ToastContainer } from './components/UiPrimitives';
import { OverviewPage } from './pages/OverviewPage';
import { PredictPage } from './pages/PredictPage';
import { SimulatorPage } from './pages/SimulatorPage';
import { DelayIntelPage } from './pages/DelayIntelPage';
import { FestivalImpactPage } from './pages/FestivalImpactPage';
import { ModelPerfPage } from './pages/ModelPerfPage';
import { DataIntelPage } from './pages/DataIntelPage';
import { SystemStatusPage } from './pages/SystemStatusPage';

type TabId =
  | 'overview'
  | 'predict'
  | 'simulator'
  | 'delays'
  | 'festivals'
  | 'model'
  | 'data'
  | 'status';

const NAV_ITEMS: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'overview', label: 'Executive Overview', icon: LayoutDashboard },
  { id: 'predict', label: 'Delivery Prediction', icon: Cpu },
  { id: 'simulator', label: 'Live Simulator', icon: MapPin },
  { id: 'delays', label: 'Delay Intelligence', icon: AlertOctagon },
  { id: 'festivals', label: 'Festival Impact', icon: Flame },
  { id: 'model', label: 'Model Performance', icon: BarChart3 },
  { id: 'data', label: 'Data Intelligence', icon: Database },
  { id: 'status', label: 'System Status', icon: Activity },
];

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabId>('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [toasts, setToasts] = useState<Array<{ id: number; title: string; tone: 'info' | 'success' | 'error' }>>([]);

  const notify = (title: string, tone: 'info' | 'success' | 'error' = 'info') => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev.slice(-3), { id, title, tone }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  };

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-64 lg:flex-col bg-slate-950 text-slate-200 border-r border-slate-800 shrink-0">
        <div className="p-5 border-b border-slate-800">
          <DeliverIQLogo dark />
        </div>
        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
                  active
                    ? 'bg-sky-600 text-white shadow-xs'
                    : 'text-slate-400 hover:text-white hover:bg-slate-900'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="p-4 border-t border-slate-800 text-[11px] text-slate-400">
          <div className="font-semibold text-slate-300">Predict Better. Deliver Smarter.</div>
          <div className="mt-0.5">Enterprise Delivery Intelligence</div>
        </div>
      </aside>

      {/* Mobile Header + Drawer */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="lg:hidden bg-slate-950 text-white px-4 py-3 flex items-center justify-between border-b border-slate-800">
          <DeliverIQLogo dark />
          <button
            onClick={() => setMobileMenuOpen((v) => !v)}
            className="p-1.5 rounded-lg bg-slate-900 text-slate-200"
            aria-label="Toggle navigation"
          >
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </header>

        {mobileMenuOpen && (
          <div className="lg:hidden bg-slate-900 border-b border-slate-800 px-3 py-2 space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => {
                    setActiveTab(item.id);
                    setMobileMenuOpen(false);
                  }}
                  className={`w-full flex items-center gap-3 px-3 py-2 rounded-lg text-xs font-medium ${
                    active ? 'bg-sky-600 text-white' : 'text-slate-300'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        )}

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1440px] w-full mx-auto">
          {activeTab === 'overview' && <OverviewPage />}
          {activeTab === 'predict' && <PredictPage notify={notify} />}
          {activeTab === 'simulator' && <SimulatorPage notify={notify} />}
          {activeTab === 'delays' && <DelayIntelPage />}
          {activeTab === 'festivals' && <FestivalImpactPage />}
          {activeTab === 'model' && <ModelPerfPage />}
          {activeTab === 'data' && <DataIntelPage />}
          {activeTab === 'status' && <SystemStatusPage />}
        </main>
      </div>

      <ToastContainer toasts={toasts} onDismiss={(id) => setToasts((p) => p.filter((t) => t.id !== id))} />
    </div>
  );
};

export default App;
