"""Train the unified UrduGuard-LLM detector on the combined dataset.

Architecture is deliberately unchanged from UrduGuard / VisGuard-Ur:
character n-gram (2-5) TF-IDF, script-agnostic, + balanced Logistic
Regression. That choice was already validated in both prior projects and
this project's contribution is turning it into a service, not swapping
the model.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "data" / "combined_dataset.csv"
MODEL_PATH = ROOT / "results" / "urduguard_llm_detector.joblib"
METRICS_PATH = ROOT / "results" / "detector_metrics.json"


def make_model() -> tuple[TfidfVectorizer, LogisticRegression]:
    vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(2, 5),
        min_df=1,
        sublinear_tf=True,
    )
    clf = LogisticRegression(class_weight="balanced", max_iter=2500, C=5.0, random_state=42)
    return vectorizer, clf


def train_detector(dataset_path: Path = DATASET_PATH, threshold: float = 0.5) -> dict:
    df = pd.read_csv(dataset_path).drop_duplicates("text").reset_index(drop=True)
    df["y"] = (df["label"] == "adversarial").astype(int)

    X_train, X_test, y_train, y_test = train_test_split(
        df["text"], df["y"], test_size=0.25, random_state=42, stratify=df["y"]
    )

    vectorizer, clf = make_model()
    Xtr = vectorizer.fit_transform(X_train)
    Xte = vectorizer.transform(X_test)
    clf.fit(Xtr, y_train)

    y_pred = clf.predict(Xte)
    y_proba = clf.predict_proba(Xte)[:, 1]

    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test, y_pred, average="binary", zero_division=0
    )
    auc = roc_auc_score(y_test, y_proba) if len(set(y_test)) > 1 else float("nan")

    metrics = {
        "n_total_prompts": int(len(df)),
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "precision": round(float(precision), 4),
        "recall": round(float(recall), 4),
        "f1": round(float(f1), 4),
        "roc_auc": round(float(auc), 4) if auc == auc else None,  # NaN check
        "confusion_matrix": confusion_matrix(y_test, y_pred).tolist(),
        "classification_report": classification_report(
            y_test, y_pred, target_names=["benign", "adversarial"], zero_division=0, output_dict=True
        ),
        "threshold": threshold,
        "note": (
            "Small, hand-authored/template-derived dataset merged from the UrduGuard "
            "and VisGuard-Ur prototypes (122 unique prompts after de-duplication). "
            "Metrics here describe this proof-of-concept, not production performance."
        ),
    }

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"vectorizer": vectorizer, "clf": clf, "threshold": threshold}, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    print(classification_report(y_test, y_pred, target_names=["benign", "adversarial"], zero_division=0))
    print(f"ROC-AUC: {metrics['roc_auc']}")
    print(f"Saved model   -> {MODEL_PATH}")
    print(f"Saved metrics -> {METRICS_PATH}")
    return metrics


if __name__ == "__main__":
    train_detector()
