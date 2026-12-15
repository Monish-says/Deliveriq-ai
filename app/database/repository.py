"""Parameterized PostgreSQL analytics, training extraction, and operational intelligence repository."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from app.core.config import get_settings
from app.database.connection import DatabaseManager, get_db_manager
from app.ml.features import TARGET_COLUMN
from app.ml.geo import assign_spatial_zone_sector
from app.schemas.analytics import OperationalRecommendation

PG_TRAINING_FEATURE_COLUMNS = [
    "order_id",
    "order_timestamp",
    "prediction_timestamp",
    "city",
    "canonical_city_name",
    "urbanization_category",
    "city_zone",
    "restaurant_id",
    "rider_id",
    "latitude",
    "longitude",
    "distance_km",
    "estimated_prep_time_min",
    "weather_condition",
    "temperature_c",
    "rainfall_mm",
    "traffic_level",
    "rider_rating",
    "active_rider_orders",
    "vehicle_type",
    "vehicle_condition",
    "order_type",
    "order_hour",
    "order_day",
    "is_weekend",
    "is_peak_hour",
    "is_festival",
    "rider_hist_avg_20",
    "rider_hist_order_count",
    "zone_prev_hour_avg_delivery",
    "zone_prev_hour_order_count",
    "data_source",
    "is_synthetic",
    "split",
    TARGET_COLUMN,
]


class AnalyticsRepository:
    """Executes parameterized SQL aggregations and canonical ML extractions on PostgreSQL."""

    def __init__(self, db: Optional[DatabaseManager] = None) -> None:
        self.db = db or get_db_manager()
        self.settings = get_settings()

    @staticmethod
    def _build_where_clause(
        city: Optional[str] = None,
        city_zone: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        alias: str = "",
    ) -> Tuple[str, Dict[str, Any]]:
        col_prefix = f"{alias}." if alias else ""
        where_sql = "WHERE 1=1"
        params: Dict[str, Any] = {}
        if city:
            where_sql += f" AND {col_prefix}canonical_city_name = %(city)s"
            params["city"] = city
        if city_zone:
            where_sql += f" AND {col_prefix}city_zone = %(city_zone)s"
            params["city_zone"] = city_zone
        if start_date:
            where_sql += f" AND {col_prefix}order_timestamp >= %(start_date)s::timestamptz"
            params["start_date"] = start_date
        if end_date:
            where_sql += f" AND {col_prefix}order_timestamp < (%(end_date)s::date + INTERVAL '1 day')"
            params["end_date"] = end_date
        return where_sql, params

    def get_overview(self, start_date: Optional[str] = None, end_date: Optional[str] = None) -> Dict[str, Any]:
        threshold = float(self.settings.delay_threshold_min)
        where_sql, params = self._build_where_clause(start_date=start_date, end_date=end_date)
        params["threshold"] = threshold

        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT
                        COUNT(*)::BIGINT AS total_orders,
                        COUNT(*) FILTER (WHERE NOT is_synthetic)::BIGINT AS public_orders,
                        COUNT(*) FILTER (WHERE is_synthetic)::BIGINT AS synthetic_orders,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_time_min,
                        ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY actual_delivery_time_min)::NUMERIC, 2) AS median_delivery_time_min,
                        ROUND(PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY actual_delivery_time_min)::NUMERIC, 2) AS p90_delivery_time_min,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delayed_orders_pct
                    FROM historical_orders
                    {where_sql};
                    """,
                    params,
                )
                kpi = dict(cur.fetchone() or {})

                cur.execute(
                    f"""
                    SELECT
                        order_hour AS hour,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders
                    {where_sql}
                    GROUP BY order_hour
                    ORDER BY order_hour;
                    """,
                    params,
                )
                hourly = [dict(r) for r in cur.fetchall()]

                cur.execute(
                    f"""
                    SELECT
                        canonical_city_name AS city,
                        city_zone,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders
                    {where_sql}
                    GROUP BY canonical_city_name, city_zone
                    ORDER BY avg_delivery_min DESC
                    LIMIT 15;
                    """,
                    params,
                )
                zones = [dict(r) for r in cur.fetchall()]

                cur.execute(
                    f"""
                    SELECT
                        traffic_level,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min
                    FROM historical_orders
                    {where_sql}
                    GROUP BY traffic_level
                    ORDER BY avg_delivery_min DESC;
                    """,
                    params,
                )
                traffic = [dict(r) for r in cur.fetchall()]

                cur.execute(
                    f"""
                    SELECT
                        weather_condition,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min
                    FROM historical_orders
                    {where_sql}
                    GROUP BY weather_condition
                    ORDER BY avg_delivery_min DESC;
                    """,
                    params,
                )
                weather = [dict(r) for r in cur.fetchall()]

        for row in [kpi, *hourly, *zones, *traffic, *weather]:
            for k, v in list(row.items()):
                if hasattr(v, "__float__") and not isinstance(v, (int, float, bool)):
                    row[k] = float(v)

        total = int(kpi.get("total_orders") or 0)
        delayed_pct = float(kpi.get("delayed_orders_pct") or 0.0)
        return {
            "total_orders": total,
            "public_orders": int(kpi.get("public_orders") or 0),
            "synthetic_orders": int(kpi.get("synthetic_orders") or 0),
            "avg_delivery_time_min": float(kpi.get("avg_delivery_time_min") or 0.0),
            "median_delivery_time_min": float(kpi.get("median_delivery_time_min") or 0.0),
            "p90_delivery_time_min": float(kpi.get("p90_delivery_time_min") or 0.0),
            "delayed_orders_pct": delayed_pct,
            "on_time_rate_pct": round(100.0 - delayed_pct, 2) if total > 0 else 0.0,
            "delay_threshold_min": threshold,
            "hourly_trends": hourly,
            "zone_summary": zones,
            "traffic_distribution": traffic,
            "weather_distribution": weather,
            "data_note": (
                f"Computed live from PostgreSQL across {total:,} records "
                f"({int(kpi.get('public_orders') or 0):,} public Zomato + "
                f"{int(kpi.get('synthetic_orders') or 0):,} synthetic). "
                f"Delayed defined as >= {threshold:.0f} min total duration."
            ),
        }

    def get_delays(
        self,
        city: Optional[str] = None,
        city_zone: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        threshold = float(self.settings.delay_threshold_min)
        where_sql, params = self._build_where_clause(
            city=city, city_zone=city_zone, start_date=start_date, end_date=end_date
        )
        params["threshold"] = threshold

        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT
                        COUNT(*)::INTEGER AS total_orders,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS overall_delay,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS overall_avg_min
                    FROM historical_orders {where_sql};
                    """,
                    params,
                )
                kpi = cur.fetchone() or {}
                total_orders = int(kpi.get("total_orders") or 0)
                overall_delay = float(kpi.get("overall_delay") or 0.0)
                overall_avg = float(kpi.get("overall_avg_min") or 0.0)

                cur.execute(
                    f"""
                    SELECT traffic_level AS label, COUNT(*)::INTEGER AS count,
                           ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                           ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders {where_sql}
                    GROUP BY traffic_level ORDER BY avg_delivery_min DESC;
                    """,
                    params,
                )
                by_traffic = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT weather_condition AS label, COUNT(*)::INTEGER AS count,
                           ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                           ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders {where_sql}
                    GROUP BY weather_condition ORDER BY avg_delivery_min DESC;
                    """,
                    params,
                )
                by_weather = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT
                        is_peak_hour,
                        CASE WHEN is_peak_hour THEN 'Peak Hours (12-14, 19-22)' ELSE 'Off-Peak Hours' END AS label,
                        COUNT(*)::INTEGER AS count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders {where_sql}
                    GROUP BY is_peak_hour ORDER BY is_peak_hour DESC;
                    """,
                    params,
                )
                by_peak = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT active_rider_orders AS active_orders, COUNT(*)::INTEGER AS count,
                           ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                           ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders {where_sql}
                    GROUP BY active_rider_orders ORDER BY active_rider_orders;
                    """,
                    params,
                )
                by_workload = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT restaurant_id, canonical_city_name AS city, city_zone, COUNT(*)::INTEGER AS order_count,
                           ROUND(AVG(estimated_prep_time_min)::NUMERIC, 2) AS avg_est_prep_min,
                           ROUND(AVG(actual_prep_time_min)::NUMERIC, 2) AS avg_actual_prep_min,
                           ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min
                    FROM historical_orders {where_sql}
                    GROUP BY restaurant_id, canonical_city_name, city_zone
                    HAVING COUNT(*) >= 20
                    ORDER BY avg_actual_prep_min DESC NULLS LAST, avg_delivery_min DESC
                    LIMIT 12;
                    """,
                    params,
                )
                slow_restaurants = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT canonical_city_name AS city, city_zone, COUNT(*)::INTEGER AS count,
                           ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                           ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders {where_sql}
                    GROUP BY canonical_city_name, city_zone
                    HAVING COUNT(*) >= 20
                    ORDER BY delay_pct DESC
                    LIMIT 5;
                    """,
                    params,
                )
                top_delay_zones = self._normalize_rows(cur.fetchall())

        period_label = (
            f"{start_date or '2022-02-11'} to {end_date or '2023-01-31'}"
            if (start_date or end_date)
            else "2022-02-11 to 2023-01-31 (Full Corpus)"
        )
        applied_filters = {
            "city": city,
            "city_zone": city_zone,
            "start_date": start_date,
            "end_date": end_date,
        }

        recommendations = self._build_delay_recommendations(
            top_delay_zones=top_delay_zones,
            by_traffic=by_traffic,
            by_workload=by_workload,
            by_peak=by_peak,
            slow_restaurants=slow_restaurants,
            overall_delay_rate_pct=overall_delay,
            overall_avg_min=overall_avg,
            total_orders=total_orders,
            period_label=period_label,
            thresholds={
                "min_zone_delay_pct": float(self.settings.delay_rec_min_zone_delay_pct),
                "min_traffic_delay_pct": float(self.settings.delay_rec_min_traffic_delay_pct),
                "min_workload_gap_min": float(self.settings.delay_rec_min_workload_gap_min),
                "min_peak_gap_min": float(self.settings.delay_rec_min_peak_gap_min),
                "min_prep_time_min": float(self.settings.delay_rec_min_prep_time_min),
            },
        )

        if total_orders == 0:
            status_note = "No orders matched the active filter criteria."
        elif len(recommendations) == 0:
            status_note = (
                f"Normal operating conditions across {total_orders:,} orders: "
                f"no configured delay thresholds exceeded."
            )
        else:
            status_note = f"{len(recommendations)} evidence-backed operational recommendation(s) triggered across {total_orders:,} orders."

        return {
            "delay_threshold_min": threshold,
            "overall_delay_rate_pct": overall_delay,
            "total_orders_analyzed": total_orders,
            "applied_filters": applied_filters,
            "status_note": status_note,
            "by_traffic": by_traffic,
            "by_weather": by_weather,
            "by_peak_hour": by_peak,
            "by_workload": by_workload,
            "slow_restaurants": slow_restaurants,
            "recommendations": recommendations,
        }

    def get_zones(
        self,
        city: Optional[str] = None,
        city_zone: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        threshold = float(self.settings.delay_threshold_min)
        where_sql, params = self._build_where_clause(
            city=city, city_zone=city_zone, start_date=start_date, end_date=end_date
        )
        o_where_sql, _ = self._build_where_clause(
            city=city, city_zone=city_zone, start_date=start_date, end_date=end_date, alias="o"
        )
        params["threshold"] = threshold

        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT
                        o.canonical_city_name AS city,
                        o.city_zone,
                        cz.zone_sector,
                        COUNT(*)::INTEGER AS total_orders,
                        ROUND(AVG(o.distance_km)::NUMERIC, 2) AS avg_distance_km,
                        ROUND(AVG(o.estimated_prep_time_min)::NUMERIC, 2) AS avg_est_prep_min,
                        ROUND(AVG(o.actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(CASE WHEN o.actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders o
                    LEFT JOIN city_zones_ref cz ON cz.city_zone = o.city_zone
                    {o_where_sql}
                    GROUP BY o.canonical_city_name, o.city_zone, cz.zone_sector
                    ORDER BY total_orders DESC;
                    """,
                    params,
                )
                zones = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT
                        canonical_city_name AS city,
                        COUNT(*)::INTEGER AS total_orders,
                        ROUND(AVG(distance_km)::NUMERIC, 2) AS avg_distance_km,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders
                    {where_sql}
                    GROUP BY canonical_city_name
                    ORDER BY total_orders DESC;
                    """,
                    params,
                )
                cities = self._normalize_rows(cur.fetchall())
        return {"zones": zones, "cities": cities}

    def get_riders(
        self,
        city: Optional[str] = None,
        city_zone: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        threshold = float(self.settings.delay_threshold_min)
        where_sql, params = self._build_where_clause(
            city=city, city_zone=city_zone, start_date=start_date, end_date=end_date
        )
        params["threshold"] = threshold

        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT
                        active_rider_orders,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders
                    {where_sql}
                    GROUP BY active_rider_orders
                    ORDER BY active_rider_orders;
                    """,
                    params,
                )
                by_active = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT
                        CASE
                            WHEN rider_rating IS NULL THEN 'Unrated / Missing'
                            WHEN rider_rating >= 4.7 THEN '4.7 - 5.0 (Top Tier)'
                            WHEN rider_rating >= 4.2 THEN '4.2 - 4.6 (Standard)'
                            ELSE '< 4.2 (Needs Coaching)'
                        END AS rating_band,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders
                    {where_sql}
                    GROUP BY 1
                    ORDER BY avg_delivery_min ASC;
                    """,
                    params,
                )
                by_rating = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT
                        vehicle_type,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(distance_km)::NUMERIC, 2) AS avg_distance_km
                    FROM historical_orders
                    {where_sql}
                    GROUP BY vehicle_type
                    ORDER BY order_count DESC;
                    """,
                    params,
                )
                by_vehicle = self._normalize_rows(cur.fetchall())

                cur.execute(
                    f"""
                    SELECT
                        rider_id,
                        canonical_city_name AS city,
                        COUNT(*)::INTEGER AS completed_orders,
                        ROUND(AVG(rider_rating)::NUMERIC, 2) AS avg_rating,
                        ROUND(AVG(active_rider_orders)::NUMERIC, 2) AS avg_workload,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min
                    FROM historical_orders
                    {where_sql}
                    GROUP BY rider_id, canonical_city_name
                    HAVING COUNT(*) >= 15
                    ORDER BY avg_delivery_min DESC
                    LIMIT 15;
                    """,
                    params,
                )
                riders = self._normalize_rows(cur.fetchall())

        return {
            "by_active_orders": by_active,
            "by_rating_band": by_rating,
            "by_vehicle_type": by_vehicle,
            "top_and_strained_riders": riders,
        }

    def get_festival_db_stats(self) -> Dict[str, Any]:
        threshold = float(self.settings.delay_threshold_min)
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        CASE WHEN is_festival THEN 'Festival Period' ELSE 'Normal Period' END AS condition,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(STDDEV_SAMP(actual_delivery_time_min)::NUMERIC, 2) AS std_delivery_min,
                        ROUND(AVG(estimated_prep_time_min)::NUMERIC, 2) AS avg_est_prep_min,
                        ROUND(AVG(active_rider_orders)::NUMERIC, 2) AS avg_active_orders,
                        ROUND(AVG(CASE WHEN traffic_level IN ('High', 'Jam') THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS high_jam_traffic_pct,
                        ROUND(AVG(CASE WHEN actual_delivery_time_min >= %(threshold)s THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
                    FROM historical_orders
                    GROUP BY is_festival
                    ORDER BY is_festival;
                    """,
                    {"threshold": threshold},
                )
                normal_vs_fest = self._normalize_rows(cur.fetchall())

                cur.execute(
                    """
                    SELECT
                        traffic_level,
                        is_festival,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min
                    FROM historical_orders
                    GROUP BY traffic_level, is_festival
                    ORDER BY traffic_level, is_festival;
                    """,
                )
                fest_by_traffic = self._normalize_rows(cur.fetchall())

                cur.execute(
                    """
                    SELECT
                        city_zone,
                        ROUND(AVG(actual_delivery_time_min) FILTER (WHERE NOT is_festival)::NUMERIC, 2) AS normal_avg_min,
                        ROUND(AVG(actual_delivery_time_min) FILTER (WHERE is_festival)::NUMERIC, 2) AS festival_avg_min,
                        COUNT(*) FILTER (WHERE is_festival)::INTEGER AS festival_orders
                    FROM historical_orders
                    GROUP BY city_zone
                    HAVING COUNT(*) FILTER (WHERE is_festival) >= 20
                    ORDER BY festival_avg_min DESC NULLS LAST
                    LIMIT 12;
                    """,
                )
                fest_by_zone = self._normalize_rows(cur.fetchall())

        return {
            "normal_vs_festival": normal_vs_fest,
            "festival_by_traffic": fest_by_traffic,
            "festival_by_zone": fest_by_zone,
        }

    def get_data_intelligence(self) -> Dict[str, Any]:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*)::BIGINT AS total_orders,
                        COUNT(*) FILTER (WHERE NOT is_synthetic)::BIGINT AS public_orders,
                        COUNT(*) FILTER (WHERE is_synthetic)::BIGINT AS synthetic_orders,
                        MIN(order_timestamp)::TEXT AS date_range_start,
                        MAX(order_timestamp)::TEXT AS date_range_end
                    FROM historical_orders;
                    """
                )
                counts = dict(cur.fetchone() or {})

                cur.execute(
                    """
                    SELECT
                        data_source,
                        is_synthetic,
                        COUNT(*)::BIGINT AS order_count,
                        MIN(order_timestamp)::TEXT AS earliest_order,
                        MAX(order_timestamp)::TEXT AS latest_order
                    FROM historical_orders
                    GROUP BY data_source, is_synthetic
                    ORDER BY order_count DESC;
                    """
                )
                source_breakdown = self._normalize_rows(cur.fetchall())

                cur.execute(
                    """
                    SELECT
                        TO_CHAR(DATE_TRUNC('month', order_timestamp), 'YYYY-MM') AS month_partition,
                        COUNT(*)::INTEGER AS order_count,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min
                    FROM historical_orders
                    GROUP BY 1
                    ORDER BY 1;
                    """
                )
                monthly_partitions = self._normalize_rows(cur.fetchall())

        return {
            "total_orders": int(counts.get("total_orders") or 0),
            "public_orders": int(counts.get("public_orders") or 0),
            "synthetic_orders": int(counts.get("synthetic_orders") or 0),
            "date_range_start": counts.get("date_range_start"),
            "date_range_end": counts.get("date_range_end"),
            "source_breakdown": source_breakdown,
            "monthly_partitions": monthly_partitions,
        }

    def get_dynamic_options(self) -> Dict[str, Any]:
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        canonical_city_name AS city,
                        city_zone,
                        ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
                        ROUND(AVG(latitude)::NUMERIC, 5) AS center_lat,
                        ROUND(AVG(longitude)::NUMERIC, 5) AS center_lon
                    FROM historical_orders
                    GROUP BY canonical_city_name, city_zone
                    ORDER BY canonical_city_name, city_zone;
                    """
                )
                rows = self._normalize_rows(cur.fetchall())
        return {"zone_rows": rows}

    def extract_training_dataset_from_postgres(self) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
        """Extract canonical train & validation datasets directly from PostgreSQL (never sealed_test)."""
        cols_sql = ", ".join(PG_TRAINING_FEATURE_COLUMNS)
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*)::BIGINT AS total_db_rows,
                        COUNT(*) FILTER (WHERE split = 'train')::BIGINT AS train_rows,
                        COUNT(*) FILTER (WHERE split = 'val')::BIGINT AS val_rows,
                        COUNT(*) FILTER (WHERE split = 'sealed_test')::BIGINT AS sealed_test_rows,
                        MIN(prediction_timestamp)::TEXT AS min_ts,
                        MAX(prediction_timestamp)::TEXT AS max_ts,
                        ROUND(SUM(actual_delivery_time_min)::NUMERIC, 2) AS target_sum
                    FROM historical_orders;
                    """
                )
                db_audit = dict(cur.fetchone() or {})

                cur.execute(
                    f"""
                    SELECT {cols_sql}
                    FROM historical_orders
                    WHERE split IN ('train', 'val')
                    ORDER BY prediction_timestamp ASC, order_id ASC;
                    """
                )
                rows = cur.fetchall()

        df = pd.DataFrame(rows)
        if df.empty:
            raise RuntimeError("PostgreSQL historical_orders returned 0 training/validation rows.")

        # Reproducible SHA256 fingerprint over canonical PostgreSQL extraction
        h = hashlib.sha256()
        h.update(f"{len(df)}|{db_audit.get('total_db_rows')}|{db_audit.get('target_sum')}".encode("utf-8"))
        sample_ids = "|".join(df["order_id"].iloc[:: max(1, len(df) // 500)].astype(str).tolist())
        h.update(sample_ids.encode("utf-8"))
        fingerprint = h.hexdigest()[:16]

        train_df = df[df["split"] == "train"].copy().reset_index(drop=True)
        val_df = df[df["split"] == "val"].copy().reset_index(drop=True)

        assert len(train_df) == int(db_audit["train_rows"]), "Train row count mismatch vs PostgreSQL"
        assert len(val_df) == int(db_audit["val_rows"]), "Validation row count mismatch vs PostgreSQL"

        manifest = {
            "canonical_source": "postgresql",
            "table": "historical_orders",
            "extracted_at_utc": datetime.now(timezone.utc).isoformat(),
            "total_db_rows": int(db_audit["total_db_rows"]),
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "sealed_test_excluded_rows": int(db_audit["sealed_test_rows"]),
            "dataset_fingerprint_sha256_16": fingerprint,
            "target_sum_db": float(db_audit["target_sum"]),
        }
        return train_df, val_df, manifest

    def extract_public_orders_from_postgres(self) -> pd.DataFrame:
        """Extract genuine public Zomato rows from PostgreSQL for public-only chronological evaluation."""
        cols_sql = ", ".join(PG_TRAINING_FEATURE_COLUMNS)
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {cols_sql}
                    FROM historical_orders
                    WHERE NOT is_synthetic
                    ORDER BY prediction_timestamp ASC, order_id ASC;
                    """
                )
                rows = cur.fetchall()
        return pd.DataFrame(rows)

    def extract_sealed_test_features_from_postgres(self) -> pd.DataFrame:
        """Extract ONLY prediction-time features for sealed_test from PostgreSQL (never target labels)."""
        safe_cols = [c for c in PG_TRAINING_FEATURE_COLUMNS if c != TARGET_COLUMN]
        cols_sql = ", ".join(safe_cols)
        with self.db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {cols_sql}
                    FROM historical_orders
                    WHERE split = 'sealed_test'
                    ORDER BY prediction_timestamp ASC, order_id ASC;
                    """
                )
                rows = cur.fetchall()
        return pd.DataFrame(rows)

    @staticmethod
    def _normalize_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        cleaned: List[Dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            for k, v in list(d.items()):
                if hasattr(v, "__float__") and not isinstance(v, (int, float, bool)):
                    d[k] = float(v)
            cleaned.append(d)
        return cleaned

    @staticmethod
    def _build_delay_recommendations(
        top_delay_zones: List[Dict[str, Any]],
        by_traffic: List[Dict[str, Any]],
        by_workload: List[Dict[str, Any]],
        by_peak: List[Dict[str, Any]],
        slow_restaurants: List[Dict[str, Any]],
        overall_delay_rate_pct: float,
        overall_avg_min: float,
        total_orders: int,
        period_label: str,
        thresholds: Dict[str, float],
    ) -> List[OperationalRecommendation]:
        """Generate recommendations ONLY when evidence exceeds configurable baselines/thresholds."""
        if total_orders == 0:
            return []

        now_ts = datetime.now(timezone.utc)
        recs: List[OperationalRecommendation] = []

        # 1. Zone delay capacity recommendation (gated on min_zone_delay_pct)
        if top_delay_zones:
            z = top_delay_zones[0]
            z_delay = float(z["delay_pct"])
            if z_delay >= thresholds["min_zone_delay_pct"]:
                recs.append(
                    OperationalRecommendation(
                        id="rec-zone-capacity",
                        category="Zone Capacity",
                        severity="high" if z_delay >= 40.0 else "moderate",
                        title=f"Rebalance Rider Supply in {z['city_zone']}",
                        finding=(
                            f"{z['city_zone']} records a {z_delay:.1f}% delay rate across {z['count']:,} orders "
                            f"(avg {z['avg_delivery_min']:.1f} min vs overall {overall_avg_min:.1f} min)."
                        ),
                        recommendation="Stage standby riders in this spatial zone ahead of lunch/dinner peaks and monitor prep handoff delays.",
                        metric_label="Zone Delay Rate",
                        metric_value=f"{z_delay:.1f}%",
                        affected_city=z.get("city"),
                        affected_zone=z.get("city_zone"),
                        comparison_baseline=f"Filtered corpus delay rate: {overall_delay_rate_pct:.1f}%",
                        relevant_period=period_label,
                        source_query="PostgreSQL get_delays: top_delay_zones",
                        generated_timestamp=now_ts,
                    )
                )

        # 2. Traffic congestion recommendation (uses by_traffic explicitly)
        if by_traffic:
            traffic_by_name = {row["label"]: row for row in by_traffic}
            low_t = traffic_by_name.get("Low")
            low_delay = float(low_t["delay_pct"]) if low_t else overall_delay_rate_pct
            worst_t = max(by_traffic, key=lambda r: float(r["delay_pct"]))
            worst_delay = float(worst_t["delay_pct"])
            if (
                int(worst_t["count"]) >= 20
                and worst_delay >= thresholds["min_traffic_delay_pct"]
                and (worst_delay - low_delay) >= 12.0
            ):
                recs.append(
                    OperationalRecommendation(
                        id="rec-traffic-congestion",
                        category="Traffic Congestion",
                        severity="high" if worst_delay >= 55.0 else "moderate",
                        title=f"Mitigate {worst_t['label']} Traffic Corridor Delays",
                        finding=(
                            f"{worst_t['label']} traffic exhibits a {worst_delay:.1f}% delay rate "
                            f"(avg {worst_t['avg_delivery_min']:.1f} min across {worst_t['count']:,} orders) "
                            f"compared to {low_delay:.1f}% under Low traffic."
                        ),
                        recommendation="Shift order batching to single-drop dispatch and widen ETA buffers when road density reaches High/Jam.",
                        metric_label=f"{worst_t['label']} Traffic Delay Rate",
                        metric_value=f"{worst_delay:.1f}%",
                        comparison_baseline=f"Low traffic delay rate: {low_delay:.1f}%",
                        relevant_period=period_label,
                        source_query="PostgreSQL get_delays: by_traffic",
                        generated_timestamp=now_ts,
                    )
                )

        # 3. Rider workload / multi-order batching recommendation
        workload_map = {int(row["active_orders"]): row for row in by_workload}
        single = workload_map.get(1)
        high_load_candidates = [row for k, row in workload_map.items() if k >= 3 and int(row["count"]) >= 10]
        if single and high_load_candidates:
            stacked = max(high_load_candidates, key=lambda r: float(r["avg_delivery_min"]))
            gap = float(stacked["avg_delivery_min"]) - float(single["avg_delivery_min"])
            if gap >= thresholds["min_workload_gap_min"]:
                recs.append(
                    OperationalRecommendation(
                        id="rec-batching-cap",
                        category="Rider Workload",
                        severity="high" if gap >= 8.0 else "moderate",
                        title="Cap Multi-Order Batching During Congestion",
                        finding=(
                            f"Orders with {stacked['active_orders']} active stops average {stacked['avg_delivery_min']:.1f} min "
                            f"vs {single['avg_delivery_min']:.1f} min for single-order trips (+{gap:.1f} min association)."
                        ),
                        recommendation="Restrict 3-4 order stacking when traffic reaches High/Jam or predicted duration approaches SLA threshold.",
                        metric_label="Batching Duration Gap",
                        metric_value=f"+{gap:.1f} min",
                        comparison_baseline=f"1-order trip avg: {single['avg_delivery_min']:.1f} min",
                        relevant_period=period_label,
                        source_query="PostgreSQL get_delays: by_workload",
                        generated_timestamp=now_ts,
                    )
                )

        # 4. Explicit Peak-Hour vs Off-Peak comparison (never relies on sort index 0)
        peak_row = next((r for r in by_peak if bool(r.get("is_peak_hour")) is True), None)
        off_peak_row = next((r for r in by_peak if bool(r.get("is_peak_hour")) is False), None)
        if peak_row and off_peak_row:
            peak_gap = float(peak_row["avg_delivery_min"]) - float(off_peak_row["avg_delivery_min"])
            if peak_gap >= thresholds["min_peak_gap_min"] and float(peak_row["delay_pct"]) > float(off_peak_row["delay_pct"]):
                recs.append(
                    OperationalRecommendation(
                        id="rec-peak-prep",
                        category="Peak-Hour Bottleneck",
                        severity="high" if peak_gap >= 6.0 else "moderate",
                        title="Adjust Customer Prep ETAs During Peak Windows",
                        finding=(
                            f"Peak Hours average {peak_row['avg_delivery_min']:.1f} min ({peak_row['delay_pct']:.1f}% delayed) "
                            f"compared to {off_peak_row['avg_delivery_min']:.1f} min ({off_peak_row['delay_pct']:.1f}% delayed) off-peak."
                        ),
                        recommendation="Surface dynamic peak kitchen buffers before rider dispatch so couriers wait less at pickup.",
                        metric_label="Peak vs Off-Peak Delta",
                        metric_value=f"+{peak_gap:.1f} min",
                        comparison_baseline=f"Off-peak avg: {off_peak_row['avg_delivery_min']:.1f} min",
                        relevant_period=period_label,
                        source_query="PostgreSQL get_delays: by_peak_hour",
                        generated_timestamp=now_ts,
                    )
                )

        # 5. Slow-preparation restaurant threshold check
        if slow_restaurants:
            sr = slow_restaurants[0]
            prep_val = float(sr.get("avg_actual_prep_min") or sr["avg_est_prep_min"])
            if prep_val >= thresholds["min_prep_time_min"]:
                recs.append(
                    OperationalRecommendation(
                        id="rec-rest-prep",
                        category="Kitchen Bottleneck",
                        severity="high" if prep_val >= 22.0 else "moderate",
                        title=f"Delay Rider Dispatch for Slow-Prep Kitchen {sr['restaurant_id']}",
                        finding=(
                            f"{sr['restaurant_id']} ({sr['city_zone']}) averages {prep_val:.1f} min prep time "
                            f"across {sr['order_count']:,} orders (avg delivery {sr['avg_delivery_min']:.1f} min)."
                        ),
                        recommendation="Trigger rider arrival closer to actual kitchen-ready signal rather than immediate order acceptance.",
                        metric_label="Avg Prep Time",
                        metric_value=f"{prep_val:.1f} min",
                        affected_city=sr.get("city"),
                        affected_zone=sr.get("city_zone"),
                        comparison_baseline=f"Prep alert threshold: {thresholds['min_prep_time_min']:.1f} min",
                        relevant_period=period_label,
                        source_query="PostgreSQL get_delays: slow_restaurants",
                        generated_timestamp=now_ts,
                    )
                )
        return recs
