from __future__ import annotations

from typing import Any

import numpy as np

try:
    import xgboost as xgb
except Exception:  # pragma: no cover - keeps the app usable when ML is absent
    xgb = None


LABELS = ["Healthy", "Needs Attention", "At Risk"]
FEATURE_NAMES = [
    "gross_profit_margin",
    "net_profit_margin",
    "current_ratio",
    "debt_to_equity_ratio",
    "working_capital",
    "operating_cash_flow",
    "current_assets",
    "current_liabilities",
]
MIN_HISTORY_POINTS = 6


def _build_default_training_data() -> tuple[np.ndarray, np.ndarray]:
    rows = [
        [42.0, 18.0, 2.8, 0.8, 1200.0, 38000.0, 5400.0, 1900.0, 0],
        [36.0, 12.0, 2.2, 1.1, 650.0, 20000.0, 4100.0, 1700.0, 1],
        [22.0, 4.0, 1.5, 2.4, -110.0, -18000.0, 3100.0, 2100.0, 2],
        [48.0, 20.0, 3.4, 0.6, 1500.0, 44000.0, 6100.0, 1600.0, 0],
        [30.0, 9.0, 1.8, 1.8, 150.0, 5000.0, 3400.0, 1900.0, 1],
        [18.0, 1.0, 0.9, 3.2, -350.0, -40000.0, 2700.0, 3000.0, 2],
        [40.0, 15.0, 2.5, 1.0, 890.0, 26000.0, 4700.0, 1800.0, 1],
        [45.0, 17.0, 2.9, 0.9, 1200.0, 33000.0, 5200.0, 1700.0, 0],
        [27.0, 6.0, 1.2, 2.6, -200.0, -22000.0, 2800.0, 2400.0, 2],
    ]
    features = np.array([row[:-1] for row in rows], dtype=float)
    labels = np.array([row[-1] for row in rows], dtype=int)
    return features, labels


def build_feature_vector(metrics: dict[str, Any]) -> dict[str, float]:
    return {
        "gross_profit_margin": float(metrics.get("gross_profit_margin", 0.0)),
        "net_profit_margin": float(metrics.get("net_profit_margin", 0.0)),
        "current_ratio": float(metrics.get("current_ratio", 0.0)),
        "debt_to_equity_ratio": float(metrics.get("debt_to_equity_ratio", 0.0)),
        "working_capital": float(metrics.get("working_capital", 0.0)),
        "operating_cash_flow": float(metrics.get("operating_cash_flow", 0.0)),
        "current_assets": float(metrics.get("current_assets", 0.0)),
        "current_liabilities": float(metrics.get("current_liabilities", 0.0)),
    }


def _extract_feature_row(metrics: dict[str, Any]) -> np.ndarray:
    values = [build_feature_vector(metrics)[name] for name in FEATURE_NAMES]
    return np.array(values, dtype=float).reshape(1, -1)


def _build_history_dataset(history: list[dict[str, Any]] | None) -> tuple[np.ndarray, np.ndarray] | None:
    if not history or len(history) < MIN_HISTORY_POINTS:
        return None

    rows = []
    labels = []
    for snapshot in history:
        vector = build_feature_vector(snapshot)
        rows.append([float(vector[name]) for name in FEATURE_NAMES])
        score = snapshot.get("target_label")
        if score is None:
            score = snapshot.get("health_label")
        if score is None:
            continue
        if score == "Healthy":
            labels.append(0)
        elif score == "Needs Attention":
            labels.append(1)
        else:
            labels.append(2)

    if len(rows) < MIN_HISTORY_POINTS or len(labels) < MIN_HISTORY_POINTS:
        return None

    return np.array(rows, dtype=float), np.array(labels, dtype=int)


def _build_model(history: list[dict[str, Any]] | None = None) -> Any:
    if xgb is None:
        raise ModuleNotFoundError("xgboost is not installed")

    dataset = _build_history_dataset(history)
    if dataset is None:
        dataset = _build_default_training_data()

    features, labels = dataset
    train_matrix = xgb.DMatrix(features, label=labels)
    params = {
        "objective": "multi:softprob",
        "num_class": 3,
        "eta": 0.2,
        "max_depth": 3,
        "seed": 42,
    }
    model = xgb.train(params, train_matrix, num_boost_round=80)
    return model


def predict_financial_health(metrics: dict[str, Any], history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    feature_vector = build_feature_vector(metrics)
    history_ready = bool(history and len(history) >= MIN_HISTORY_POINTS)

    if xgb is None:
        return {
            "available": False,
            "status": "fallback",
            "model": "xgboost",
            "prediction": "Needs Attention",
            "confidence": 0.0,
            "message": "XGBoost is not installed. The rule-based financial-health analysis remains the primary decision engine.",
            "training_samples": 0,
            "history_points": len(history or []),
            "fallback_used": True,
            "features": feature_vector,
        }

    try:
        model = _build_model(history)
    except Exception:
        return {
            "available": False,
            "status": "fallback",
            "model": "xgboost",
            "prediction": "Needs Attention",
            "confidence": 0.0,
            "message": "AI model could not be trained from the available data. The rule-based health analysis remains active.",
            "training_samples": 0,
            "history_points": len(history or []),
            "fallback_used": True,
            "features": feature_vector,
        }

    feature_row = _extract_feature_row(metrics)
    probabilities = model.predict(xgb.DMatrix(feature_row))
    prediction_index = int(np.argmax(probabilities[0]))
    prediction = LABELS[prediction_index]
    confidence = float(probabilities[0][prediction_index])

    return {
        "available": True,
        "status": "ready" if history_ready else "fallback",
        "model": "xgboost",
        "prediction": prediction,
        "confidence": round(confidence, 3),
        "message": "AI forecast generated from the current financial ratio profile and historical performance patterns." if history_ready else "AI model is in starter mode using the default baseline pattern set until the business has enough historical periods.",
        "training_samples": len(_build_default_training_data()[0]) if not history_ready else len(_build_history_dataset(history)[0]),
        "history_points": len(history or []),
        "fallback_used": not history_ready,
        "features": feature_vector,
    }
