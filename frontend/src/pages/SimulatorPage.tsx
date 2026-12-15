import React, { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import * as turf from '@turf/turf';
import {
  Play,
  Pause,
  RotateCcw,
  Navigation,
  CloudRain,
  AlertTriangle,
  Zap,
  Route as RouteIcon,
  PlusCircle,
  Ban,
} from 'lucide-react';
import { apiClient } from '../api/client';
import type { OptionsResponse, RouteResponse, SimulationStateResponse } from '../types/api';
import { getWeatherPresetForCondition } from '../utils/weatherPresets';
import { NumericInput, SectionCard, StatusBadge } from '../components/UiPrimitives';

const MAP_STYLE_URL =
  import.meta.env.VITE_MAP_STYLE_URL || 'https://tiles.openfreemap.org/styles/positron';
const MAP_ATTRIBUTION =
  import.meta.env.VITE_MAP_ATTRIBUTION || '© OpenStreetMap contributors · OpenFreeMap';

const SIM_MIN_PER_REAL_SEC_AT_1X = 0.5;

const FALLBACK_RASTER_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      attribution: '© OpenStreetMap contributors',
    },
  },
  layers: [{ id: 'osm-tiles', type: 'raster', source: 'osm' }],
};

interface InitSimParams {
  city: string;
  zone: string;
  originLat: number;
  originLon: number;
  destLat: number;
  destLon: number;
  restName: string;
  custName: string;
  trafficLevel?: string;
  weatherCond?: string;
  weatherSource?: 'manual' | 'live_api' | 'simulated';
  tempC?: number;
  rainMm?: number;
  prepMin?: number;
  activeOrders?: number;
  isFestival?: boolean;
  speed?: number;
  simSeed?: number;
  silent?: boolean;
}

function buildVehicleElement(): { root: HTMLDivElement; rotor: HTMLDivElement; halo: HTMLSpanElement } {
  const root = document.createElement('div');
  root.className = 'relative w-11 h-11 flex items-center justify-center pointer-events-none select-none';
  root.setAttribute('data-testid', 'animated-delivery-vehicle');

  const halo = document.createElement('span');
  halo.className = 'absolute inset-1 rounded-full bg-sky-400/35';

  const rotor = document.createElement('div');
  rotor.className =
    'relative w-9 h-9 rounded-full bg-slate-950 border-2 border-white shadow-lg flex items-center justify-center transition-transform duration-100 ease-linear';
  rotor.innerHTML = `
    <svg viewBox="0 0 24 24" class="w-5 h-5" fill="none" aria-hidden="true">
      <path d="M12 2.5L16.5 11.5H13.8V19.5C13.8 20.33 13.13 21 12.3 21H11.7C10.87 21 10.2 20.33 10.2 19.5V11.5H7.5L12 2.5Z" fill="#38bdf8"/>
      <rect x="9.6" y="13.5" width="4.8" height="4.8" rx="1" fill="#f8fafc"/>
      <circle cx="12" cy="7.2" r="1.35" fill="#ffffff"/>
    </svg>
  `;

  root.appendChild(halo);
  root.appendChild(rotor);
  return { root, rotor, halo };
}

function buildHazardElement(labelText: string): { root: HTMLDivElement; textEl: HTMLSpanElement } {
  const root = document.createElement('div');
  root.className = 'flex flex-col items-center pointer-events-none select-none';
  root.setAttribute('data-testid', 'map-roadblock-marker');

  const textEl = document.createElement('span');
  textEl.className =
    'mb-1 px-2 py-0.5 rounded bg-rose-700 text-white text-[9px] font-bold tracking-wider shadow-md whitespace-nowrap uppercase border border-rose-200';
  textEl.textContent = labelText;

  const badge = document.createElement('div');
  badge.className = 'relative w-8 h-8 flex items-center justify-center';
  badge.innerHTML = `
    <span class="absolute inset-0 rounded-full bg-rose-500/45 animate-ping"></span>
    <span class="relative w-7 h-7 rounded-full bg-rose-600 border-2 border-white shadow-lg flex items-center justify-center">
      <svg viewBox="0 0 24 24" class="w-4 h-4 text-white" fill="none" stroke="currentColor" stroke-width="2.5">
        <circle cx="12" cy="12" r="9"/>
        <path d="M5.6 5.6L18.4 18.4"/>
      </svg>
    </span>
  `;

  root.appendChild(textEl);
  root.appendChild(badge);
  return { root, textEl };
}

