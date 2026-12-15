"""Evaluation metrics, residual diagnostics, and festival distribution-shift analysis."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, median_absolute_error, r2_score, root_mean_squared_error


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Compute primary MAE alongside RMSE, R², MedAE, and ±5/±10 min tolerances."""
    yt = np.asarray(y_true, dtype=np.float64)
    yp = np.asarray(y_pred, dtype=np.float64)
    abs_err = np.abs(yt - yp)

    return {
        "mae": round(float(mean_absolute_error(yt, yp)), 4),
        "rmse": round(float(root_mean_squared_error(yt, yp)), 4),
        "r2": round(float(r2_score(yt, yp)), 4),
        "medae": round(float(median_absolute_error(yt, yp)), 4),
        "within_5_min_pct": round(float(np.mean(abs_err <= 5.0) * 100.0), 2),
        "within_10_min_pct": round(float(np.mean(abs_err <= 10.0) * 100.0), 2),
    }


def compute_grouped_error_breakdown(
    df: pd.DataFrame,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    group_col: str,
    top_n: int = 20,
) -> List[Dict[str, Any]]:
    """Aggregate MAE, RMSE, bias, and sample count across a categorical dimension."""
    tmp = pd.DataFrame(
        {
            group_col: df[group_col].fillna("Unknown").astype(str).to_numpy(),
            "actual": np.asarray(y_true, dtype=np.float64),
            "predicted": np.asarray(y_pred, dtype=np.float64),
        }
    )
    tmp["abs_err"] = np.abs(tmp["actual"] - tmp["predicted"])
    tmp["sq_err"] = (tmp["actual"] - tmp["predicted"]) ** 2
    tmp["residual"] = tmp["actual"] - tmp["predicted"]

    grouped = (
        tmp.groupby(group_col, dropna=False)
        .agg(
            count=("actual", "count"),
            avg_actual=("actual", "mean"),
            avg_predicted=("predicted", "mean"),
            mae=("abs_err", "mean"),
            mse=("sq_err", "mean"),
            mean_bias=("residual", "mean"),
        )
        .reset_index()
    )
    grouped["rmse"] = np.sqrt(grouped["mse"])
    grouped = grouped.sort_values(["mae", "count"], ascending=[False, False]).head(top_n)

    records: List[Dict[str, Any]] = []
    for _, row in grouped.iterrows():
        records.append(
            {
                "group": str(row[group_col]),
                "count": int(row["count"]),
                "avg_actual_min": round(float(row["avg_actual"]), 2),
                "avg_predicted_min": round(float(row["avg_predicted"]), 2),
                "mae": round(float(row["mae"]), 3),
                "rmse": round(float(row["rmse"]), 3),
                "mean_bias_min": round(float(row["mean_bias"]), 3),
            }
        )
    return records


def compute_residual_histogram(y_true: np.ndarray, y_pred: np.ndarray, bins: int = 20) -> List[Dict[str, Any]]:
    """Compute residual (actual - predicted) histogram for validation visualization."""
    residuals = np.clip(np.asarray(y_true, dtype=np.float64) - np.asarray(y_pred, dtype=np.float64), -25.0, 25.0)
    counts, edges = np.histogram(residuals, bins=bins, range=(-25.0, 25.0))
    result: List[Dict[str, Any]] = []
    for i, c in enumerate(counts):
        lo, hi = float(edges[i]), float(edges[i + 1])
        result.append(
            {
                "bin_label": f"{lo:+.0f} to {hi:+.0f}",
                "bin_mid": round((lo + hi) / 2.0, 2),
                "count": int(c),
            }
        )
    return result


def sample_actual_vs_predicted(
    df: pd.DataFrame,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    n_samples: int = 220,
    seed: int = 42,
) -> List[Dict[str, Any]]:
    """Sample validation points for Actual vs Predicted diagnostic scatter plot."""
    n = len(df)
    rng = np.random.default_rng(seed)
    idx = rng.choice(n, size=min(n_samples, n), replace=False)
    samples: List[Dict[str, Any]] = []
    for i in idx:
        samples.append(
            {
                "order_id": str(df.iloc[i]["order_id"]) if "order_id" in df.columns else f"val-{i}",
                "actual_min": round(float(y_true[i]), 2),
                "predicted_min": round(float(y_pred[i]), 2),
                "traffic_level": str(df.iloc[i]["traffic_level"]),
                "is_festival": bool(df.iloc[i]["is_festival"]),
            }
        )
    return samples


