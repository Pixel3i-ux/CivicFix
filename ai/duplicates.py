"""Duplicate detection: a complaint is a likely duplicate if an UNRESOLVED complaint is
nearby (GPS) and its text is similar (TF-IDF cosine similarity)."""
from math import asin, cos, radians, sin, sqrt

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

NEAR_SIMILARITY = 0.25  # needed when the GPS positions are close
FAR_SIMILARITY = 0.60   # needed when there is no GPS or it is far away


def distance_m(lat1, lng1, lat2, lng2):
    """Haversine distance in metres."""
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371000 * asin(sqrt(a))


def find_duplicate(db, text, lat, lng, radius_m):
    rows = db.execute("SELECT ticket_id, description, address, lat, lng FROM complaints "
                      "WHERE status != 'Resolved' AND duplicate_of IS NULL").fetchall()
    if not rows:
        return None
    try:
        matrix = TfidfVectorizer(stop_words="english", ngram_range=(1, 2)).fit_transform(
            [r["description"] for r in rows] + [text])
    except ValueError:
        return None
    sims = cosine_similarity(matrix[-1], matrix[:-1]).flatten()
    best = None
    for row, sim in zip(rows, sims):
        near = None
        if None not in (lat, lng, row["lat"], row["lng"]):
            near = distance_m(lat, lng, row["lat"], row["lng"]) <= radius_m
        need = NEAR_SIMILARITY if near else FAR_SIMILARITY
        if sim >= need and (best is None or sim > best["score"]):
            best = {"ticket_id": row["ticket_id"], "address": row["address"],
                    "score": float(sim), "nearby": bool(near)}
    return best
