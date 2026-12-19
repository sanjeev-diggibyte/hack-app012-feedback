"""Category model (scikit-learn) and deterministic, explainable priority score. No LLM here."""
import os
import re
from functools import lru_cache

import joblib
import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "feedback_classifier.joblib")
MIN_CONFIDENCE = 0.4        # below this a human must check the category

CATEGORY_POINTS = {"Fraud/Security": 60, "Service Complaint": 30, "Fee/Charges Dispute": 25, "Digital/App Issue": 20,
                   "Loan/Credit Query": 10, "Product Query": 5, "Compliment": 0}
RISK_KEYWORDS = ["fraud", "unauthorised", "unauthorized", "stolen", "hacked", "phishing",
                 "ombudsman", "regulator", "legal", "lost money"]
NEGATIVE_WORDS = ["unacceptable", "disappointed", "angry", "rude", "poor", "worst", "terrible",
                  "frustrated", "urgent", "unhappy", "pathetic"]


def build_pipeline():
    return Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, stop_words="english")),
        ("clf", LogisticRegression(max_iter=1000, C=5, class_weight="balanced"))])


@lru_cache(maxsize=1)
def load_model():
    return joblib.load(MODEL_PATH)


def classify(text, model=None):
    """Return (category, confidence, top 3 terms that pushed the model to that category)."""
    model = model or load_model()
    probabilities = model.predict_proba([text])[0]
    best = int(np.argmax(probabilities))
    vector = model["tfidf"].transform([text]).toarray()[0]
    contribution = vector * model["clf"].coef_[best]
    names = model["tfidf"].get_feature_names_out()
    top_terms = [str(names[i]) for i in np.argsort(contribution)[::-1][:3] if contribution[i] > 0]
    return str(model.classes_[best]), float(probabilities[best]), top_terms


def found(words, text):
    return [w for w in words if re.search(rf"\b{re.escape(w)}", text.lower())]


def priority_score(category, text, segment, is_vulnerable, recent_complaints):
    """Return (score 0-100, priority, list of 'signal +points')."""
    signals = [(f"category {category}", CATEGORY_POINTS[category])]
    risk = found(RISK_KEYWORDS, text)
    if risk:
        signals.append((f"risk keywords ({', '.join(risk)})", min(30, 15 * len(risk))))
    if segment in ("Premium", "Corporate"):
        signals.append((f"{segment} segment", 10))
    if is_vulnerable:
        signals.append(("vulnerable customer", 15))
    negative = found(NEGATIVE_WORDS, text)
    if negative:
        signals.append((f"negative words ({', '.join(negative)})", min(10, 5 * len(negative))))
    if recent_complaints > 0:
        signals.append((f"{recent_complaints} other complaint(s) in last 30 days", 10))
    score = min(100, sum(points for _, points in signals))
    priority = "P1" if score >= 70 else "P2" if score >= 40 else "P3"
    return score, priority, [f"{name} +{points}" for name, points in signals]


def score_case(text, segment="Retail", is_vulnerable=False, recent_complaints=0, model=None):
    category, confidence, terms = classify(text, model)
    score, priority, signals = priority_score(category, text, segment, is_vulnerable, recent_complaints)
    needs_review = confidence < MIN_CONFIDENCE
    rationale = (f"{priority} ({score}/100): " + "; ".join(signals)
                 + f". Category based on terms: {', '.join(terms) or 'none recognised'}."
                 + (" Low confidence: needs human review." if needs_review else ""))
    return {"category": category, "category_confidence": round(confidence, 3), "priority": priority,
            "priority_score": score, "score_rationale": rationale, "needs_human_review": needs_review}


def is_gibberish(text, model=None):
    """True when the text has too few words, is mostly symbols, or has no recognisable English word."""
    words = re.findall(r"[a-z]+", text.lower())
    letters = sum(ch.isalpha() or ch.isspace() for ch in text)
    if len(words) < 3 or letters / max(len(text), 1) < 0.5:
        return True
    vocabulary = (model or load_model())["tfidf"].vocabulary_
    return not any(len(w) > 1 and (w in ENGLISH_STOP_WORDS or w in vocabulary) for w in words)
