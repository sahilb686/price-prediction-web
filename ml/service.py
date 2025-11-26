import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "model.joblib"
META_PATH = ROOT / "model_meta.json"
FEATURE_CONFIG_PATH = ROOT / "feature_config.json"


class PredictRequest(BaseModel):
    productId: Optional[str] = Field(
        default=None,
        description="Optional productId (not used directly by model, for logging only)",
    )
    features: Dict[str, Any] = Field(
        default_factory=dict,
        description="Feature dictionary matching training features",
    )
    threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Decision threshold for will_go_down",
    )


class PredictResponse(BaseModel):
    probability: float
    will_go_down: bool
    threshold: float
    modelVersion: str
    confidence: float
    top_features: List[str]
    feature_vector: Dict[str, Any]


app = FastAPI(title="Price Drop Prediction Service")

model = None
model_meta: Dict[str, Any] = {}
feature_names: List[str] = []


def load_model():
    global model, model_meta, feature_names
    if not MODEL_PATH.exists() or not META_PATH.exists():
        raise RuntimeError("Model or metadata not found. Run train_classifier.py first.")
    model = joblib.load(MODEL_PATH)
    with open(META_PATH, "r", encoding="utf-8") as f:
        model_meta = json.load(f)
    if FEATURE_CONFIG_PATH.exists():
        with open(FEATURE_CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            feature_names = cfg.get("features", [])
    else:
        feature_names = model_meta.get("features", [])


@app.on_event("startup")
def on_startup():
    load_model()


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_loaded": model is not None,
        "modelVersion": model_meta.get("modelVersion"),
    }


@app.post("/predict/down", response_model=PredictResponse)
def predict_down(req: PredictRequest):
    if model is None:
        raise HTTPException(status_code=500, detail="Model not loaded")

    # Ensure features cover all required names, fill missing with 0.
    vec = {}
    for name in feature_names:
        value = req.features.get(name, 0.0)
        if value is None:
            value = 0.0
        vec[name] = float(value)

    X = np.array([[vec[name] for name in feature_names]], dtype=float)
    proba = float(model.predict_proba(X)[0, 1])
    will_go_down = proba >= req.threshold

    # Feature importance
    top_features: List[str] = []
    try:
        importances = getattr(model, "feature_importances_", None)
        if importances is not None and len(importances) == len(feature_names):
            pairs = sorted(
                zip(feature_names, importances), key=lambda x: x[1], reverse=True
            )
            top_features = [name for name, _ in pairs[:2]]
    except Exception:  # pragma: no cover - importance is optional
        top_features = feature_names[:2]

    return PredictResponse(
        probability=proba,
        will_go_down=will_go_down,
        threshold=req.threshold,
        modelVersion=model_meta.get("modelVersion", "unknown"),
        confidence=proba,
        top_features=top_features,
        feature_vector=vec,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)


