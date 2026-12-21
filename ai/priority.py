"""Priority scoring. Transparent point system: every point has a reason shown to the user."""
DANGER = ["open manhole", "manhole", "electric shock", "live wire", "collapse", "accident",
          "injury", "injured", "fire", "sparking", "sewage overflow"]
URGENT = ["flood", "flooded", "flooding", "overflow", "overflowing", "school", "hospital",
          "children", "elderly", "no water", "mosquito", "disease", "dead animal"]
DURATION = ["days", "week", "weeks", "month", "since morning", "since yesterday"]
BASE = {"Water": 1, "Drainage": 1, "Roads": 1, "Lighting": 1, "Garbage": 0, "Other": 0}


def score(text, category, image_severity=None):
    t = text.lower()
    points, reasons = BASE.get(category, 0), []
    if points:
        reasons.append(f"{category} issues affect daily life (+{points})")
    if any(w in t for w in DANGER):
        points += 4
        reasons.append("Possible danger to people (+4)")
    if any(w in t for w in URGENT):
        points += 2
        reasons.append("Urgent keywords found, e.g. flooding or vulnerable people (+2)")
    if any(w in t for w in DURATION):
        points += 1
        reasons.append("Problem has been present for a while (+1)")
    if image_severity:
        extra = 2 if image_severity >= 4 else 1 if image_severity == 3 else 0
        if extra:
            points += extra
            reasons.append(f"Photo shows a serious problem (+{extra})")
    level = "Critical" if points >= 5 else "High" if points >= 3 else "Medium" if points >= 1 else "Low"
    return level, reasons
