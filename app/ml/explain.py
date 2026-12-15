"""Model explainability: global feature importance, permutation importance, and TreeSHAP."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
import shap
from catboost import CatBoostRegressor, Pool
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error

from app.ml.features import CATEGORICAL_FEATURES, FEATURE_DISPLAY_NAMES, MODEL_FEATURE_COLUMNS
from app.schemas.prediction import FeatureContribution


def compute_catboost_global_importance(
    model: CatBoostRegressor,
    val_features: pd.DataFrame,
    y_val: np.ndarray,
    seed: int = 42,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Compute CatBoost native feature importance and MAE permutation importance on validation."""
    raw_imp = model.get_feature_importance(type="PredictionValuesChange")
    total = float(np.sum(raw_imp)) or 1.0
    global_items = [
        {
            "feature": fname,
            "display_name": FEATURE_DISPLAY_NAMES.get(fname, fname),
            "importance_pct": round(100.0 * float(val) / total, 2),
        }
        for fname, val in zip(MODEL_FEATURE_COLUMNS, raw_imp)
    ]
    global_items.sort(key=lambda x: x["importance_pct"], reverse=True)

    # Permutation importance on up to 12,000 validation rows for bounded CPU cost
    sample_n = min(12000, len(val_features))
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(val_features), size=sample_n, replace=False)
    x_sub = val_features.iloc[idx].reset_index(drop=True)
    y_sub = np.asarray(y_val, dtype=np.float64)[idx]

    base_mae = float(mean_absolute_error(y_sub, model.predict(x_sub)))
    perm_items: List[Dict[str, Any]] = []
    for col in MODEL_FEATURE_COLUMNS:
        deltas: List[float] = []
        for _ in range(4):
            x_perm = x_sub.copy()
            x_perm[col] = rng.permutation(x_perm[col].to_numpy())
            perm_mae = float(mean_absolute_error(y_sub, model.predict(x_perm)))
            deltas.append(perm_mae - base_mae)
        mean_delta = float(np.mean(deltas))
        std_delta = float(np.std(deltas))
        perm_items.append(
            {
                "feature": col,
                "display_name": FEATURE_DISPLAY_NAMES.get(col, col),
                "mae_increase_min": round(mean_delta, 4),
                "std_min": round(std_delta, 4),
            }
        )
    perm_items.sort(key=lambda x: x["mae_increase_min"], reverse=True)
    return global_items, perm_items