export const SimulatorPage: React.FC<{ notify: (msg: string, tone?: 'info' | 'success' | 'error') => void }> = ({
  notify,
}) => {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const restMarkerRef = useRef<maplibregl.Marker | null>(null);
  const custMarkerRef = useRef<maplibregl.Marker | null>(null);
  const riderMarkerRef = useRef<maplibregl.Marker | null>(null);
  const riderRotorRef = useRef<HTMLDivElement | null>(null);
  const riderHaloRef = useRef<HTMLSpanElement | null>(null);
  const hazardMarkerRef = useRef<maplibregl.Marker | null>(null);
  const hazardLabelRef = useRef<HTMLSpanElement | null>(null);

  const reqSeqRef = useRef(0);
  const lastFittedKeyRef = useRef<string>('');
  const syncLayersRef = useRef<() => void>(() => {});
  const animAnchorRef = useRef<{
    simId: string;
    basePct: number;
    baseTimeMs: number;
    etaMin: number;
    speed: number;
    running: boolean;
    coords: Array<[number, number]>;
  } | null>(null);

  const [options, setOptions] = useState<OptionsResponse | null>(null);
  const [city, setCity] = useState('Mumbai');
  const [zone, setZone] = useState('Mumbai - Central');
  const [originLat, setOriginLat] = useState(19.134);
  const [originLon, setOriginLon] = useState(72.825);
  const [destLat, setDestLat] = useState(19.099);
  const [destLon, setDestLon] = useState(72.859);
  const [restName, setRestName] = useState('Mumbai Central Kitchen Hub');
  const [custName, setCustName] = useState('Mumbai Midtown Dropoff');

  const [trafficLevel, setTrafficLevel] = useState('Medium');
  const [weatherCond, setWeatherCond] = useState('Sunny');
  const [weatherSource, setWeatherSource] = useState<'manual' | 'live_api' | 'simulated'>('manual');
  const [tempC, setTempC] = useState(29.0);
  const [rainMm, setRainMm] = useState(0.0);
  const [prepMin, setPrepMin] = useState(13.0);
  const [activeOrders, setActiveOrders] = useState(1);
  const [isFestival, setIsFestival] = useState(false);
  const [speed, setSpeed] = useState(2.0);
  const [simSeed, setSimSeed] = useState(42);

  const [routeInfo, setRouteInfo] = useState<RouteResponse | null>(null);
  const [sim, setSim] = useState<SimulationStateResponse | null>(null);
  const [scenarios, setScenarios] = useState<SimulationStateResponse[]>([]);
  const [busy, setBusy] = useState(false);
  const [mapReady, setMapReady] = useState(false);

  const initializeSimulationAt = async (params: InitSimParams) => {
    const seq = ++reqSeqRef.current;
    const coordsChanged =
      !sim ||
      Math.abs(sim.origin_lat - params.originLat) > 1e-4 ||
      Math.abs(sim.dest_lat - params.destLat) > 1e-4;
    if (coordsChanged) {
      setSim(null);
      setRouteInfo(null);
      if (mapRef.current) {
        mapRef.current.jumpTo({
          center: [(params.originLon + params.destLon) / 2, (params.originLat + params.destLat) / 2],
          zoom: 12,
        });
      }
    }
    setBusy(true);
    try {
      const rt = await apiClient.computeRoute({
        origin_lat: params.originLat,
        origin_lon: params.originLon,
        dest_lat: params.destLat,
        dest_lon: params.destLon,
      });
      if (seq !== reqSeqRef.current) return;
      setRouteInfo(rt);

      const tLevel = params.trafficLevel ?? trafficLevel;
      const wCond = params.weatherCond ?? weatherCond;
      const wSource = params.weatherSource ?? weatherSource;
      const tC = params.tempC ?? tempC;
      const rMm = params.rainMm ?? rainMm;
      const pMin = params.prepMin ?? prepMin;
      const aOrders = params.activeOrders ?? activeOrders;
      const fest = params.isFestival ?? isFestival;
      const spd = params.speed ?? speed;
      const seed = params.simSeed ?? simSeed;

      const now = new Date();
      const created = await apiClient.createSimulation({
        scenario_name: `${params.city} (${tLevel} / ${wCond})`,
        city: params.city,
        city_zone: params.zone,
        restaurant_name: params.restName,
        customer_name: params.custName,
        origin_lat: params.originLat,
        origin_lon: params.originLon,
        dest_lat: params.destLat,
        dest_lon: params.destLon,
        route_geometry: rt.geometry,
        road_distance_km: rt.road_distance_km,
        playback_speed: spd,
        simulation_seed: seed,
        prediction_input: {
          city: params.city,
          urbanization_category: 'Metropolitan',
          city_zone: params.zone,
          distance_km: rt.road_distance_km,
          estimated_prep_time_min: pMin,
          order_hour: now.getHours(),
          order_day: (now.getDay() + 6) % 7,
          weather_condition: wCond,
          temperature_c: tC,
          rainfall_mm: rMm,
          traffic_level: tLevel,
          rider_rating: 4.6,
          active_rider_orders: aOrders,
          vehicle_type: 'motorcycle',
          vehicle_condition: 1,
          order_type: 'Meal',
          is_festival: fest,
          rider_hist_order_count: 30,
          zone_prev_hour_order_count: 15,
          input_source: 'simulation',
          weather_source: wSource,
        },
      });
      if (seq !== reqSeqRef.current) return;
      setSim(created);

      if (!params.silent) {
        notify(`Route calculated (${rt.road_distance_km.toFixed(2)} km via ${rt.provider.toUpperCase()})`, 'success');
      }
    } catch (err: any) {
      if (seq === reqSeqRef.current) {
        notify(err.message || 'Failed to compute route and initialize simulation', 'error');
      }
    } finally {
      if (seq === reqSeqRef.current) {
        setBusy(false);
      }
    }
  };

  // Initialize MapLibre GL JS once
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      style: MAP_STYLE_URL,
      center: [originLon, originLat],
      zoom: 12,
      attributionControl: false,
    });
    map.addControl(new maplibregl.NavigationControl(), 'top-right');
    map.addControl(new maplibregl.AttributionControl({ customAttribution: MAP_ATTRIBUTION, compact: false }), 'bottom-right');

    let switchedToFallback = false;
    map.on('error', () => {
      if (!switchedToFallback) {
        switchedToFallback = true;
        map.setStyle(FALLBACK_RASTER_STYLE);
      }
    });

    map.on('style.load', () => {
      syncLayersRef.current();
    });

    map.on('load', () => {
      setMapReady(true);
      syncLayersRef.current();
    });

    mapRef.current = map;
    return () => {
      restMarkerRef.current?.remove();
      custMarkerRef.current?.remove();
      riderMarkerRef.current?.remove();
      hazardMarkerRef.current?.remove();
      restMarkerRef.current = null;
      custMarkerRef.current = null;
      riderMarkerRef.current = null;
      hazardMarkerRef.current = null;
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Load options and automatically calculate initial road route on mount
  useEffect(() => {
    apiClient.getOptions().then((opts) => {
      setOptions(opts);
      const defaultCity = opts.cities.includes('Mumbai') ? 'Mumbai' : opts.cities[0] || 'Mumbai';
      const defaultZone = (opts.city_zones[defaultCity] && opts.city_zones[defaultCity][0]) || `${defaultCity} - Central`;
      const locs = opts.demo_locations[defaultCity] || Object.values(opts.demo_locations)[0] || [];
      const r = locs.find((l) => l.kind === 'restaurant') || locs[0];
      const c = locs.find((l) => l.kind === 'customer') || locs[1];
      if (r && c) {
        setCity(defaultCity);
        setZone(defaultZone);
        setOriginLat(r.lat);
        setOriginLon(r.lon);
        setRestName(r.name);
        setDestLat(c.lat);
        setDestLon(c.lon);
        setCustName(c.name);
        void initializeSimulationAt({
          city: defaultCity,
          zone: defaultZone,
          originLat: r.lat,
          originLon: r.lon,
          destLat: c.lat,
          destLon: c.lon,
          restName: r.name,
          custName: c.name,
          silent: true,
        });
      }
    });
  }, []);

  // Subscribe to running simulation via SSE with transparent polling fallback
  useEffect(() => {
    if (!sim || sim.status !== 'running') return;
    let fallbackTimer: number | undefined;
    let source: EventSource | null = null;
    let closed = false;

    const startPolling = () => {
      if (closed || fallbackTimer !== undefined) return;
      fallbackTimer = window.setInterval(async () => {
        try {
          const updated = await apiClient.getSimulation(sim.simulation_id);
          setSim(updated);
        } catch {
          // Ignore transient poll error
        }
      }, 450);
    };

    if (typeof EventSource !== 'undefined') {
      source = new EventSource(`${apiClient.baseUrl}/api/v1/simulations/${sim.simulation_id}/stream`);
      source.onmessage = (evt) => {
        try {
          const updated = JSON.parse(evt.data) as SimulationStateResponse;
          setSim(updated);
          if (updated.status !== 'running') {
            source?.close();
          }
        } catch {
          // Ignore malformed event chunk
        }
      };
      source.onerror = () => {
        source?.close();
        source = null;
        startPolling();
      };
    } else {
      startPolling();
    }

    return () => {
      closed = true;
      source?.close();
      if (fallbackTimer !== undefined) {
        window.clearInterval(fallbackTimer);
      }
    };
  }, [sim?.simulation_id, sim?.status]);

  // Derived disruption & weather visual states
  const hasRainEvent = Boolean(sim?.active_events.some((e) => e.event_type === 'sudden_rainfall'));
  const hasTrafficEvent = Boolean(sim?.active_events.some((e) => e.event_type === 'traffic_congestion'));
  const hasClosureEvent = Boolean(sim?.active_events.some((e) => e.event_type === 'route_disruption'));
  const effectiveWeather = hasRainEvent && sim?.weather_condition ? sim.weather_condition : weatherCond;
  const effectiveTraffic = hasTrafficEvent && sim?.traffic_level ? sim.traffic_level : trafficLevel;
  const isStormActive = effectiveWeather === 'Stormy';
  const isRainActive = !isStormActive && (effectiveWeather === 'Rainy' || rainMm > 0.2 || hasRainEvent);
  const hasRoadDisruption =
    hasClosureEvent || hasTrafficEvent || effectiveTraffic === 'Jam';

  // Synchronize MapLibre layers, vehicle marker, and hazard segment
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const simMatchesCurrent = Boolean(
      sim &&
        Math.abs(sim.origin_lat - originLat) < 1e-4 &&
        Math.abs(sim.origin_lon - originLon) < 1e-4 &&
        Math.abs(sim.dest_lat - destLat) < 1e-4 &&
        Math.abs(sim.dest_lon - destLon) < 1e-4
    );
    const coords: Array<[number, number]> =
      simMatchesCurrent && sim?.route_geometry?.length
        ? sim.route_geometry
        : routeInfo?.geometry?.length
          ? routeInfo.geometry
          : [];

    const syncLayers = () => {
      if (!map.isStyleLoaded()) return;

      const setOrAddLine = (
        sourceId: string,
        layerId: string,
        lineCoords: Array<[number, number]>,
        paint: maplibregl.LineLayerSpecification['paint']
      ) => {
        const geojson: GeoJSON.Feature<GeoJSON.LineString> = {
          type: 'Feature',
          properties: {},
          geometry: { type: 'LineString', coordinates: lineCoords },
        };
        const existing = map.getSource(sourceId) as maplibregl.GeoJSONSource | undefined;
        if (!existing) {
          map.addSource(sourceId, { type: 'geojson', data: geojson });
          map.addLayer({
            id: layerId,
            type: 'line',
            source: sourceId,
            layout: { 'line-join': 'round', 'line-cap': 'round' },
            paint,
          });
        } else {
          existing.setData(geojson);
        }
      };

      setOrAddLine('route-full', 'route-full-line', coords, {
        'line-color': '#64748b',
        'line-width': 4.5,
        'line-opacity': 0.55,
      });

      let traveledCoords: Array<[number, number]> = [];
      if (sim && coords.length >= 2 && sim.progress_pct > 0) {
        try {
          const line = turf.lineString(coords);
          const totalLen = turf.length(line, { units: 'kilometers' });
          const sliced = turf.lineSliceAlong(
            line,
            0,
            Math.max(0.01, (sim.progress_pct / 100) * totalLen),
            { units: 'kilometers' }
          );
          traveledCoords = sliced.geometry.coordinates as Array<[number, number]>;
        } catch {
          traveledCoords = [coords[0], [sim.current_lon, sim.current_lat]];
        }
      }
      setOrAddLine('route-traveled', 'route-traveled-line', traveledCoords, {
        'line-color': '#0284c7',
        'line-width': 5.5,
      });

      let disruptedCoords: Array<[number, number]> = [];
      let hazardPoint: [number, number] | null = null;
      if (hasRoadDisruption && coords.length >= 2) {
        try {
          const line = turf.lineString(coords);
          const totalLen = turf.length(line, { units: 'kilometers' });
          if (totalLen > 0.1) {
            const curKm = ((sim?.progress_pct ?? 0) / 100) * totalLen;
            const startFrac = hasClosureEvent ? 0.44 : 0.36;
            const spanKm = Math.min(totalLen * 0.24, Math.max(0.25, totalLen * 0.22));
            const startKm = Math.min(totalLen * 0.72, Math.max(totalLen * startFrac, curKm + totalLen * 0.06));
            const endKm = Math.min(totalLen * 0.94, startKm + spanKm);
            if (endKm > startKm + 0.04) {
              const sliced = turf.lineSliceAlong(line, startKm, endKm, { units: 'kilometers' });
              disruptedCoords = sliced.geometry.coordinates as Array<[number, number]>;
              const mid = turf.along(line, (startKm + endKm) / 2, { units: 'kilometers' });
              hazardPoint = mid.geometry.coordinates as [number, number];
            }
          }
        } catch {
          disruptedCoords = [];
        }
      }

      setOrAddLine('route-disrupted-glow', 'route-disrupted-glow-line', disruptedCoords, {
        'line-color': '#ef4444',
        'line-width': 13,
        'line-opacity': 0.28,
      });
      setOrAddLine('route-disrupted', 'route-disrupted-line', disruptedCoords, {
        'line-color': '#dc2626',
        'line-width': 5.5,
        'line-dasharray': [1.6, 1.1],
      });

      if (hazardPoint) {
        const hazardText = hasClosureEvent ? 'Road Closure · Detour' : 'Severe Congestion';
        if (!hazardMarkerRef.current) {
          const built = buildHazardElement(hazardText);
          hazardLabelRef.current = built.textEl;
          hazardMarkerRef.current = new maplibregl.Marker({ element: built.root, anchor: 'bottom' })
            .setLngLat(hazardPoint)
            .addTo(map);
        } else {
          if (hazardLabelRef.current) hazardLabelRef.current.textContent = hazardText;
          hazardMarkerRef.current.setLngLat(hazardPoint);
        }
      } else if (hazardMarkerRef.current) {
        hazardMarkerRef.current.remove();
        hazardMarkerRef.current = null;
        hazardLabelRef.current = null;
      }
    };

    syncLayersRef.current = syncLayers;
    if (mapReady) {
      syncLayers();
    }

    // Fit map bounds once per distinct origin/destination route geometry
    const geomSig =
      coords.length >= 2
        ? `${coords.length}:${coords[0][0].toFixed(4)},${coords[0][1].toFixed(4)}:${coords[coords.length - 1][0].toFixed(4)},${coords[coords.length - 1][1].toFixed(4)}`
        : '';
    if (mapReady && geomSig && lastFittedKeyRef.current !== geomSig) {
      lastFittedKeyRef.current = geomSig;
      const bounds = coords.reduce(
        (b, coord) => b.extend(coord),
        new maplibregl.LngLatBounds(coords[0], coords[0])
      );
      map.fitBounds(bounds, {
        padding: { top: 85, left: 95, right: 65, bottom: 60 },
        maxZoom: 14.2,
        duration: 250,
      });
    }

    // Restaurant marker
    const rPos: [number, number] = [sim?.origin_lon ?? originLon, sim?.origin_lat ?? originLat];
    if (!restMarkerRef.current) {
      const el = document.createElement('div');
      el.className =
        'w-7 h-7 rounded-full bg-slate-900 border-2 border-white shadow-md flex items-center justify-center text-[10px] font-bold text-white';
      el.textContent = 'R';
      el.title = restName;
      restMarkerRef.current = new maplibregl.Marker({ element: el }).setLngLat(rPos).addTo(map);
    } else {
      restMarkerRef.current.getElement().title = restName;
      restMarkerRef.current.setLngLat(rPos);
    }

    // Customer marker
    const cPos: [number, number] = [sim?.dest_lon ?? destLon, sim?.dest_lat ?? destLat];
    if (!custMarkerRef.current) {
      const el = document.createElement('div');
      el.className =
        'w-7 h-7 rounded-full bg-emerald-600 border-2 border-white shadow-md flex items-center justify-center text-[10px] font-bold text-white';
      el.textContent = 'C';
      el.title = custName;
      custMarkerRef.current = new maplibregl.Marker({ element: el }).setLngLat(cPos).addTo(map);
    } else {
      custMarkerRef.current.getElement().title = custName;
      custMarkerRef.current.setLngLat(cPos);
    }

    // Animated delivery vehicle marker
    const riderLng = sim ? sim.current_lon : originLon;
    const riderLat = sim ? sim.current_lat : originLat;
    const riderBearing = sim ? sim.current_bearing_deg : 0;
    if (!riderMarkerRef.current) {
      const built = buildVehicleElement();
      riderRotorRef.current = built.rotor;
      riderHaloRef.current = built.halo;
      riderMarkerRef.current = new maplibregl.Marker({ element: built.root, anchor: 'center' })
        .setLngLat([riderLng, riderLat])
        .addTo(map);
    } else {
      riderMarkerRef.current.setLngLat([riderLng, riderLat]);
    }
    if (riderRotorRef.current) {
      riderRotorRef.current.style.transform = `rotate(${riderBearing}deg)`;
    }
    if (riderHaloRef.current) {
      riderHaloRef.current.className =
        sim?.status === 'running'
          ? 'absolute inset-0 rounded-full bg-sky-400/45 animate-ping'
          : 'absolute inset-1 rounded-full bg-sky-400/25';
    }

    animAnchorRef.current = sim
      ? {
          simId: sim.simulation_id,
          basePct: sim.progress_pct,
          baseTimeMs: performance.now(),
          etaMin: sim.scenario_adjusted_eta_min,
          speed: sim.playback_speed,
          running: sim.status === 'running',
          coords,
        }
      : null;
  }, [
    mapReady,
    routeInfo,
    sim,
    originLat,
    originLon,
    destLat,
    destLon,
    restName,
    custName,
    hasRoadDisruption,
    hasClosureEvent,
  ]);

  // Smooth 60fps vehicle interpolation along the actual street polyline during playback
  useEffect(() => {
    if (!mapReady || !sim || sim.status !== 'running') return;
    let rafId = 0;

    const frame = () => {
      const anchor = animAnchorRef.current;
      const map = mapRef.current;
      if (!anchor || !anchor.running || anchor.coords.length < 2 || !map) return;

      const elapsedSec = Math.min(0.6, (performance.now() - anchor.baseTimeMs) / 1000);
      const speedFactor = hasRoadDisruption ? 0.65 : isStormActive ? 0.78 : isRainActive ? 0.88 : 1.0;
      const addedPct =
        ((elapsedSec * SIM_MIN_PER_REAL_SEC_AT_1X * anchor.speed * speedFactor) /
          Math.max(0.1, anchor.etaMin)) *
        100;
      const smoothPct = Math.min(100, Math.max(anchor.basePct, anchor.basePct + addedPct));

      try {
        const line = turf.lineString(anchor.coords);
        const totalLen = turf.length(line, { units: 'kilometers' });
        if (totalLen > 0.01) {
          const distKm = (smoothPct / 100) * totalLen;
          const ptNow = turf.along(line, distKm, { units: 'kilometers' });
          const ptAhead = turf.along(line, Math.min(totalLen, distKm + 0.03), { units: 'kilometers' });
          const ptBehind = turf.along(line, Math.max(0, distKm - 0.03), { units: 'kilometers' });
          const bearingDeg = turf.bearing(ptBehind, ptAhead);
          const pos = ptNow.geometry.coordinates as [number, number];

          riderMarkerRef.current?.setLngLat(pos);
          if (riderRotorRef.current) {
            riderRotorRef.current.style.transform = `rotate(${bearingDeg.toFixed(1)}deg)`;
          }

          if (map.isStyleLoaded() && distKm > 0.01) {
            const traveledSrc = map.getSource('route-traveled') as maplibregl.GeoJSONSource | undefined;
            if (traveledSrc) {
              const sliced = turf.lineSliceAlong(line, 0, distKm, { units: 'kilometers' });
              traveledSrc.setData(sliced);
            }
          }
        }
      } catch {
        // Ignore geometry boundary edge cases during interpolation
      }

      rafId = window.requestAnimationFrame(frame);
    };

    rafId = window.requestAnimationFrame(frame);
    return () => window.cancelAnimationFrame(rafId);
  }, [mapReady, sim?.simulation_id, sim?.status, hasRoadDisruption, isStormActive, isRainActive]);

  const handleSelectCity = (newCity: string) => {
    setCity(newCity);
    const zones = options?.city_zones[newCity] || [`${newCity} - Central`];
    const nextZone = zones[0];
    setZone(nextZone);
    const locs = options?.demo_locations[newCity] || [];
    const r = locs.find((l) => l.kind === 'restaurant');
    const c = locs.find((l) => l.kind === 'customer');
    if (r && c) {
      setOriginLat(r.lat);
      setOriginLon(r.lon);
      setRestName(r.name);
      setDestLat(c.lat);
      setDestLon(c.lon);
      setCustName(c.name);
      void initializeSimulationAt({
        city: newCity,
        zone: nextZone,
        originLat: r.lat,
        originLon: r.lon,
        destLat: c.lat,
        destLon: c.lon,
        restName: r.name,
        custName: c.name,
        silent: true,
      });
    }
  };

  const handleFetchWeatherAndTraffic = async () => {
    setBusy(true);
    try {
      const [wx, tf] = await Promise.all([
        apiClient.lookupWeather(city, originLat, originLon),
        apiClient.lookupTraffic(originLat, originLon, trafficLevel),
      ]);
      setWeatherCond(wx.weather_condition);
      setWeatherSource(wx.is_live_data ? 'live_api' : 'simulated');
      setTempC(wx.temperature_c);
      setRainMm(wx.rainfall_mm);
      setTrafficLevel(tf.traffic_level);
      notify(`Conditions updated (${wx.provider}: ${wx.weather_condition}, ${wx.temperature_c}°C)`, 'info');
      await initializeSimulationAt({
        city,
        zone,
        originLat,
        originLon,
        destLat,
        destLon,
        restName,
        custName,
        weatherCond: wx.weather_condition,
        weatherSource: wx.is_live_data ? 'live_api' : 'simulated',
        tempC: wx.temperature_c,
        rainMm: wx.rainfall_mm,
        trafficLevel: tf.traffic_level,
        silent: true,
      });
    } catch (err: any) {
      notify(err.message || 'Condition lookup failed', 'error');
      setBusy(false);
    }
  };

  const handleCalculateAndInitialize = async () => {
    await initializeSimulationAt({
      city,
      zone,
      originLat,
      originLon,
      destLat,
      destLon,
      restName,
      custName,
    });
  };

  const handleControl = async (action: 'start' | 'pause' | 'resume' | 'reset' | 'set_speed', nextSpeed?: number) => {
    if (!sim) return;
    try {
      const updated = await apiClient.controlSimulation(sim.simulation_id, action, nextSpeed);
      setSim(updated);
      if (action === 'reset') {
        const preset = getWeatherPresetForCondition(weatherCond);
        setRainMm(preset.rainfall_mm);
      }
    } catch (err: any) {
      notify(err.message || 'Simulation control failed', 'error');
    }
  };

  const handleEvent = async (eventType: string, severity: 'moderate' | 'severe') => {
    if (!sim) return;
    try {
      const updated = await apiClient.injectSimulationEvent(sim.simulation_id, eventType, severity);
      setSim(updated);
      if (eventType === 'sudden_rainfall') {
        setWeatherCond(updated.weather_condition);
        setRainMm(updated.weather_condition === 'Stormy' ? 14.2 : 8.4);
      } else if (eventType === 'traffic_congestion') {
        setTrafficLevel(updated.traffic_level);
      }
      notify(`Applied ${eventType.replace('_', ' ')} impact (+${updated.active_events.at(-1)?.impact_min.toFixed(1) ?? '0.0'} min)`, 'info');
    } catch (err: any) {
      notify(err.message || 'Failed to apply operational disruption', 'error');
    }
  };

  const saveScenarioSnapshot = () => {
    if (!sim) return;
    setScenarios((prev) => [sim, ...prev.filter((s) => s.simulation_id !== sim.simulation_id)].slice(0, 5));
    notify('Saved scenario snapshot for comparison', 'success');
  };

  const locsForCity = options?.demo_locations[city] || [];
  const restLocs = locsForCity.filter((l) => l.kind === 'restaurant');
  const custLocs = locsForCity.filter((l) => l.kind === 'customer');

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-bold text-slate-900 tracking-tight">Live Delivery Route Simulator</h1>
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-indigo-600 text-white tracking-wide">
              LIVE DISPATCH
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Street-level road routing, continuous courier animation, weather overlays, and dynamic disruption modeling.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleFetchWeatherAndTraffic}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer disabled:opacity-60"
          >
            <CloudRain className="w-3.5 h-3.5 text-sky-600" />
            Sync Weather
          </button>
          <button
            type="button"
            onClick={handleCalculateAndInitialize}
            disabled={busy}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-60"
          >
            <RouteIcon className="w-3.5 h-3.5" />
            {busy ? 'Computing Route...' : 'Calculate Route & Predict ETA'}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left Controls */}
        <div className="lg:col-span-4 space-y-4">
          <SectionCard title="Scenario Setup" subtitle="Dispatch origin, destination, and operating conditions">
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2.5">
                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">City</span>
                  <select
                    value={city}
                    onChange={(e) => handleSelectCity(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
                  >
                    {(options?.cities || ['Mumbai']).map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Zone</span>
                  <select
                    value={zone}
                    onChange={(e) => {
                      const nextZone = e.target.value;
                      setZone(nextZone);
                      void initializeSimulationAt({
                        city,
                        zone: nextZone,
                        originLat,
                        originLon,
                        destLat,
                        destLon,
                        restName,
                        custName,
                        silent: true,
                      });
                    }}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
                  >
                    {(options?.city_zones[city] || [zone]).map((z) => (
                      <option key={z} value={z}>{z}</option>
                    ))}
                  </select>
                </label>
              </div>

              {restLocs.length > 0 && (
                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Restaurant Pickup</span>
                  <select
                    value={restName}
                    onChange={(e) => {
                      const found = restLocs.find((r) => r.name === e.target.value);
                      if (found) {
                        setRestName(found.name);
                        setOriginLat(found.lat);
                        setOriginLon(found.lon);
                        void initializeSimulationAt({
                          city,
                          zone,
                          originLat: found.lat,
                          originLon: found.lon,
                          destLat,
                          destLon,
                          restName: found.name,
                          custName,
                          silent: true,
                        });
                      }
                    }}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
                  >
                    {restLocs.map((r) => (
                      <option key={r.id} value={r.name}>{r.name}</option>
                    ))}
                  </select>
                </label>
              )}

              {custLocs.length > 0 && (
                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Customer Dropoff</span>
                  <select
                    value={custName}
                    onChange={(e) => {
                      const found = custLocs.find((c) => c.name === e.target.value);
                      if (found) {
                        setCustName(found.name);
                        setDestLat(found.lat);
                        setDestLon(found.lon);
                        void initializeSimulationAt({
                          city,
                          zone,
                          originLat,
                          originLon,
                          destLat: found.lat,
                          destLon: found.lon,
                          restName,
                          custName: found.name,
                          silent: true,
                        });
                      }
                    }}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
                  >
                    {custLocs.map((c) => (
                      <option key={c.id} value={c.name}>{c.name}</option>
                    ))}
                  </select>
                </label>
              )}

              <div className="grid grid-cols-2 gap-2.5">
                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Traffic</span>
                  <select
                    value={trafficLevel}
                    onChange={(e) => setTrafficLevel(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
                  >
                    {['Low', 'Medium', 'High', 'Jam'].map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Weather</span>
                  <select
                    value={weatherCond}
                    onChange={(e) => {
                      const nextCond = e.target.value;
                      const preset = getWeatherPresetForCondition(nextCond);
                      setWeatherCond(nextCond);
                      setTempC(preset.temperature_c);
                      setRainMm(preset.rainfall_mm);
                      setWeatherSource('manual');
                    }}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
                  >
                    {['Sunny', 'Cloudy', 'Rainy', 'Stormy', 'Fog', 'Windy'].map((w) => (
                      <option key={w} value={w}>{w}</option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Est. Prep (min)</span>
                  <NumericInput
                    min={3}
                    max={60}
                    fallback={13}
                    placeholder="3 - 60"
                    value={prepMin}
                    onChangeValue={setPrepMin}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs font-mono"
                  />
                </label>

                <label className="block">
                  <span className="text-[11px] font-medium text-slate-600">Active Orders</span>
                  <NumericInput
                    integer
                    min={1}
                    max={6}
                    fallback={1}
                    placeholder="1 - 6"
                    value={activeOrders}
                    onChangeValue={setActiveOrders}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs font-mono"
                  />
                </label>
              </div>

              <div className="flex items-center justify-between pt-1">
                <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={isFestival}
                    onChange={(e) => setIsFestival(e.target.checked)}
                    className="rounded border-slate-300"
                  />
                  Festival Demand
                </label>
                <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
                  Run Key
                  <NumericInput
                    integer
                    min={1}
                    max={999999}
                    fallback={42}
                    placeholder="42"
                    value={simSeed}
                    onChangeValue={setSimSeed}
                    className="w-16 rounded border border-slate-300 px-1.5 py-0.5 font-mono text-xs"
                  />
                </label>
              </div>
            </div>
          </SectionCard>

          <SectionCard title="Operational Disruptions" subtitle="Apply live weather, traffic, and roadblock events">
            <div className="grid grid-cols-1 gap-2">
              {[
                { type: 'traffic_congestion', label: 'Traffic Congestion Spike', sev: 'moderate' as const },
                { type: 'sudden_rainfall', label: 'Sudden Heavy Rainfall', sev: 'severe' as const },
                { type: 'prep_delay', label: 'Restaurant Prep Delay', sev: 'moderate' as const },
                { type: 'workload_change', label: 'Rider Order Stacking (+1)', sev: 'moderate' as const },
                { type: 'route_disruption', label: 'Road Closure / Detour', sev: 'moderate' as const },
              ].map((ev) => (
                <button
                  key={ev.type}
                  type="button"
                  disabled={!sim}
                  onClick={() => handleEvent(ev.type, ev.sev)}
                  className="flex items-center justify-between px-3 py-2 rounded-lg border border-slate-200 hover:bg-amber-50 hover:border-amber-200 text-xs font-medium text-slate-700 cursor-pointer disabled:opacity-40"
                >
                  <span className="flex items-center gap-2">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                    {ev.label}
                  </span>
                  <Zap className="w-3.5 h-3.5 text-slate-400" />
                </button>
              ))}
            </div>
          </SectionCard>
        </div>

        {/* Map + Playback Telemetry */}
        <div className="lg:col-span-8 space-y-4">
          <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
            {/* Playback Control Bar */}
            <div className="px-4 py-3 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3 bg-slate-50/70">
              <div className="flex items-center gap-2">
                {sim?.status === 'running' ? (
                  <button
                    type="button"
                    onClick={() => handleControl('pause')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 text-white text-xs font-semibold hover:bg-amber-700 cursor-pointer"
                  >
                    <Pause className="w-3.5 h-3.5" />
                    Pause
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={!sim || busy}
                    onClick={() => handleControl(sim?.status === 'paused' ? 'resume' : 'start')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 cursor-pointer disabled:opacity-40"
                  >
                    <Play className="w-3.5 h-3.5" />
                    {sim?.status === 'paused' ? 'Resume' : 'Start Simulation'}
                  </button>
                )}

                <button
                  type="button"
                  disabled={!sim || busy}
                  onClick={() => handleControl('reset')}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer disabled:opacity-40"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  Reset
                </button>

                <div className="flex items-center gap-1 ml-2">
                  {[1, 2, 5, 10].map((spd) => (
                    <button
                      key={spd}
                      type="button"
                      onClick={() => {
                        setSpeed(spd);
                        if (sim) handleControl('set_speed', spd);
                      }}
                      className={`px-2 py-1 rounded text-xs font-mono cursor-pointer ${
                        speed === spd
                          ? 'bg-slate-900 text-white font-semibold'
                          : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      {spd}x
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-2">
                {sim && <StatusBadge state={sim.status} />}
                {sim && (
                  <button
                    type="button"
                    onClick={saveScenarioSnapshot}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-50 border border-indigo-200 text-indigo-700 text-xs font-medium hover:bg-indigo-100 cursor-pointer"
                  >
                    <PlusCircle className="w-3.5 h-3.5" />
                    Compare Scenario
                  </button>
                )}
              </div>
            </div>

            {/* MapLibre Canvas with Animated Weather & Road Disruption Overlays */}
            <div className="relative h-[440px] w-full bg-slate-100 overflow-hidden">
              <div ref={mapContainerRef} className="h-full w-full" />

              {isStormActive && (
                <div
                  className="deliveriq-storm-overlay absolute inset-0 w-full h-full z-[5] pointer-events-none"
                  data-testid="map-weather-overlay"
                  aria-hidden="true"
                />
              )}
              {isRainActive && (
                <div
                  className="deliveriq-rain-overlay absolute inset-0 w-full h-full z-[5] pointer-events-none"
                  data-testid="map-weather-overlay"
                  aria-hidden="true"
                />
              )}

              {/* Map Top-Left Operational Telemetry Pill */}
              <div className="absolute top-3 left-3 z-10 bg-white/95 backdrop-blur border border-slate-200 rounded-lg px-3 py-2 shadow-sm text-xs space-y-1 max-w-xs">
                <div className="flex items-center gap-1.5 font-semibold text-indigo-700">
                  <Navigation className="w-3.5 h-3.5" />
                  ROUTE DISPATCH TRACKING
                </div>
                {busy && !routeInfo && (
                  <div className="text-[11px] text-slate-500">Fetching street-level road geometry...</div>
                )}
                {routeInfo && (
                  <div className="text-[11px] text-slate-600">
                    {routeInfo.is_fallback_geometry ? 'Estimated Corridor' : 'Road Network'} ·{' '}
                    <span className="font-mono font-semibold text-slate-800">
                      {routeInfo.road_distance_km.toFixed(2)} km
                    </span>{' '}
                    ({routeInfo.provider.toUpperCase()})
                  </div>
                )}
                {(isRainActive || isStormActive) && (
                  <div className="inline-flex items-center gap-1 text-[11px] font-semibold text-sky-700 bg-sky-50 border border-sky-200 rounded px-1.5 py-0.5 mr-1">
                    <CloudRain className="w-3 h-3 animate-pulse" />
                    {isStormActive ? 'Heavy Storm Active' : `Rainy · ${rainMm > 0 ? rainMm.toFixed(1) : '6.5'} mm/h`}
                  </div>
                )}
                {hasRoadDisruption && (
                  <div className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-700 bg-rose-50 border border-rose-200 rounded px-1.5 py-0.5">
                    <Ban className="w-3 h-3 animate-pulse" />
                    {hasClosureEvent ? 'Road Closure Detour Active' : 'Heavy Traffic Stretch'}
                  </div>
                )}
              </div>
            </div>

            {/* Telemetry Bar */}
            {sim && (
              <div className="p-4 border-t border-slate-100 bg-white space-y-3">
                <div className="w-full bg-slate-100 rounded-full h-2.5 overflow-hidden">
                  <div
                    className="bg-sky-600 h-2.5 transition-all duration-300"
                    style={{ width: `${sim.progress_pct}%` }}
                  />
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-xs">
                  <div>
                    <div className="text-slate-400 text-[11px]">ML Predicted</div>
                    <div className="font-mono font-bold text-slate-900">{sim.ml_predicted_duration_min.toFixed(1)} min</div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Scenario ETA</div>
                    <div className="font-mono font-bold text-sky-700">{sim.scenario_adjusted_eta_min.toFixed(1)} min</div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Elapsed Time</div>
                    <div className="font-mono font-semibold text-slate-900">{sim.elapsed_sim_min.toFixed(1)} min</div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Remaining ETA</div>
                    <div className="font-mono font-semibold text-slate-900">{sim.remaining_eta_min.toFixed(1)} min</div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Dist. Remaining</div>
                    <div className="font-mono font-semibold text-slate-900">
                      {sim.remaining_distance_km.toFixed(2)} / {sim.total_distance_km.toFixed(2)} km
                    </div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Progress</div>
                    <div className="font-mono font-semibold text-emerald-700">{sim.progress_pct.toFixed(1)}%</div>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Active Events Log & Scenario Comparison */}
          {sim && sim.active_events.length > 0 && (
            <SectionCard title="Operational Event Log" subtitle="Disruptions applied to active dispatch run">
              <div className="space-y-2">
                {sim.active_events.map((ev, i) => (
                  <div key={i} className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-amber-50 border border-amber-200">
                    <span className="text-amber-950">{ev.description}</span>
                    <span className="font-mono font-semibold text-amber-800 shrink-0 ml-3">
                      @ {ev.timestamp_sim_min.toFixed(1)}m (+{ev.impact_min.toFixed(1)}m)
                    </span>
                  </div>
                ))}
              </div>
            </SectionCard>
          )}

          {scenarios.length > 0 && (
            <SectionCard title="Saved Scenario Comparison" subtitle="Side-by-side comparison of dispatch runs">
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-3">Scenario</th>
                      <th className="py-2 pr-3">Distance</th>
                      <th className="py-2 pr-3">ML Baseline</th>
                      <th className="py-2 pr-3">Adjusted ETA</th>
                      <th className="py-2 pr-3">Events</th>
                    </tr>
                  </thead>
                  <tbody>
                    {scenarios.map((s) => (
                      <tr key={s.simulation_id} className="border-b border-slate-100">
                        <td className="py-2 pr-3 font-medium text-slate-900">{s.scenario_name}</td>
                        <td className="py-2 pr-3 font-mono">{s.total_distance_km.toFixed(2)} km</td>
                        <td className="py-2 pr-3 font-mono">{s.ml_predicted_duration_min.toFixed(1)} min</td>
                        <td className="py-2 pr-3 font-mono font-semibold text-sky-700">{s.scenario_adjusted_eta_min.toFixed(1)} min</td>
                        <td className="py-2 pr-3 font-mono">{s.active_events.length}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </SectionCard>
          )}
        </div>
      </div>
    </div>
  );
};
