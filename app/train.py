"""Fit timely alert ACK predictors with deterministic, disjoint seed partitions."""
import csv
import json
from pathlib import Path
import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix,
                            f1_score, precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = ["rtt_prior", "connected", "queue"]

def main():
    root = Path("results")
    rows = []
    for path in sorted(root.glob("*.csv")):
        if path.name == "summary.csv":
            continue
        summary = json.loads(path.with_suffix('.json').read_text())
        config = summary['config']
        if config['seed'] not in (11,12,13,14,15) or config['profile'] not in ('normal','severe','offline') or summary.get('stopped'):
            continue
        with path.open() as stream:
            rows.extend(r for r in csv.DictReader(stream)
                        if r["kind"] == "alert" and r["policy"] != "ml")
    seeds = sorted({int(r["seed"]) for r in rows})
    if len(seeds) < 5:
        raise SystemExit("Need five independent real MQTT seeds with edge alert records.")
    # Fixed split before inspecting labels.
    partitions = dict(train=seeds[:-2], validation=seeds[-2:-1], test=seeds[-1:])
    def data(name):
        group = [r for r in rows if int(r["seed"]) in partitions[name]]
        return [[float(r[f]) for f in FEATURES] for r in group], [int(r["on_time"]) for r in group]
    x, y = data("train")
    if len(set(y)) < 2:
        raise SystemExit("Training split contains only one outcome.")
    models = {"logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
              "forest": RandomForestClassifier(n_estimators=100,min_samples_leaf=4,random_state=42)}
    def score(model, name):
        features, truth = data(name)
        pred = model.predict(features)
        proba = model.predict_proba(features)[:,1]
        return dict(rows=len(truth), accuracy=accuracy_score(truth,pred),
                    balanced_accuracy=balanced_accuracy_score(truth,pred),
                    precision=precision_score(truth,pred,zero_division=0),
                    recall=recall_score(truth,pred,zero_division=0),
                    f1=f1_score(truth,pred,zero_division=0),
                    roc_auc=roc_auc_score(truth,proba) if len(set(truth))==2 else None,
                    confusion_matrix=confusion_matrix(truth,pred,labels=[0,1]).tolist())
    validation = {name:score(model.fit(x,y),"validation") for name,model in models.items()}
    best = max(models,key=lambda name:validation[name]["balanced_accuracy"])
    report = dict(label="Application ACK within five wall-clock seconds of alert creation",
                  partitions=partitions,features=FEATURES,validation=validation,selected=best,
                  test={name:score(model,"test") for name,model in models.items()})
    joblib.dump(models[best],root/"delivery.joblib")
    (root/"model_report.json").write_text(json.dumps(report,indent=2))

if __name__ == "__main__":
    main()