def evaluate_festival_distribution_shift(
    eval_df: pd.DataFrame,
    y_pred: np.ndarray,
) -> Dict[str, Any]:
    """Compare model MAE and error patterns across normal vs festival slices."""
    tmp = eval_df.copy()
    tmp["y_pred"] = np.asarray(y_pred, dtype=np.float64)
    tmp["y_true"] = pd.to_numeric(tmp["actual_delivery_time_min"], errors="coerce")
    tmp["distance_band"] = pd.cut(
        tmp["distance_km"],
        bins=[-0.1, 3.0, 7.0, 12.0, 100.0],
        labels=["0-3 km", "3-7 km", "7-12 km", "12+ km"],
    ).astype(str)

    normal_sub = tmp[tmp["eval_slice_type"] == "observed_validation_normal"]
    obs_fest_sub = tmp[tmp["eval_slice_type"] == "observed_validation_festival"]
    sim_fest_sub = tmp[tmp["eval_slice_type"] == "synthetic_festival_stress_shift"]
    all_fest_sub = tmp[tmp["is_festival"] == True]  # noqa: E712

    normal_metrics = compute_regression_metrics(normal_sub["y_true"].to_numpy(), normal_sub["y_pred"].to_numpy())
    obs_fest_metrics = (
        compute_regression_metrics(obs_fest_sub["y_true"].to_numpy(), obs_fest_sub["y_pred"].to_numpy())
        if len(obs_fest_sub) > 0
        else None
    )
    sim_fest_metrics = (
        compute_regression_metrics(sim_fest_sub["y_true"].to_numpy(), sim_fest_sub["y_pred"].to_numpy())
        if len(sim_fest_sub) > 0
        else None
    )
    combined_fest_metrics = compute_regression_metrics(
        all_fest_sub["y_true"].to_numpy(), all_fest_sub["y_pred"].to_numpy()
    )

    def _slice_errors(sub: pd.DataFrame, group_col: str) -> List[Dict[str, Any]]:
        if len(sub) == 0:
            return []
        return compute_grouped_error_breakdown(sub, sub["y_true"].to_numpy(), sub["y_pred"].to_numpy(), group_col, top_n=12)

    delta_obs = (
        round(obs_fest_metrics["mae"] - normal_metrics["mae"], 4) if obs_fest_metrics else None
    )
    delta_sim = (
        round(sim_fest_metrics["mae"] - normal_metrics["mae"], 4) if sim_fest_metrics else None
    )

    return {
        "normal_condition_mae": normal_metrics["mae"],
        "normal_condition_metrics": normal_metrics,
        "observed_festival_metrics": obs_fest_metrics,
        "simulated_festival_shift_metrics": sim_fest_metrics,
        "combined_festival_metrics": combined_fest_metrics,
        "mae_delta_observed_festival": delta_obs,
        "mae_delta_simulated_shift": delta_sim,
        "mae_delta_combined_festival": round(combined_fest_metrics["mae"] - normal_metrics["mae"], 4),
        "error_by_distance_normal": _slice_errors(normal_sub, "distance_band"),
        "error_by_distance_festival": _slice_errors(all_fest_sub, "distance_band"),
        "error_by_traffic_normal": _slice_errors(normal_sub, "traffic_level"),
        "error_by_traffic_festival": _slice_errors(all_fest_sub, "traffic_level"),
        "error_by_zone_festival": _slice_errors(all_fest_sub, "city_zone"),
        "counts": {
            "observed_validation_normal": int(len(normal_sub)),
            "observed_validation_festival": int(len(obs_fest_sub)),
            "synthetic_festival_stress_shift": int(len(sim_fest_sub)),
        },
    }
