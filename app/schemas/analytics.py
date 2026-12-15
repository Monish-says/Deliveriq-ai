"""Schemas for historical analytics, model evaluation, and operational intelligence."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class OperationalRecommendation(BaseModel):
    """Evidence-backed operational recommendation derived from live PostgreSQL queries."""

    id: str
    category: str
    severity: str
    title: str
    finding: str
    recommendation: str
    metric_label: str
    metric_value: str
    affected_city: Optional[str] = None
    affected_zone: Optional[str] = None
    comparison_baseline: Optional[str] = None
    relevant_period: str = "Full Historical Corpus"
    source_query: str = "PostgreSQL historical_orders aggregation"
    generated_timestamp: Optional[datetime] = None


class OverviewAnalyticsResponse(BaseModel):
    """Executive overview KPIs and breakdowns from PostgreSQL historical orders."""

    total_orders: int
    public_orders: int
    synthetic_orders: int
    avg_delivery_time_min: float
    median_delivery_time_min: float
    p90_delivery_time_min: float
    delayed_orders_pct: float
    on_time_rate_pct: float
    delay_threshold_min: float
    model_validation_mae: Optional[float] = None
    model_name: Optional[str] = None
    hourly_trends: List[Dict[str, Any]]
    zone_summary: List[Dict[str, Any]]
    traffic_distribution: List[Dict[str, Any]]
    weather_distribution: List[Dict[str, Any]]
    data_note: str


class DelaysAnalyticsResponse(BaseModel):
    """Delay intelligence and bottleneck breakdowns under active query filters."""

    delay_threshold_min: float
    overall_delay_rate_pct: float
    total_orders_analyzed: int = 0
    applied_filters: Dict[str, Optional[str]] = {}
    status_note: str = "Active delay bottlenecks detected."
    by_traffic: List[Dict[str, Any]]
    by_weather: List[Dict[str, Any]]
    by_peak_hour: List[Dict[str, Any]]
    by_workload: List[Dict[str, Any]]
    slow_restaurants: List[Dict[str, Any]]
    recommendations: List[OperationalRecommendation]


class ZonesAnalyticsResponse(BaseModel):
    """City-zone operational metrics and SQL baseline statistics."""

    zones: List[Dict[str, Any]]
    cities: List[Dict[str, Any]]


class RidersAnalyticsResponse(BaseModel):
    """Rider workload, rating, and historical performance analytics."""

    by_active_orders: List[Dict[str, Any]]
    by_rating_band: List[Dict[str, Any]]
    by_vehicle_type: List[Dict[str, Any]]
    top_and_strained_riders: List[Dict[str, Any]]


class FestivalsAnalyticsResponse(BaseModel):
    """Festival-season distribution shift metrics and model sensitivity."""

    normal_vs_festival: List[Dict[str, Any]]
    festival_by_traffic: List[Dict[str, Any]]
    festival_by_zone: List[Dict[str, Any]]
    model_shift_metrics: Dict[str, Any]
    recommendations: List[OperationalRecommendation]
    methodology_note: str


class ModelAnalyticsResponse(BaseModel):
    """Model comparison, evaluation metrics, residual patterns, and explainability."""

    selected_model: str
    model_version: str
    split_summary: Dict[str, Any]
    evaluation_provenance: Dict[str, Any] = {}
    public_zomato_chronological_check: Dict[str, Any] = {}
    model_comparison: List[Dict[str, Any]]
    global_feature_importance: List[Dict[str, Any]]
    permutation_importance: List[Dict[str, Any]]
    error_by_zone: List[Dict[str, Any]]
    error_by_traffic: List[Dict[str, Any]]
    error_by_weather: List[Dict[str, Any]]
    residual_histogram: List[Dict[str, Any]]
    actual_vs_predicted_sample: List[Dict[str, Any]]


class DataIntelligenceResponse(BaseModel):
    """Dataset quality, provenance, missingness, and PostgreSQL index benchmarks."""

    total_orders: int
    public_orders: int
    synthetic_orders: int
    date_range_start: Optional[str] = None
    date_range_end: Optional[str] = None
    missing_summary: List[Dict[str, Any]]
    source_breakdown: List[Dict[str, Any]]
    monthly_partitions: List[Dict[str, Any]]
    benchmark_results: Dict[str, Any]
