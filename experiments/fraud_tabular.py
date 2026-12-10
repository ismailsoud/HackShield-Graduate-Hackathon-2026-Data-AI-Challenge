"""Experiment: gradient boosting on the Kaggle 'Vehicle Insurance Claim Fraud Detection'
dataset (shivamb/vehicle-claim-fraud-detection, CC0, label FraudFound_P).

Goal: (1) measure how much a tabular model can find, (2) check that the weak
signals used by our rule aggregator (incident soon after policy start) carry
real lift, (3) quantify false positives at a review threshold.

python experiments/fraud_tabular.py   (expects data/raw/fraud/fraud_oracle.csv)
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "raw" / "fraud" / "fraud_oracle.csv"
OUT = ROOT / "results" / "experiments"


def main() -> None:
    df = pd.read_csv(CSV)
    y = df.pop("FraudFound_P").values
    df = df.drop(columns=["PolicyNumber"])
    cat = [c for c in df.columns if df[c].dtype == object]
    for c in cat:
        df[c] = df[c].astype("category")
    X_tr, X_te, y_tr, y_te = train_test_split(df, y, test_size=0.25, stratify=y, random_state=42)
    res: dict = {"dataset": "kaggle shivamb/vehicle-claim-fraud-detection (CC0)", "rows": int(len(df)), "fraud_rate": round(float(y.mean()), 4), "split": "stratified 75/25, seed 42"}

    t = time.perf_counter()
    gbm = LGBMClassifier(n_estimators=400, learning_rate=0.03, num_leaves=31, class_weight="balanced", random_state=42, verbose=-1)
    gbm.fit(X_tr, y_tr)
    p = gbm.predict_proba(X_te)[:, 1]
    res["train_s"] = round(time.perf_counter() - t, 2)
    res["lightgbm"] = {"roc_auc": round(roc_auc_score(y_te, p), 3), "pr_auc": round(average_precision_score(y_te, p), 3)}
    for thr in (0.5, 0.7, 0.85):
        pred = (p >= thr).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_te, pred).ravel()
        res["lightgbm"][f"thr_{thr}"] = {
            "precision": round(precision_score(y_te, pred, zero_division=0), 3),
            "recall": round(recall_score(y_te, pred), 3),
            "f1": round(f1_score(y_te, pred), 3),
            "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
            "review_rate": round(float(pred.mean()), 3),
        }
    imp = sorted(zip(df.columns, gbm.booster_.feature_importance("gain")), key=lambda x: -x[1])[:8]
    res["lightgbm"]["top_features_gain"] = [[k, round(float(v), 1)] for k, v in imp]

    # baseline: logistic regression on one-hot
    Xo = pd.get_dummies(df.astype(str))
    Xo_tr, Xo_te = Xo.loc[X_tr.index], Xo.loc[X_te.index]
    lr = LogisticRegression(max_iter=2000, class_weight="balanced").fit(Xo_tr, y_tr)
    pl = lr.predict_proba(Xo_te)[:, 1]
    res["logreg_baseline"] = {"roc_auc": round(roc_auc_score(y_te, pl), 3), "pr_auc": round(average_precision_score(y_te, pl), 3)}

    # lift of the signals our rule engine uses (incident / claim soon after policy start)
    base = float(y.mean())
    raw = pd.read_csv(CSV)
    lifts = {}
    for col, vals in (("Days_Policy_Accident", ["1 to 7", "8 to 15"]), ("Days_Policy_Claim", ["8 to 15", "15 to 30"]), ("AddressChange_Claim", ["under 6 months", "1 year"])):
        m = raw[col].isin(vals)
        lifts[f"{col} in {vals}"] = {"n": int(m.sum()), "fraud_rate": round(float(raw.loc[m, "FraudFound_P"].mean()), 3), "lift_vs_base": round(float(raw.loc[m, "FraudFound_P"].mean()) / base, 2)}
    res["signal_lift"] = lifts
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "fraud_tabular.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    np.random.seed(42)
    main()
