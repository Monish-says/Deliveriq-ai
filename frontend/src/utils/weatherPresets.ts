export interface WeatherPreset {
  temperature_c: number;
  rainfall_mm: number;
}

/**
 * Deterministic meteorological defaults per manual weather category.
 * Switching to dry weather conditions explicitly resets rainfall_mm to 0.0
 * so stale precipitation values never persist across condition changes.
 */
export const WEATHER_CONDITION_PRESETS: Record<string, WeatherPreset> = {
  Sunny: { temperature_c: 29.0, rainfall_mm: 0.0 },
  Cloudy: { temperature_c: 25.5, rainfall_mm: 0.0 },
  Windy: { temperature_c: 24.0, rainfall_mm: 0.0 },
  Fog: { temperature_c: 19.5, rainfall_mm: 0.0 },
  Sandstorms: { temperature_c: 34.0, rainfall_mm: 0.0 },
  Rainy: { temperature_c: 23.0, rainfall_mm: 4.5 },
  Stormy: { temperature_c: 21.5, rainfall_mm: 12.0 },
};

export function getWeatherPresetForCondition(condition: string): WeatherPreset {
  return WEATHER_CONDITION_PRESETS[condition] ?? { temperature_c: 26.0, rainfall_mm: 0.0 };
}

export function formatWeatherSourceBadge(source: string | undefined): {
  label: string;
  toneClass: string;
} {
  if (source === 'live_api') {
    return {
      label: 'Live Open-Meteo API',
      toneClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    };
  }
  if (source === 'simulated') {
    return {
      label: 'Simulated Fallback Weather',
      toneClass: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    };
  }
  return {
    label: 'Manual Scenario Preset',
    toneClass: 'bg-amber-50 text-amber-800 border-amber-200',
  };
}
