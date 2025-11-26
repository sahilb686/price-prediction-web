## Price Drop Prediction Module

This project extends the existing MERN application with a complete price drop prediction pipeline (data import, feature engineering, ML model, microservice, backend route, frontend badge, cron jobs, and Docker setup).

### 1. Data Import

- Place your training CSV (e.g. `iphone_synthetic_prices.csv`) inside the `ml/` directory.
- Ensure it contains at least: `productId` or `sku`, `date`, `listing_price`, `storage`, `condition`, `ageDays` (or `days_since_release`), `month`, `day_of_week`, `sold_count`.
- Import historical prices into Mongo:

```bash
cd backend/..
MONGODB_URI="mongodb://localhost:27017/cashify" node scripts/import_price_history.js ml/iphone_synthetic_prices.csv
```

### 2. Train the Model

From the project root:

```bash
cd ml
pip install -r requirements.txt
python train_classifier.py
```

This will create `model.joblib`, `model_meta.json`, and `feature_config.json` in `ml/`.

You can also run weekly retraining via:

```bash
chmod +x cron/retrain_weekly.sh
./cron/retrain_weekly.sh
```

### 3. Start Services (Local)

#### MongoDB

Run a local MongoDB instance (or use your existing one) and set `MONGODB_URI` in `.env` for the backend.

#### Backend

```bash
cd backend
npm install
npm run dev
```

#### ML Service

```bash
cd ml
uvicorn service:app --host 0.0.0.0 --port 8000
```

Ensure `ML_SERVICE_URL` in backend `.env` points to `http://localhost:8000/predict/down`.

#### Frontend

```bash
cd client
npm install
npm run dev
```

The frontend will talk to the backend at `http://localhost:3000/api` (configured in `client/src/Api/api.js`).

### 4. Docker Setup

To run Mongo, backend, ML service, and frontend via Docker:

```bash
docker-compose up --build
```

This will expose:

- Backend: `http://localhost:3000`
- ML Service: `http://localhost:8000`
- Frontend: `http://localhost:5173`

### 5. Cron Jobs

- **Daily snapshot** (`cron/daily_snapshot.js`): records current official prices and updates rolling features.

Example (Linux/Mac crontab):

```bash
0 2 * * * cd /path/to/cashify && MONGODB_URI="mongodb://localhost:27017/cashify" node cron/daily_snapshot.js >> daily_snapshot.log 2>&1
```

- **Weekly retrain** (`cron/retrain_weekly.sh`):

```bash
0 3 * * 0 cd /path/to/cashify && ./cron/retrain_weekly.sh >> retrain.log 2>&1
```

### 6. Using the Prediction API

- **ML service**: `POST /predict/down`
  - Request body: `{ "features": { ... }, "threshold": 0.5 }`
  - Response fields: `probability`, `will_go_down`, `threshold`, `modelVersion`, `confidence`, `top_features`, `feature_vector`.

- **Backend**: `GET /api/predict-down/:productId`
  - Computes the last-365-day feature vector from `PriceHistory`, calls ML service, falls back to heuristic when ML is offline, caches results in `Predictions` collection, and returns JSON to the frontend.

### 7. Frontend Badge

The `PredictedDownBadge` React component (`client/src/components/PredictedDownBadge.jsx`) is used inside `ProductDetails` and:

- Calls `/api/predict-down/:productId`.
- Shows probability and a label: **Likely to go down** or **Likely to stay stable**.
- Displays the top 2 contributing features.

### 8. Tests

- **Python (ML)**:

```bash
cd ml
pytest
```

- **Node backend integration**:

```bash
cd backend
npm test
```

This runs the `/api/predict-down` integration test, which exercises the heuristic fallback when ML is offline and verifies the response shape.


