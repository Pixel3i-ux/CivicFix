"""Complaint category prediction (real machine learning, trained when the app starts).
Features: word + character TF-IDF.  Model: Logistic Regression.
Training data: data/training_data.csv  +  data/feedback.csv (corrections made by staff)."""
import csv
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

ROOT = Path(__file__).resolve().parent.parent
TRAIN_FILE = ROOT / "data" / "training_data.csv"
FEEDBACK_FILE = ROOT / "data" / "feedback.csv"
CONFIDENCE_FLOOR = 0.40  # below this the AI admits it is unsure and says "Other"
_model = None


def load_rows():
    rows = []
    for path in (TRAIN_FILE, FEEDBACK_FILE):
        if path.exists():
            with open(path, newline="", encoding="utf-8") as f:
                rows += [r for r in csv.DictReader(f) if r.get("description") and r.get("category")]
    return rows


def build_model():
    features = FeatureUnion([
        ("words", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
        ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),  # typos, Hinglish
    ])
    return Pipeline([("features", features),
                     ("clf", LogisticRegression(C=20, max_iter=2000, class_weight="balanced"))])


def get_model():
    global _model
    if _model is None:
        rows = load_rows()
        _model = build_model().fit([r["description"] for r in rows], [r["category"] for r in rows])
    return _model


def reset():
    """Forget the trained model so it is retrained (used after new feedback arrives)."""
    global _model
    _model = None


def categories():
    return sorted(str(c) for c in get_model().classes_)


def add_feedback(description, category):
    """Store a staff correction as a new training example, then retrain."""
    new_file = not FEEDBACK_FILE.exists()
    with open(FEEDBACK_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["description", "category"])
        writer.writerow([description, category])
    reset()


def predict(text):
    """Returns (category, confidence 0-1, top3 list of (category, probability))."""
    model = get_model()
    probs = model.predict_proba([text])[0]
    ranked = sorted(zip(model.classes_, probs), key=lambda x: -x[1])
    best, conf = str(ranked[0][0]), float(ranked[0][1])
    if conf < CONFIDENCE_FLOOR:
        best = "Other"
    return best, conf, [(str(c), float(p)) for c, p in ranked[:3]]
