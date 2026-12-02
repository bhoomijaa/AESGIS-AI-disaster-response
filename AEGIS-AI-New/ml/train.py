import sys
from pathlib import Path
import pandas as pd
import joblib
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report

if len(sys.argv) < 2:
    raise SystemExit("Usage: python ml/train.py path/to/humaid.csv (columns: text,label)")
data = pd.read_csv(sys.argv[1])
if not {"text","label"}.issubset(data.columns):
    raise SystemExit("CSV must contain text and label columns")
data = data.dropna(subset=["text","label"])
X_train, X_test, y_train, y_test = train_test_split(data.text, data.label, test_size=.2, random_state=42, stratify=data.label)
model = Pipeline([("tfidf",TfidfVectorizer(max_features=100000, ngram_range=(1,2), stop_words="english")),
                  ("clf",LogisticRegression(max_iter=1000, class_weight="balanced"))])
model.fit(X_train,y_train)
print(classification_report(y_test,model.predict(X_test)))
out=Path("backend/ml/artifacts");out.mkdir(parents=True,exist_ok=True)
joblib.dump(model,out/"classifier.joblib")
print("Saved trained model to",out/"classifier.joblib")
