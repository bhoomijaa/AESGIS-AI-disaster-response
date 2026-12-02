from pathlib import Path
from functools import lru_cache
import joblib

CATEGORIES = [
    "caution_and_advice", "displaced_people_and_evacuations",
    "infrastructure_and_utility_damage", "injured_or_dead_people",
    "missing_or_found_people", "not_humanitarian", "other_relevant_information",
    "requests_or_urgent_needs", "rescue_volunteering_or_donation_effort",
    "sympathy_and_support"
]
ARTIFACT = Path(__file__).resolve().parents[2] / "ml" / "artifacts" / "classifier.joblib"

def load_model():
    if not ARTIFACT.exists():
        return None
    return _load_model(ARTIFACT.stat().st_mtime_ns)

@lru_cache(maxsize=2)
def _load_model(_artifact_mtime_ns: int):
    return joblib.load(ARTIFACT)

def classify(text: str):
    model = load_model()
    if model:
        probs = model.predict_proba([text or ""])[0]
        idx = probs.argmax()
        return model.classes_[idx], float(probs[idx]), "synthetic_tfidf_logistic_regression"
    # Explicitly labelled rule-based demo fallback; not a trained HumAID model.
    rules = {
        "injured_or_dead_people": ["injured", "wounded", "casualty", "dead", "trapped"],
        "requests_or_urgent_needs": ["need water", "food", "medicine", "urgent", "help"],
        "infrastructure_and_utility_damage": ["bridge", "building", "road", "electricity", "collapsed", "damage"],
        "displaced_people_and_evacuations": ["evacuate", "homeless", "shelter", "displaced"],
        "missing_or_found_people": ["missing", "lost child", "searching for"],
        "caution_and_advice": ["warning", "alert", "avoid", "advisory"],
        "rescue_volunteering_or_donation_effort": ["volunteer", "donate", "rescue team"],
        "sympathy_and_support": ["praying", "stay strong", "condolences"],
    }
    lowered = text.lower()
    for category, terms in rules.items():
        if any(term in lowered for term in terms):
            return category, 0.55, "keyword_demo_fallback"
    return "other_relevant_information", 0.35, "keyword_demo_fallback"
