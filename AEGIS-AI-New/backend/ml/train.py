"""Train the AEGIS report-category TF-IDF/logistic-regression model.

Default dataset: ml/synthetic_category_data.csv (synthetic demonstration data).
Run from backend: python -m ml.train
"""
import argparse
import csv
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from app.services.ml import ARTIFACT, CATEGORIES

DEFAULT_DATA = Path(__file__).resolve().with_name("synthetic_category_data.csv")


def load_rows(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not {"text", "category"}.issubset(reader.fieldnames):
            raise ValueError("Training CSV must contain 'text' and 'category' columns")
        rows = []
        for line, row in enumerate(reader, start=2):
            text = (row.get("text") or "").strip()
            label = (row.get("category") or "").strip()
            if not text or not label:
                continue
            if label not in CATEGORIES:
                raise ValueError(f"Unknown category {label!r} on CSV line {line}")
            rows.append((text, label))

    # Repeated generated rows should not outweigh unique language examples or
    # leak identical texts into both sides of the holdout evaluation.
    unique = {}
    for text, label in rows:
        key = text.casefold()
        previous = unique.get(key)
        if previous and previous != label:
            raise ValueError(f"Conflicting labels for duplicate text: {text!r}")
        unique[key] = label
    return list(unique.items()), len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", nargs="?", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=ARTIFACT)
    args = parser.parse_args()

    rows, original_count = load_rows(args.dataset)
    texts = [row[0] for row in rows]
    labels = [row[1] for row in rows]
    counts = {label: labels.count(label) for label in set(labels)}
    if len(counts) < 2 or min(counts.values()) < 2:
        raise ValueError("Need at least two distinct examples per category for a stratified holdout")

    x_train, x_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=42, stratify=labels
    )
    model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), strip_accents="unicode", sublinear_tf=True)),
        ("classifier", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
    ])
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, args.output)
    print(f"Saved model: {args.output}")
    print(f"Rows loaded: {original_count}; unique texts: {len(rows)}; train: {len(x_train)}; holdout: {len(x_test)}")
    print(f"Holdout accuracy (synthetic data only): {accuracy_score(y_test, predictions):.3f}")
    print(classification_report(y_test, predictions, labels=sorted(set(labels)), zero_division=0))
    print("This score is not evidence of real-world performance; validate on independent, human-labeled reports.")


if __name__ == "__main__":
    main()
