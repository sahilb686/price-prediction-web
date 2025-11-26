import pandas as pd

from ml.feature_utils import generate_samples_from_prices, samples_to_frame


def test_generate_samples_and_frame_basic():
    # Minimal synthetic data for a single product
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

    samples, feature_names = generate_samples_from_prices(df)
    assert samples, "Expected some training samples"
    assert "current_price" in feature_names
    assert "avg30" in feature_names

    frame = samples_to_frame(samples)
    assert not frame.empty
    assert "label" in frame.columns
    assert frame["label"].isin([0, 1]).all()


