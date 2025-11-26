from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from ml import train_classifier
from ml.service import app, load_model, MODEL_PATH, META_PATH


def test_training_produces_model_and_meta(tmp_path, monkeypatch):
    # Use a small synthetic dataset for fast training
    dates = pd.date_range("2024-01-01", periods=500, freq="D")
    df = pd.DataFrame(
        {
            "productId": ["p1"] * len(dates),
            "date": dates,
            "listing_price": [1000 - i * 0.5 for i in range(len(dates))],
            "storage": [128] * len(dates),
            "condition": ["good"] * len(dates),
            "ageDays": list(range(len(dates))),
            "month": [d.month for d in dates],
            "day_of_week": [d.dayofweek for d in dates],
            "sold_count": [10] * len(dates),
        }
    )
    csv_path = tmp_path / "prices.csv"
    df.to_csv(csv_path, index=False)

    monkeypatch.setenv("PRICE_HISTORY_CSV", str(csv_path))

    train_classifier.main()

    assert MODEL_PATH.exists()
    assert META_PATH.exists()


def test_service_predict_endpoint(monkeypatch):
    # Ensure model is loaded
    load_model()

    client = TestClient(app)
    req = {
      "features": {
        "current_price": 1000,
        "avg7": 995,
        "avg30": 990,
        "avg90": 980,
        "vol30": 5,
        "slope30": -1,
        "slope90": -0.5,
        "price_change_30": -0.02,
        "day_of_week": 2,
        "month": 5,
        "days_since_release": 180,
        "storage": 128,
        "condition_encoded": 2,
        "sold_count_avg30": 8
      },
      "threshold": 0.5
    }
    resp = client.post("/predict/down", json=req)
    assert resp.status_code == 200
    data = resp.json()
    assert "probability" in data
    assert "will_go_down" in data
    assert "modelVersion" in data
    assert "top_features" in data
    assert "feature_vector" in data


