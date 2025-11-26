import json
from dataclasses import dataclass
from typing import List, Dict, Any, Tuple

import numpy as np
import pandas as pd


HISTORY_DAYS = 365
FUTURE_DAYS = 90
DROP_PCT = 0.03


@dataclass
class Sample:
    features: Dict[str, Any]
    label: int
    as_of_date: pd.Timestamp


def encode_condition(condition: str) -> int:
    if not isinstance(condition, str):
        return 0
    mapping = {
        "poor": 0,
        "fair": 1,
        "good": 2,
        "like_new": 3,
        "new": 4,
    }
    return mapping.get(condition.lower(), 0)


def compute_slope(y: np.ndarray, x: np.ndarray) -> float:
    if len(y) < 2:
        return 0.0
    x_mean = x.mean()
    y_mean = y.mean()
    num = ((x - x_mean) * (y - y_mean)).sum()
    den = ((x - x_mean) ** 2).sum()
    if den == 0:
        return 0.0
    return float(num / den)


def generate_samples_from_prices(df: pd.DataFrame) -> Tuple[List[Sample], List[str]]:
    """
    Given a DataFrame with columns at least:
      productId/sku, date, listing_price, storage, condition,
      avg7, avg30, avg90, vol30, ageDays, month, day_of_week, sold_count
    generate supervised samples with 365 days of history and 90-day future window.
    """
    df = df.copy()
    # Normalize column names
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
    elif "Date" in df.columns:
        df["date"] = pd.to_datetime(df["Date"])
    else:
        raise ValueError("Input CSV must have a 'date' or 'Date' column")

    if "productId" in df.columns:
        group_key = "productId"
    elif "sku" in df.columns:
        group_key = "sku"
    else:
        group_key = "product"  # fallback if user adds their own column

    if group_key not in df.columns:
        df[group_key] = "default"

    df = df.sort_values(["date"])

    samples: List[Sample] = []

    for _, g in df.groupby(group_key):
        g = g.sort_values("date").reset_index(drop=True)
        dates = g["date"].values
        prices = g["listing_price"].astype(float).values

        for idx in range(len(g)):
            as_of = g.loc[idx, "date"]
            history_start = as_of - pd.Timedelta(days=HISTORY_DAYS)
            future_end = as_of + pd.Timedelta(days=FUTURE_DAYS)

            hist_mask = (g["date"] > history_start) & (g["date"] <= as_of)
            fut_mask = (g["date"] > as_of) & (g["date"] <= future_end)

            hist = g.loc[hist_mask]
            fut = g.loc[fut_mask]

            if hist.empty or fut.empty:
                continue

            current_price = float(hist.iloc[-1]["listing_price"])

            # Label: did price drop by at least 3% in next 90 days?
            fut_min = float(fut["listing_price"].min())
            label = int(fut_min <= (1.0 - DROP_PCT) * current_price)

            # Features from history up to t
            def rolling_subset(window_days: int) -> pd.DataFrame:
                cutoff = as_of - pd.Timedelta(days=window_days)
                return hist[hist["date"] >= cutoff]

            def mean_price(window_days: int) -> float:
                sub = rolling_subset(window_days)
                return float(sub["listing_price"].mean()) if not sub.empty else np.nan

            avg7 = mean_price(7)
            avg30 = mean_price(30)
            avg90 = mean_price(90)

            sub30 = rolling_subset(30)
            vol30 = float(sub30["listing_price"].std()) if len(sub30) > 1 else np.nan

            def slope_for_window(window_days: int) -> float:
                sub = rolling_subset(window_days)
                if len(sub) < 2:
                    return 0.0
                x_days = (
                    sub["date"].astype("int64") // 10**9 / (60 * 60 * 24)
                ).to_numpy()
                y_price = sub["listing_price"].astype(float).to_numpy()
                return compute_slope(y_price, x_days)

            slope30 = slope_for_window(30)
            slope90 = slope_for_window(90)

            price_change_30 = 0.0
            if not sub30.empty:
                first_price_30 = float(sub30.iloc[0]["listing_price"])
                if first_price_30 > 0:
                    price_change_30 = (current_price - first_price_30) / first_price_30

            day_of_week = int(as_of.dayofweek)
            month = int(as_of.month)

            age_col = None
            if "ageDays" in hist.columns:
                age_col = "ageDays"
            elif "days_since_release" in hist.columns:
                age_col = "days_since_release"
            days_since_release = (
                float(hist.iloc[-1][age_col]) if age_col is not None else np.nan
            )

            storage = float(hist.iloc[-1]["storage"]) if "storage" in hist.columns else np.nan

            condition_encoded = encode_condition(
                hist.iloc[-1]["condition"] if "condition" in hist.columns else None
            )

            sold_count_avg30 = np.nan
            if "sold_count" in hist.columns:
                sub_sold = sub30[sub30["sold_count"].notnull()]
                if not sub_sold.empty:
                    sold_count_avg30 = float(sub_sold["sold_count"].mean())

            feature_dict: Dict[str, Any] = {
                "current_price": current_price,
                "avg7": avg7,
                "avg30": avg30,
                "avg90": avg90,
                "vol30": vol30,
                "slope30": slope30,
                "slope90": slope90,
                "price_change_30": float(price_change_30),
                "day_of_week": day_of_week,
                "month": month,
                "days_since_release": days_since_release,
                "storage": storage,
                "condition_encoded": condition_encoded,
                "sold_count_avg30": sold_count_avg30,
            }

            samples.append(Sample(features=feature_dict, label=label, as_of_date=as_of))

    feature_names = list(samples[0].features.keys()) if samples else []
    return samples, feature_names


def samples_to_frame(samples: List[Sample]) -> pd.DataFrame:
    rows = []
    for s in samples:
        row = dict(s.features)
        row["label"] = s.label
        row["as_of_date"] = s.as_of_date
        rows.append(row)
    return pd.DataFrame(rows)


def save_feature_config(path: str, feature_names: List[str]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"features": feature_names}, f, indent=2)



