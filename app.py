"""CivicFix - Flask app. Run with:  python app.py"""
import json
import secrets

from flask import (Flask, abort, flash, jsonify, redirect, render_template, request,
                   send_from_directory, session, url_for)

import db
import images
from ai import classifier, duplicates, priority, vision
from admin import admin_bp
from config import Config

app = Flask(__name__)
app.config.from_object(Config)
app.teardown_appcontext(db.close_db)
db.init_db(app)
db.ensure_admin(app)
app.register_blueprint(admin_bp)


# ---------- basic CSRF protection (blocks forged form posts) ----------
@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not sent or sent != session.get("csrf"):
            abort(400, "Invalid or missing security token. Please reload the page.")


@app.context_processor
def inject_globals():
    session.setdefault("csrf", secrets.token_hex(16))
    return {"csrf_token": session["csrf"], "map_center": app.config["MAP_CENTER"]}


def to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@app.route("/")
def home():
    conn = db.get_db()
    total = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
    resolved = conn.execute("SELECT COUNT(*) FROM complaints WHERE status='Resolved'").fetchone()[0]
    stats = {"total": total, "resolved": resolved, "rate": round(resolved / total * 100) if total else 0,
             "departments": len(set(db.DEPARTMENTS.values()))}
    return render_template("home.html", stats=stats)


@app.route("/report", methods=["GET", "POST"])
def report():
    if request.method == "GET":
        return render_template("report.html")

    description = request.form.get("description", "").strip()[:1000]
    address = request.form.get("address", "").strip()[:200]
    lat, lng = to_float(request.form.get("lat")), to_float(request.form.get("lng"))
    if len(description) < 10:
        flash("Please describe the problem in at least 10 characters.", "error")
        return render_template("report.html", form=request.form), 400
    if lat is None and not address:
        flash("Please pin the location on the map or type an address.", "error")
        return render_template("report.html", form=request.form), 400

    image_file = images.save_image(request.files.get("photo"), app.config["UPLOAD_DIR"])
    analysis = None
    if image_file:
        analysis = vision.analyze(app.config["UPLOAD_DIR"] / image_file, description,
                                  app.config["GEMINI_API_KEY"], app.config["GEMINI_MODEL"])

    category, confidence, _ = classifier.predict(description)
    severity = analysis.get("severity") if analysis and analysis.get("status") == "ok" else None
    level, reasons = priority.score(description, category, severity)
    dup = duplicates.find_duplicate(db.get_db(), description, lat, lng, app.config["DUPLICATE_RADIUS_M"])

    ticket = db.add_complaint(
        db.get_db(), name=request.form.get("name", "").strip()[:80] or "Anonymous",
        contact=request.form.get("contact", "").strip()[:80], description=description,
        category=category, confidence=confidence, priority=level, reasons=reasons,
        address=address, lat=lat, lng=lng, image_file=image_file, image_analysis=analysis,
        duplicate_of=dup["ticket_id"] if dup else None)
    return redirect(url_for("ticket", ticket_id=ticket, new=1))


@app.post("/api/preview")
def api_preview():
    """Live AI preview shown while the citizen is typing."""
    text = (request.get_json(silent=True) or {}).get("description", "").strip()
    if len(text) < 10:
        return jsonify(ready=False)
    category, confidence, top = classifier.predict(text)
    level, reasons = priority.score(text, category)
    return jsonify(ready=True, category=category, confidence=round(confidence * 100),
                   priority=level, reasons=reasons, top=[[c, round(p * 100)] for c, p in top])


@app.route("/track", methods=["GET", "POST"])
def track():
    if request.method == "POST":
        ticket_id = request.form.get("ticket_id", "").strip().upper()
        return redirect(url_for("ticket", ticket_id=ticket_id))
    return render_template("track.html")


@app.route("/ticket/<ticket_id>")
def ticket(ticket_id):
    row = db.get_db().execute("SELECT * FROM complaints WHERE ticket_id=?", (ticket_id,)).fetchone()
    if row is None:
        flash(f"No complaint found with ID {ticket_id}.", "error")
        return redirect(url_for("track"))
    history = db.get_db().execute("SELECT * FROM status_history WHERE ticket_id=? ORDER BY id",
                                  (ticket_id,)).fetchall()
    team = db.get_db().execute("SELECT r.name, r.kind FROM assignments a JOIN resources r ON r.id = a.resource_id "
                               "WHERE a.ticket_id=? ORDER BY r.kind, r.name", (ticket_id,)).fetchall()
    return render_template("ticket.html", c=row, history=history, team=team,
                           reasons=json.loads(row["priority_reasons"]),
                           analysis=json.loads(row["image_analysis"]) if row["image_analysis"] else None,
                           is_new=bool(request.args.get("new")))


@app.route("/uploads/<name>")
def uploads(name):
    return send_from_directory(app.config["UPLOAD_DIR"], name)


@app.errorhandler(400)
@app.errorhandler(404)
def client_error(err):
    return render_template("error.html", err=err), err.code


if __name__ == "__main__":
    app.run(debug=True)
