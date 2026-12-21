"""Model report for your project presentation.   Run:  python -m ai.evaluate
Compares three text-classification models with 5-fold cross-validation (each example is
tested by a model that never saw it) and saves a report to reports/model_report.txt."""
from collections import Counter
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from ai.classifier import ROOT, build_model, load_rows


def candidates():
    vec = lambda: TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    return {
        "Word+char LogReg (USED BY APP)": build_model(),
        "Naive Bayes (original)": Pipeline([("t", vec()), ("m", MultinomialNB(alpha=0.5))]),
        "Logistic Regression": Pipeline([("t", vec()), ("m", LogisticRegression(C=10, max_iter=1000))]),
        "Linear SVM": Pipeline([("t", vec()), ("m", LinearSVC(C=1))]),
    }


def main():
    rows = load_rows()
    X, y = [r["description"] for r in rows], [r["category"] for r in rows]
    cv = StratifiedKFold(5, shuffle=True, random_state=42)
    out = [f"CivicFix complaint classifier report", f"Examples: {len(rows)}  {dict(Counter(y))}", ""]
    best_name, best_f1, best_pred = None, 0, None
    for name, model in candidates().items():
        pred = cross_val_predict(model, X, y, cv=cv)
        acc, f1 = accuracy_score(y, pred), f1_score(y, pred, average="macro")
        out.append(f"{name:32s} accuracy = {acc:.1%}   macro-F1 = {f1:.2f}")
        if f1 > best_f1:
            best_name, best_f1, best_pred = name, f1, pred
    labels = sorted(set(y))
    out += ["", f"Best model by macro-F1 (fair to small classes): {best_name}", "", classification_report(y, best_pred, digits=2),
            "Confusion matrix (rows = true, columns = predicted)", "labels: " + ", ".join(labels),
            str(confusion_matrix(y, best_pred, labels=labels))]
    text = "\n".join(out)
    print(text)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "model_report.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
