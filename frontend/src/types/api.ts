export type IntegrationState = 'Connected' | 'Degraded' | 'Disconnected' | 'Simulated' | 'Unavailable';

export interface FeatureContribution {
  feature: string;
  display_name: string;
  value: string;
  contribution_min: number;
  direction: 'increases_delay' | 'reduces_delay' | 'neutral';
}

export interface PredictionRequest {
  city: string;
  urbanization_category?: string;
  city_zone: string;
  distance_km: number;
  estimated_prep_time_min: number;
  order_hour: number;
  order_day: number;
  is_weekend?: boolean;
  weather_condition: string;
  temperature_c: number;
  rainfall_mm: number;
  traffic_level: string;
  rider_rating: number;
  active_rider_orders: number;
  vehicle_type: string;
  vehicle_condition: number;
  order_type: string;
  is_festival: boolean;
  rider_hist_avg_20?: number | null;
  rider_hist_order_count: number;
  zone_prev_hour_avg_delivery?: number | null;
  zone_prev_hour_order_count: number;
  input_source: string;
  weather_source?: string;
}

export interface PredictionResponse {
  prediction_id: string;
  predicted_delivery_time_min: number;
  expected_range_low_min: number;
  expected_range_high_min: number;
  delay_risk_level: 'low' | 'moderate' | 'high';
  is_likely_delayed: boolean;
  delay_threshold_min: number;
  model_name: string;
  model_version: string;
  prediction_timestamp: string;
  input_source: string;
  weather_source: string;
  input_summary: Record<string, any>;
  feature_sources: Record<string, string>;
  top_factors: FeatureContribution[];
  summary_explanation: string;
}

export interface ExplainResponse {
  predicted_delivery_time_min: number;
  base_value_min: number;
  model_name: string;
  model_version: string;
  method: string;
  contributions: FeatureContribution[];
  summary_explanation: string;
}

export interface DemoLocation {
  id: string;
  name: string;
  kind: 'restaurant' | 'customer';
  city: string;
  city_zone: string;
  lat: number;
  lon: number;
  is_synthetic_demo: boolean;
}

export interface OptionsResponse {
  cities: string[];
  city_zones: Record<string, string[]>;
  urbanization_categories: string[];
  weather_conditions: string[];
  traffic_levels: string[];
  vehicle_types: string[];
  order_types: string[];
  demo_locations: Record<string, DemoLocation[]>;
  zone_baselines: Record<string, number>;
}

export interface OperationalRecommendation {
  id: string;
  category: string;
  severity: string;
  title: string;
  finding: string;
  recommendation: string;
  metric_label: string;
  metric_value: string;
  affected_city?: string | null;
  affected_zone?: string | null;
  comparison_baseline?: string | null;
  relevant_period?: string;
  source_query?: string;
  generated_timestamp?: string | null;
}

export interface AnalyticsFilterParams {
  city?: string;
  city_zone?: string;
  start_date?: string;
  end_date?: string;
}

export interface OverviewAnalyticsResponse {
  total_orders: number;
  public_orders: number;
  synthetic_orders: number;
  avg_delivery_time_min: number;
  median_delivery_time_min: number;
  p90_delivery_time_min: number;
  delayed_orders_pct: number;
  on_time_rate_pct: number;
  delay_threshold_min: number;
  model_validation_mae: number | null;
  model_name: string | null;
  hourly_trends: Array<{ hour: number; order_count: number; avg_delivery_min: number; delay_pct: number }>;
  zone_summary: Array<{ city: string; city_zone: string; order_count: number; avg_delivery_min: number; delay_pct: number }>;
  traffic_distribution: Array<{ traffic_level: string; order_count: number; avg_delivery_min: number }>;
  weather_distribution: Array<{ weather_condition: string; order_count: number; avg_delivery_min: number }>;
  data_note: string;
}

export interface DelaysAnalyticsResponse {
  delay_threshold_min: number;
  overall_delay_rate_pct: number;
  total_orders_analyzed: number;
  applied_filters: Record<string, string | null>;
  status_note: string;
  by_traffic: Array<{ label: string; count: number; avg_delivery_min: number; delay_pct: number }>;
  by_weather: Array<{ label: string; count: number; avg_delivery_min: number; delay_pct: number }>;
  by_peak_hour: Array<{ label: string; count: number; avg_delivery_min: number; delay_pct: number }>;
  by_workload: Array<{ active_orders: number; count: number; avg_delivery_min: number; delay_pct: number }>;
  slow_restaurants: Array<{
    restaurant_id: string;
    city: string;
    city_zone: string;
    order_count: number;
    avg_est_prep_min: number;
    avg_actual_prep_min: number | null;
    avg_delivery_min: number;
  }>;
  recommendations: OperationalRecommendation[];
}

export interface ZonesAnalyticsResponse {
  zones: Array<{
    city: string;
    city_zone: string;
    zone_sector?: string;
    total_orders: number;
    avg_distance_km: number;
    avg_est_prep_min: number;
    avg_delivery_min: number;
    delay_pct: number;
  }>;
  cities: Array<{
    city: string;
    total_orders: number;
    avg_distance_km: number;
    avg_delivery_min: number;
    delay_pct: number;
  }>;
}

export interface RidersAnalyticsResponse {
  by_active_orders: Array<{ active_orders: number; order_count: number; avg_delivery_min: number; delay_pct: number }>;
  by_rating_band: Array<{ rating_band: string; order_count: number; avg_delivery_min: number }>;
  by_vehicle_type: Array<{ vehicle_type: string; order_count: number; avg_delivery_min: number }>;
  top_and_strained_riders: Array<{
    rider_id: string;
    city: string;
    completed_orders: number;
    avg_delivery_min: number;
    avg_rating: number | null;
    avg_workload: number;
  }>;
}

