import type {
  AnalyticsFilterParams,
  DataIntelligenceResponse,
  DelaysAnalyticsResponse,
  ExplainResponse,
  FestivalsAnalyticsResponse,
  IntegrationStatusItem,
  ModelAnalyticsResponse,
  OptionsResponse,
  OverviewAnalyticsResponse,
  PredictionRequest,
  PredictionResponse,
  RidersAnalyticsResponse,
  RouteResponse,
  SimulationStateResponse,
  TrafficLookupResponse,
  WeatherLookupResponse,
  ZonesAnalyticsResponse,
} from '../types/api';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      detail = res.statusText || detail;
    }
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}

export function buildAnalyticsQueryString(filters?: AnalyticsFilterParams): string {
  if (!filters) return '';
  const q = new URLSearchParams();
  if (filters.city) q.set('city', filters.city);
  if (filters.city_zone) q.set('city_zone', filters.city_zone);
  if (filters.start_date) q.set('start_date', filters.start_date);
  if (filters.end_date) q.set('end_date', filters.end_date);
  const qs = q.toString();
  return qs ? `?${qs}` : '';
}

export const apiClient = {
  baseUrl: API_BASE,
  getHealth: () => apiFetch<{ status: string; timestamp: string; components: Record<string, { status: string; detail: string }> }>('/health'),
  getVersion: () => apiFetch<{ app_name: string; app_version: string; environment: string; git_commit_sha: string; model_version: string }>('/version'),
  getOptions: () => apiFetch<OptionsResponse>('/api/v1/options'),

  predict: (req: PredictionRequest) =>
    apiFetch<PredictionResponse>('/api/v1/predict', { method: 'POST', body: JSON.stringify(req) }),
  explain: (req: PredictionRequest) =>
    apiFetch<ExplainResponse>('/api/v1/explain', { method: 'POST', body: JSON.stringify(req) }),

  getOverview: (startDate?: string, endDate?: string) => {
    const qs = buildAnalyticsQueryString({ start_date: startDate, end_date: endDate });
    return apiFetch<OverviewAnalyticsResponse>(`/api/v1/analytics/overview${qs}`);
  },
  getDelays: (filters?: AnalyticsFilterParams) =>
    apiFetch<DelaysAnalyticsResponse>(`/api/v1/analytics/delays${buildAnalyticsQueryString(filters)}`),
  getZones: (filters?: AnalyticsFilterParams) =>
    apiFetch<ZonesAnalyticsResponse>(`/api/v1/analytics/zones${buildAnalyticsQueryString(filters)}`),
  getRiders: (filters?: AnalyticsFilterParams) =>
    apiFetch<RidersAnalyticsResponse>(`/api/v1/analytics/riders${buildAnalyticsQueryString(filters)}`),
  getFestivals: () => apiFetch<FestivalsAnalyticsResponse>('/api/v1/analytics/festivals'),
  getModelAnalytics: () => apiFetch<ModelAnalyticsResponse>('/api/v1/analytics/model'),
  getDataIntel: () => apiFetch<DataIntelligenceResponse>('/api/v1/analytics/data'),

  getIntegrationsStatus: () =>
    apiFetch<{ items: IntegrationStatusItem[] }>('/api/v1/integrations/status'),
  computeRoute: (payload: { origin_lat: number; origin_lon: number; dest_lat: number; dest_lon: number; profile?: string }) =>
    apiFetch<RouteResponse>('/api/v1/routes', { method: 'POST', body: JSON.stringify(payload) }),
  lookupWeather: (city: string, lat: number, lon: number) =>
    apiFetch<WeatherLookupResponse>(`/api/v1/weather?city=${encodeURIComponent(city)}&lat=${lat}&lon=${lon}`),
  lookupTraffic: (lat: number, lon: number, fallbackLevel: string) =>
    apiFetch<TrafficLookupResponse>(`/api/v1/traffic?lat=${lat}&lon=${lon}&fallback_level=${encodeURIComponent(fallbackLevel)}`),

  createSimulation: (payload: Record<string, any>) =>
    apiFetch<SimulationStateResponse>('/api/v1/simulations', { method: 'POST', body: JSON.stringify(payload) }),
  getSimulation: (simId: string) =>
    apiFetch<SimulationStateResponse>(`/api/v1/simulations/${simId}`),
  controlSimulation: (simId: string, action: string, playbackSpeed?: number) =>
    apiFetch<SimulationStateResponse>(`/api/v1/simulations/${simId}/control`, {
      method: 'POST',
      body: JSON.stringify({ action, playback_speed: playbackSpeed }),
    }),
  injectSimulationEvent: (simId: string, eventType: string, severity: 'moderate' | 'severe', note?: string) =>
    apiFetch<SimulationStateResponse>(`/api/v1/simulations/${simId}/events`, {
      method: 'POST',
      body: JSON.stringify({ event_type: eventType, severity, note }),
    }),
};
