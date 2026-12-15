"""PostgreSQL analytics, model evaluation, festival shift, and data intelligence endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.core.config import PROJECT_ROOT, get_settings
from app.database.connection import DatabaseUnavailableError
from app.database.repository import AnalyticsRepository
from app.schemas.analytics import (
    DataIntelligenceResponse,
    DelaysAnalyticsResponse,
    FestivalsAnalyticsResponse,
    ModelAnalyticsResponse,
    OperationalRecommendation,
    OverviewAnalyticsResponse,
    RidersAnalyticsResponse,
    ZonesAnalyticsResponse,
)

router = APIRouter(prefix="/api/v1/analytics", tags=["Operations & Model Analytics"])


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/overview", response_model=OverviewAnalyticsResponse)
def analytics_overview(
    start_date: Optional[str] = Query(default=None, description="ISO date YYYY-MM-DD"),
    end_date: Optional[str] = Query(default=None, description="ISO date YYYY-MM-DD"),
) -> OverviewAnalyticsResponse:
    settings = get_settings()
    repo = AnalyticsRepository()
    try:
        data = repo.get_overview(start_date=start_date, end_date=end_date)
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    comp = _read_json(settings.resolve_path(settings.artifacts_dir) / "model_comparison.json")
    selected_name = comp.get("selected_model")
    val_mae = None
    for row in comp.get("model_comparison", []):
        if row.get("model") == selected_name:
            val_mae = float(row["mae"])
            break

    return OverviewAnalyticsResponse(
        **data,
        model_validation_mae=val_mae,
        model_name=selected_name,
    )


@router.get("/delays", response_model=DelaysAnalyticsResponse)
def analytics_delays(
    city: Optional[str] = Query(default=None),
    city_zone: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None, description="ISO date YYYY-MM-DD"),
    end_date: Optional[str] = Query(default=None, description="ISO date YYYY-MM-DD"),
) -> DelaysAnalyticsResponse:
    repo = AnalyticsRepository()
    try:
        return DelaysAnalyticsResponse(
            **repo.get_delays(city=city, city_zone=city_zone, start_date=start_date, end_date=end_date)
        )
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/zones", response_model=ZonesAnalyticsResponse)
def analytics_zones(
    city: Optional[str] = Query(default=None),
    city_zone: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
) -> ZonesAnalyticsResponse:
    repo = AnalyticsRepository()
    try:
        return ZonesAnalyticsResponse(
            **repo.get_zones(city=city, city_zone=city_zone, start_date=start_date, end_date=end_date)
        )
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/riders", response_model=RidersAnalyticsResponse)
def analytics_riders(
    city: Optional[str] = Query(default=None),
    city_zone: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
) -> RidersAnalyticsResponse:
    repo = AnalyticsRepository()
    try:
        return RidersAnalyticsResponse(
            **repo.get_riders(city=city, city_zone=city_zone, start_date=start_date, end_date=end_date)
        )
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/festivals", response_model=FestivalsAnalyticsResponse)
def analytics_festivals() -> FestivalsAnalyticsResponse:
    settings = get_settings()
    repo = AnalyticsRepository()
    try:
        db_stats = repo.get_festival_db_stats()
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    shift = _read_json(settings.resolve_path(settings.artifacts_dir) / "festival_shift_report.json")
    recs: List[OperationalRecommendation] = []
    norm_mae = shift.get("normal_condition_mae")
    sim_metrics = shift.get("simulated_festival_shift_metrics") or {}
    delta_sim = shift.get("mae_delta_simulated_shift")

    if db_stats["normal_vs_festival"] and len(db_stats["normal_vs_festival"]) >= 2:
        norm_row = db_stats["normal_vs_festival"][0]
        fest_row = db_stats["normal_vs_festival"][1]
        recs.append(
            OperationalRecommendation(
                id="fest-demand-surge",
                category="Festival Capacity",
                severity="high",
                title="Pre-Position Fleet Before Festival Peak Windows",
                finding=(
                    f"Festival orders average {fest_row['avg_delivery_min']} min (delay rate {fest_row['delay_pct']}%) "
                    f"vs {norm_row['avg_delivery_min']} min normal ({norm_row['delay_pct']}% delayed)."
                ),
                recommendation="Increase standby courier incentives in top metropolitan zones 2 hours prior to evening festival peaks.",
                metric_label="Festival Mean Duration",
                metric_value=f"{fest_row['avg_delivery_min']} min",
                comparison_baseline=f"Normal period mean: {norm_row['avg_delivery_min']} min",
                source_query="PostgreSQL get_festival_db_stats",
            )
        )
    if norm_mae is not None and sim_metrics:
        recs.append(
            OperationalRecommendation(
                id="fest-model-shift",
                category="Distribution Shift",
                severity="moderate",
                title="Widen Customer ETA Buffers Under Severe Festival Congestion",
                finding=(
                    f"Synthetic validation MAE shifts from {norm_mae} min (normal) to {sim_metrics.get('mae')} min "
                    f"under simulated festival stress ({delta_sim:+.2f} min MAE drift)."
                    if delta_sim is not None
                    else f"Normal MAE {norm_mae} min vs festival MAE {sim_metrics.get('mae')} min."
                ),
                recommendation="Use upper-quantile ETA ranges (p85 residual band) in customer notifications during active festivals.",
                metric_label="Simulated Shift MAE Delta",
                metric_value=f"{delta_sim:+.2f} min" if delta_sim is not None else "n/a",
                comparison_baseline=f"Normal validation MAE: {norm_mae} min",
                source_query="artifacts/festival_shift_report.json",
            )
        )

    return FestivalsAnalyticsResponse(
        normal_vs_festival=db_stats["normal_vs_festival"],
        festival_by_traffic=db_stats["festival_by_traffic"],
        festival_by_zone=db_stats["festival_by_zone"],
        model_shift_metrics=shift,
        recommendations=recs,
        methodology_note=(
            "Historical comparison queries observed Zomato + synthetic festival windows in PostgreSQL. "
            "Model shift evaluation uses eligible synthetic validation orders and an explicitly labeled synthetic festival stress slice (never sealed_test)."
        ),
    )


@router.get("/model", response_model=ModelAnalyticsResponse)
def analytics_model() -> ModelAnalyticsResponse:
    settings = get_settings()
    art_dir = settings.resolve_path(settings.artifacts_dir)
    comp = _read_json(art_dir / "model_comparison.json")
    expl = _read_json(art_dir / "explainability.json")
    if not comp:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model evaluation artifacts not found. Run scripts/train_model.py first.",
        )
    return ModelAnalyticsResponse(
        selected_model=comp["selected_model"],
        model_version=comp["model_version"],
        split_summary=comp.get("split_summary", {}),
        evaluation_provenance=comp.get("evaluation_provenance", {}),
        public_zomato_chronological_check=comp.get("public_zomato_chronological_check", {}),
        model_comparison=comp.get("model_comparison", []),
        global_feature_importance=expl.get("global_feature_importance", []),
        permutation_importance=expl.get("permutation_importance", []),
        error_by_zone=comp.get("error_by_zone", []),
        error_by_traffic=comp.get("error_by_traffic", []),
        error_by_weather=comp.get("error_by_weather", []),
        residual_histogram=comp.get("residual_histogram", []),
        actual_vs_predicted_sample=comp.get("actual_vs_predicted_sample", []),
    )


@router.get("/data", response_model=DataIntelligenceResponse)
def analytics_data() -> DataIntelligenceResponse:
    settings = get_settings()
    repo = AnalyticsRepository()
    try:
        db_info = repo.get_data_intelligence()
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    dq = _read_json(settings.resolve_path(settings.data_dir) / "metadata" / "data_quality_report.json")
    bench = _read_json(PROJECT_ROOT / "benchmarks" / "explain_analyze_summary.json")

    return DataIntelligenceResponse(
        **db_info,
        missing_summary=dq.get("missing_summary", []),
        benchmark_results=bench,
    )