export interface FestivalsAnalyticsResponse {
  normal_vs_festival: Array<{
    condition: string;
    order_count: number;
    avg_delivery_min: number;
    std_delivery_min: number;
    avg_est_prep_min: number;
    avg_active_orders: number;
    high_jam_traffic_pct: number;
    delay_pct: number;
  }>;
  festival_by_traffic: Array<{ traffic_level: string; is_festival: boolean; order_count: number; avg_delivery_min: number }>;
  festival_by_zone: Array<{ city_zone: string; normal_avg_min: number; festival_avg_min: number; festival_orders: number }>;
  model_shift_metrics: Record<string, any>;
  recommendations: OperationalRecommendation[];
  methodology_note: string;
}

export interface ModelAnalyticsResponse {
  selected_model: string;
  model_version: string;
  split_summary: Record<string, any>;
  evaluation_provenance: Record<string, any>;
  public_zomato_chronological_check: Record<string, any>;
  model_comparison: Array<{
    model: string;
    train_seconds: number;
    mae: number;
    rmse: number;
    r2: number;
    medae: number;
    within_5_min_pct: number;
    within_10_min_pct: number;
  }>;
  global_feature_importance: Array<{ feature: string; display_name: string; importance_pct: number }>;
  permutation_importance: Array<{ feature: string; display_name: string; mae_increase_min: number; std_min: number }>;
  error_by_zone: Array<{ group: string; count: number; avg_actual_min: number; avg_predicted_min: number; mae: number; rmse: number }>;
  error_by_traffic: Array<{ group: string; count: number; avg_actual_min: number; avg_predicted_min: number; mae: number; rmse: number }>;
  error_by_weather: Array<{ group: string; count: number; avg_actual_min: number; avg_predicted_min: number; mae: number; rmse: number }>;
  residual_histogram: Array<{ bin_label: string; bin_mid: number; count: number }>;
  actual_vs_predicted_sample: Array<{ order_id: string; actual_min: number; predicted_min: number; traffic_level: string; is_festival: boolean }>;
}

export interface DataIntelligenceResponse {
  total_orders: number;
  public_orders: number;
  synthetic_orders: number;
  date_range_start: string | null;
  date_range_end: string | null;
  missing_summary: Array<{ column: string; missing_count: number; missing_pct: number }>;
  source_breakdown: Array<{ data_source: string; is_synthetic: boolean; order_count: number; earliest_order: string; latest_order: string }>;
  monthly_partitions: Array<{ month_partition: string; order_count: number; avg_delivery_min: number }>;
  benchmark_results: {
    total_rows?: number;
    comparisons?: Array<{
      query: string;
      before_ms: number;
      after_ms: number;
      speedup_x: number;
      before_nodes: string[];
      after_nodes: string[];
      indexes_selected: string[];
      partitions_touched_after: string[];
    }>;
  };
}

export interface IntegrationStatusItem {
  name: string;
  category: string;
  status: IntegrationState;
  provider: string;
  message: string;
  is_live_data: boolean;
  last_checked: string;
  requires_api_key: boolean;
  api_key_configured: boolean;
}

export interface RouteResponse {
  geometry: Array<[number, number]>;
  road_distance_km: number;
  straight_line_distance_km: number;
  estimated_route_duration_min: number;
  profile: string;
  provider: string;
  is_fallback_geometry: boolean;
  note: string;
  retrieved_at: string;
}

export interface WeatherLookupResponse {
  city: string;
  lat: number;
  lon: number;
  weather_condition: string;
  weather_code: number | null;
  temperature_c: number;
  rainfall_mm: number;
  precipitation_mm: number;
  wind_speed_kmh: number;
  provider: string;
  is_live_data: boolean;
  retrieved_at: string;
  note: string;
}

export interface TrafficLookupResponse {
  lat: number;
  lon: number;
  traffic_level: string;
  current_speed_kmh: number | null;
  free_flow_speed_kmh: number | null;
  relative_congestion: number | null;
  road_segment: string | null;
  provider: string;
  is_live_data: boolean;
  retrieved_at: string;
  note: string;
}

export interface SimulationEventLog {
  timestamp_sim_min: number;
  event_type: string;
  severity: string;
  impact_min: number;
  description: string;
}

export interface SimulationStateResponse {
  simulation_id: string;
  label: string;
  scenario_name: string;
  city: string;
  city_zone: string;
  restaurant_name: string;
  customer_name: string;
  status: 'ready' | 'running' | 'paused' | 'completed' | 'reset';
  playback_speed: number;
  simulation_seed: number;
  origin_lat: number;
  origin_lon: number;
  dest_lat: number;
  dest_lon: number;
  current_lat: number;
  current_lon: number;
  current_bearing_deg: number;
  route_geometry: Array<[number, number]>;
  total_distance_km: number;
  distance_traveled_km: number;
  remaining_distance_km: number;
  progress_pct: number;
  ml_predicted_duration_min: number;
  scenario_adjusted_eta_min: number;
  elapsed_sim_min: number;
  remaining_eta_min: number;
  weather_condition: string;
  traffic_level: string;
  active_rider_orders: number;
  estimated_prep_time_min: number;
  active_events: SimulationEventLog[];
  model_version: string;
  created_at: string;
  updated_at: string;
}