def compute_rf_global_importance(
    rf_model: Any,
    rf_preprocessor: Any,
    rf_feature_names: List[str],
    val_engineered: pd.DataFrame,
    y_val: np.ndarray,
    seed: int = 42,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Compute aggregated RF feature importance and permutation importance."""
    # Aggregate OHE feature importances back to canonical feature names
    agg_imp: Dict[str, float] = {f: 0.0 for f in MODEL_FEATURE_COLUMNS}
    for name, val in zip(rf_feature_names, rf_model.feature_importances_):
        matched = None
        for canon in sorted(MODEL_FEATURE_COLUMNS, key=len, reverse=True):
            if name == canon or name.startswith(f"{canon}_"):
                matched = canon
                break
        if matched:
            agg_imp[matched] += float(val)

    total = sum(agg_imp.values()) or 1.0
    global_items = [
        {
            "feature": fname,
            "display_name": FEATURE_DISPLAY_NAMES.get(fname, fname),
            "importance_pct": round(100.0 * val / total, 2),
        }
        for fname, val in agg_imp.items()
    ]
    global_items.sort(key=lambda x: x["importance_pct"], reverse=True)

    sample_n = min(8000, len(val_engineered))
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(val_engineered), size=sample_n, replace=False)
    x_sub = val_engineered.iloc[idx].reset_index(drop=True)
    y_sub = np.asarray(y_val, dtype=np.float64)[idx]

    class _RFWrapper:
        def fit(self, X, y):  # noqa: D401
            return self

        def predict(self, X):
            return rf_model.predict(rf_preprocessor.transform(X))

    perm = permutation_importance(
        _RFWrapper(),
        x_sub,
        y_sub,
        scoring="neg_mean_absolute_error",
        n_repeats=3,
        random_state=seed,
        n_jobs=1,
    )
    perm_items = [
        {
            "feature": col,
            "display_name": FEATURE_DISPLAY_NAMES.get(col, col),
            "mae_increase_min": round(float(m), 4),
            "std_min": round(float(s), 4),
        }
        for col, m, s in zip(MODEL_FEATURE_COLUMNS, perm.importances_mean, perm.importances_std)
    ]
    perm_items.sort(key=lambda x: x["mae_increase_min"], reverse=True)
    return global_items, perm_items


def explain_single_prediction(
    model_bundle: Dict[str, Any],
    transformed_row: pd.DataFrame,
    raw_display_row: Dict[str, Any],
    predicted_min: float,
) -> Tuple[float, str, List[FeatureContribution], str]:
    """Compute genuine per-order SHAP feature contributions and grounded summary."""
    model_name = model_bundle["selected_model"]
    model = model_bundle["model"]

    if model_name == "CatBoost":
        pool = Pool(transformed_row, cat_features=CATEGORICAL_FEATURES)
        # CatBoost exact TreeSHAP: shape (1, n_features + 1), last element is expected base value
        shap_matrix = model.get_feature_importance(pool, type="ShapValues")
        shap_vals = shap_matrix[0, :-1]
        base_value = float(shap_matrix[0, -1])
        method = "catboost_exact_treeshap"
        feature_list = list(transformed_row.columns)
    else:
        preproc = model_bundle["rf_preprocessor"]
        mat = preproc.transform(transformed_row)
        explainer = shap.TreeExplainer(model)
        sv = np.asarray(explainer.shap_values(mat))[0]
        base_value = float(np.atleast_1d(explainer.expected_value)[0])
        rf_names = model_bundle["rf_feature_names"]
        agg: Dict[str, float] = {f: 0.0 for f in MODEL_FEATURE_COLUMNS}
        for name, val in zip(rf_names, sv):
            for canon in sorted(MODEL_FEATURE_COLUMNS, key=len, reverse=True):
                if name == canon or name.startswith(f"{canon}_"):
                    agg[canon] += float(val)
                    break
        feature_list = list(MODEL_FEATURE_COLUMNS)
        shap_vals = np.array([agg[f] for f in feature_list], dtype=np.float64)
        method = "shap_tree_explainer"

    contributions: List[FeatureContribution] = []
    for fname, c_val in zip(feature_list, shap_vals):
        c_float = round(float(c_val), 3)
        raw_val = raw_display_row.get(fname, transformed_row.iloc[0][fname])
        if isinstance(raw_val, float):
            val_str = f"{raw_val:.2f}"
        else:
            val_str = str(raw_val)

        if c_float > 0.15:
            direction = "increases_delay"
        elif c_float < -0.15:
            direction = "reduces_delay"
        else:
            direction = "neutral"

        contributions.append(
            FeatureContribution(
                feature=fname,
                display_name=FEATURE_DISPLAY_NAMES.get(fname, fname),
                value=val_str,
                contribution_min=c_float,
                direction=direction,
            )
        )

    contributions.sort(key=lambda item: abs(item.contribution_min), reverse=True)
    summary = _build_grounded_summary(predicted_min, base_value, contributions)
    return round(base_value, 2), method, contributions, summary


def _build_grounded_summary(
    predicted_min: float,
    base_value: float,
    contributions: List[FeatureContribution],
) -> str:
    """Synthesize an evidence-backed narrative directly from actual SHAP contributions."""
    positive = [c for c in contributions if c.contribution_min > 0.35][:3]
    negative = [c for c in contributions if c.contribution_min < -0.35][:2]

    delta = predicted_min - base_value
    if delta >= 2.0 and positive:
        drivers = ", ".join(f"{c.display_name} ({c.value}, {c.contribution_min:+.1f} min)" for c in positive)
        text = f"Predicted duration ({predicted_min:.1f} min) is above the baseline ({base_value:.1f} min) primarily due to {drivers}."
    elif delta <= -2.0 and negative:
        drivers = ", ".join(f"{c.display_name} ({c.value}, {c.contribution_min:+.1f} min)" for c in negative)
        text = f"Predicted duration ({predicted_min:.1f} min) is faster than the baseline ({base_value:.1f} min), led by {drivers}."
    else:
        top = contributions[:3]
        drivers = ", ".join(f"{c.display_name} ({c.contribution_min:+.1f} min)" for c in top)
        text = f"Predicted duration ({predicted_min:.1f} min) tracks near the baseline ({base_value:.1f} min), shaped by {drivers}."

    if delta >= 2.0 and negative:
        offset = ", ".join(f"{c.display_name} ({c.contribution_min:+.1f} min)" for c in negative[:1])
        text += f" Partially offset by {offset}."
    return text
