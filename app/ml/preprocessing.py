"""Preprocessing pipelines for Random Forest and CatBoost models."""

from __future__ import annotations

from typing import List, Tuple

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from app.ml.features import (
    CATEGORICAL_FEATURES,
    ENGINEERED_NUMERIC_FEATURES,
    MODEL_FEATURE_COLUMNS,
    RAW_NUMERIC_FEATURES,
    assert_no_leakage_columns,
    compute_engineered_features,
)

NUMERIC_MODEL_FEATURES: List[str] = RAW_NUMERIC_FEATURES + ENGINEERED_NUMERIC_FEATURES


def build_rf_preprocessor() -> ColumnTransformer:
    """Build scikit-learn ColumnTransformer for tree-based baselines."""
    assert_no_leakage_columns(MODEL_FEATURE_COLUMNS)
    num_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
        ]
    )
    cat_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="constant", fill_value="Unknown")),
            (
                "encoder",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False, max_categories=40),
            ),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", num_pipe, NUMERIC_MODEL_FEATURES),
            ("cat", cat_pipe, CATEGORICAL_FEATURES),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )


class CatBoostTabularPreprocessor:
    """Deterministic preprocessor matching CatBoost categorical + imputed numeric inputs."""

    def __init__(self, default_baseline_min: float = 26.0) -> None:
        self.default_baseline_min = float(default_baseline_min)
        self.numeric_medians_: dict[str, float] = {}
        self.feature_names_: List[str] = list(MODEL_FEATURE_COLUMNS)
        self.cat_features_: List[str] = list(CATEGORICAL_FEATURES)

    def fit(self, raw_df: pd.DataFrame) -> "CatBoostTabularPreprocessor":
        assert_no_leakage_columns(self.feature_names_)
        feat_df = compute_engineered_features(raw_df, default_baseline_min=self.default_baseline_min)
        self.numeric_medians_ = {}
        for col in NUMERIC_MODEL_FEATURES:
            med = float(pd.to_numeric(feat_df[col], errors="coerce").median())
            self.numeric_medians_[col] = med if np.isfinite(med) else self.default_baseline_min
        return self

    def transform(self, raw_df: pd.DataFrame) -> pd.DataFrame:
        feat_df = compute_engineered_features(raw_df, default_baseline_min=self.default_baseline_min).copy()
        for col in NUMERIC_MODEL_FEATURES:
            med = self.numeric_medians_.get(col, self.default_baseline_min)
            feat_df[col] = pd.to_numeric(feat_df[col], errors="coerce").fillna(med).astype("float64")
        for col in CATEGORICAL_FEATURES:
            feat_df[col] = feat_df[col].fillna("Unknown").astype(str)
        return feat_df[self.feature_names_]

    def fit_transform(self, raw_df: pd.DataFrame) -> pd.DataFrame:
        return self.fit(raw_df).transform(raw_df)


def prepare_rf_matrices(
    train_raw: pd.DataFrame,
    val_raw: pd.DataFrame,
    default_baseline_min: float,
) -> Tuple[ColumnTransformer, np.ndarray, np.ndarray, List[str]]:
    """Fit RF ColumnTransformer on train features only and transform train + val."""
    x_train_feat = compute_engineered_features(train_raw, default_baseline_min=default_baseline_min)
    x_val_feat = compute_engineered_features(val_raw, default_baseline_min=default_baseline_min)
    preproc = build_rf_preprocessor()
    x_train_mat = preproc.fit_transform(x_train_feat)
    x_val_mat = preproc.transform(x_val_feat)
    out_names = list(preproc.get_feature_names_out())
    return preproc, x_train_mat, x_val_mat, out_names
