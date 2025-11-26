"""
Training script for price drop prediction.

Uses iphone_synthetic_prices.csv as input, generates labels, trains an XGBoost
binary classifier with chronological split, and saves:
  - model.joblib
  - model_meta.json (with training dates, feature names, label definition, metrics)
"""

import json
import os
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn import metrics
from xgboost import XGBClassifier

from feature_utils import (
    generate_samples_from_prices,
    samples_to_frame,
    save_feature_config,
    HISTORY_DAYS,
    FUTURE_DAYS,
    DROP_PCT,
)


ROOT = Path(__file__).resolve().parent
DATA_CSV = os.environ.get(
    "PRICE_HISTORY_CSV", str(ROOT / "iphone_synthetic_prices.csv")
)
MODEL_PATH = ROOT / "model.joblib"
META_PATH = ROOT / "model_meta.json"
FEATURE_CONFIG_PATH = ROOT / "feature_config.json"


def main() -> None:
    print(f"Loading data from {DATA_CSV}")
    df = pd.read_csv(DATA_CSV)

    samples, feature_names = generate_samples_from_prices(df)
    if not samples:
        raise RuntimeError("No training samples generated from price history CSV")

    frame = samples_to_frame(samples)
    frame = frame.dropna(subset=feature_names)

    X = frame[feature_names].to_numpy(dtype=float)
    y = frame["label"].to_numpy(dtype=int)

    # Chronological split: earliest 80% train, latest 20% validation.
    frame = frame.sort_values("as_of_date").reset_index(drop=True)
    n = len(frame)
    split_idx = int(0.8 * n)
    train_idx = frame.index[:split_idx]
    val_idx = frame.index[split_idx:]

    X_train = frame.loc[train_idx, feature_names].to_numpy(dtype=float)
    y_train = frame.loc[train_idx, "label"].to_numpy(dtype=int)
    X_val = frame.loc[val_idx, feature_names].to_numpy(dtype=float)
    y_val = frame.loc[val_idx, "label"].to_numpy(dtype=int)

    print(f"Training samples: {len(X_train)}, validation samples: {len(X_val)}")

    model = XGBClassifier(
        n_estimators=300,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        objective="binary:logistic",
        eval_metric="logloss",
        n_jobs=4,
        random_state=42,
    )

    model.fit(X_train, y_train)

    val_proba = model.predict_proba(X_val)[:, 1]
    val_pred = (val_proba >= 0.5).astype(int)

    roc_auc = metrics.roc_auc_score(y_val, val_proba)
    precision = metrics.precision_score(y_val, val_pred, zero_division=0)
    recall = metrics.recall_score(y_val, val_pred, zero_division=0)
    f1 = metrics.f1_score(y_val, val_pred, zero_division=0)
    acc = metrics.accuracy_score(y_val, val_pred)

    metrics_dict = {
        "roc_auc": float(roc_auc),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "accuracy": float(acc),
        "n_train": int(len(X_train)),
        "n_val": int(len(X_val)),
    }

    print("Validation metrics:", metrics_dict)

    joblib.dump(model, MODEL_PATH)
    print(f"Saved model to {MODEL_PATH}")

    save_feature_config(str(FEATURE_CONFIG_PATH), feature_names)

    model_version = datetime.utcnow().strftime("price-drop-xgb-%Y%m%d-%H%M%S")

    meta = {
        "modelVersion": model_version,
        "label_definition": {
            "history_days": HISTORY_DAYS,
            "future_days": FUTURE_DAYS,
            "drop_pct": DROP_PCT,
            "description": "1 if future minimum price within next 90 days is at least 3% lower than current listing_price, else 0.",
        },
        "features": feature_names,
        "metrics": metrics_dict,
        "data_source": str(DATA_CSV),
        "training_time_utc": datetime.utcnow().isoformat() + "Z",
        "train_date_range": {
            "min": frame["as_of_date"].min().isoformat(),
            "max": frame["as_of_date"].max().isoformat(),
        },
    }

    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(f"Saved model metadata to {META_PATH}")


if __name__ == "__main__":
    main()


