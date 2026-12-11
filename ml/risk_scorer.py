import os
import numpy as np
import pandas as pd
from sklearn.metrics import classification_report, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

from ml.features import FEATURE_COLUMNS, extract_account_features

DEFAULT_MODEL_PATH = os.path.join("ml", "xgb_model.json")


def train_and_save_model(
    tx_df: pd.DataFrame,
    accounts_df: pd.DataFrame,
    model_path: str = DEFAULT_MODEL_PATH,
) -> tuple[XGBClassifier, dict[str, float]]:
    """Train XGBClassifier on extracted account features and save to model_path."""
    features_df = extract_account_features(tx_df, accounts_df)
    if "is_suspicious" not in features_df.columns:
        raise ValueError("accounts_df must contain 'ground_truth_label' so 'is_suspicious' can be built.")

    X = features_df[FEATURE_COLUMNS].astype(float)
    y = features_df["is_suspicious"].astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    pos_count = int((y_train == 1).sum())
    neg_count = int((y_train == 0).sum())
    scale_pos_weight = float(neg_count) / float(max(pos_count, 1))

    model = XGBClassifier(
        n_estimators=150,
        max_depth=4,
        learning_rate=0.08,
        subsample=0.85,
        colsample_bytree=0.85,
        scale_pos_weight=scale_pos_weight,
        eval_metric="logloss",
        random_state=42,
        n_jobs=4,
    )
    model.fit(X_train, y_train)

    y_prob = model.predict_proba(X_test)[:, 1]
    y_pred = (y_prob >= 0.5).astype(int)

    metrics = {
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4) if len(np.unique(y_test)) > 1 else 0.0,
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
    }

    os.makedirs(os.path.dirname(model_path) or ".", exist_ok=True)
    model.save_model(model_path)

    print("=== ARGUS XGBOOST RISK SCORER METRICS (TEST SPLIT) ===")
    print(f"ROC-AUC   : {metrics['roc_auc']}")
    print(f"Precision : {metrics['precision']}")
    print(f"Recall    : {metrics['recall']}")
    print(f"F1-Score  : {metrics['f1']}")
    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, target_names=["normal", "suspicious"], zero_division=0))

    return model, metrics


def load_risk_model(model_path: str = DEFAULT_MODEL_PATH) -> XGBClassifier:
    """Load a saved XGBoost model from disk."""
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Model file not found at '{model_path}'. Train it first.")
    model = XGBClassifier()
    model.load_model(model_path)
    return model


def predict_risk_score(
    tx_df: pd.DataFrame,
    accounts_df: pd.DataFrame | None = None,
    model_path: str = DEFAULT_MODEL_PATH,
    model: XGBClassifier | None = None,
    features_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Return a DataFrame with account_id, risk_probability (0-1), and risk_score (0-100)."""
    if features_df is None:
        features_df = extract_account_features(tx_df, accounts_df)
    if features_df.empty:
        return pd.DataFrame(columns=["account_id", "risk_probability", "risk_score", "risk_tier"])

    clf = model if model is not None else load_risk_model(model_path)
    X = features_df[FEATURE_COLUMNS].astype(float)
    probs = clf.predict_proba(X)[:, 1]
    scores = np.clip(np.round(probs * 100.0, 2), 0.0, 100.0)

    tiers = np.where(scores >= 75.0, "HIGH", np.where(scores >= 40.0, "MEDIUM", "LOW"))

    result = pd.DataFrame({
        "account_id": features_df["account_id"],
        "risk_probability": np.round(probs, 4),
        "risk_score": scores,
        "risk_tier": tiers,
    })
    return result.sort_values(by="risk_score", ascending=False).reset_index(drop=True)


if __name__ == "__main__":
    tx = pd.read_csv("data/transactions.csv")
    acc = pd.read_csv("data/accounts.csv")

    trained_model, _ = train_and_save_model(tx, acc, DEFAULT_MODEL_PATH)
    scored = predict_risk_score(tx, acc, DEFAULT_MODEL_PATH, model=trained_model)

    print(f"Saved model to: {DEFAULT_MODEL_PATH}")
    print("\nTop 10 highest-risk accounts:")
    print(scored.head(10).to_string(index=False))