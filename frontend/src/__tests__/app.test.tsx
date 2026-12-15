import { describe, expect, it } from 'vitest';
import * as turf from '@turf/turf';
import { apiClient, ApiError, buildAnalyticsQueryString } from '../api/client';
import { formatWeatherSourceBadge, getWeatherPresetForCondition } from '../utils/weatherPresets';
import { clampNumericValue, parseNumericDraft } from '../components/UiPrimitives';
import predictPageSource from '../pages/PredictPage.tsx?raw';
import simulatorPageSource from '../pages/SimulatorPage.tsx?raw';

describe('DeliverIQ AI Frontend Utilities & Geospatial Logic', () => {
  it('computes consistent road line length and slice progress with Turf.js', () => {
    const line = turf.lineString([
      [72.83, 19.12],
      [72.86, 19.12],
      [72.86, 19.15],
    ]);
    const totalKm = turf.length(line, { units: 'kilometers' });
    expect(totalKm).toBeGreaterThan(5.0);

    const half = turf.lineSliceAlong(line, 0, totalKm * 0.5, { units: 'kilometers' });
    expect(half.geometry.coordinates.length).toBeGreaterThanOrEqual(2);
    const halfLen = turf.length(half, { units: 'kilometers' });
    expect(Math.abs(halfLen - totalKm * 0.5)).toBeLessThan(0.05);
  });

  it('exposes typed API client methods, query builder, and ApiError class', () => {
    const err = new ApiError('Service unavailable', 503);
    expect(err.status).toBe(503);
    expect(typeof apiClient.predict).toBe('function');
    expect(typeof apiClient.createSimulation).toBe('function');
    expect(typeof apiClient.getOverview).toBe('function');
    expect(typeof apiClient.getDelays).toBe('function');
    expect(typeof apiClient.getZones).toBe('function');
    expect(typeof apiClient.getRiders).toBe('function');

    const qs = buildAnalyticsQueryString({
      city: 'Kanpur',
      city_zone: 'Kanpur - Central',
      start_date: '2022-10-01',
      end_date: '2022-10-31',
    });
    expect(qs).toBe('?city=Kanpur&city_zone=Kanpur+-+Central&start_date=2022-10-01&end_date=2022-10-31');
    expect(buildAnalyticsQueryString({})).toBe('');
  });

  it('clears stale rainfall when switching manual weather preset from Rainy to Sunny', () => {
    const rainy = getWeatherPresetForCondition('Rainy');
    expect(rainy.rainfall_mm).toBeGreaterThan(0);

    const sunny = getWeatherPresetForCondition('Sunny');
    expect(sunny.rainfall_mm).toBe(0);
    expect(sunny.temperature_c).toBe(29.0);

    const badge = formatWeatherSourceBadge('live_api');
    expect(badge.label).toContain('Open-Meteo');
  });

  it('supports free decimal typing, clearing, and blur clamping via NumericInput helpers', () => {
    expect(parseNumericDraft('')).toBeNull();
    expect(parseNumericDraft('3.')).toBe(3);
    expect(parseNumericDraft('4.85')).toBe(4.85);
    expect(parseNumericDraft('-2.5')).toBe(-2.5);
    expect(clampNumericValue(6.2, 1, 5)).toBe(5);
    expect(clampNumericValue(0.4, 1, 5)).toBe(1);
    expect(clampNumericValue(3.8, 1, 5)).toBe(3.8);
    expect(clampNumericValue(4.7, 1, 6, true)).toBe(5);

    expect(predictPageSource).not.toContain('step="0.5"');
    expect(predictPageSource).not.toContain('|| 4.5');
    expect(simulatorPageSource).not.toContain('|| 10');
    expect(predictPageSource).toContain('NumericInput');
    expect(simulatorPageSource).toContain('NumericInput');
  });
});
