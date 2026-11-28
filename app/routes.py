from __future__ import annotations

import json
import secrets

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session, url_for

from .db import get_db, utcnow
from .services.catalog import effective_technical, get_product, import_csv, list_products, pack_items_text, parse_number, save_pack_items, save_product
from .services.enrichment import create_job, get_job, start_job
from .services.ollama import OllamaError, classify_article
from .services.proposals import create_quote_and_proposal, generate_proposal, get_proposal

bp = Blueprint("main", __name__)


@bp.before_app_request
def csrf_protect():
    session.setdefault("csrf_token", secrets.token_urlsafe(24))
    if request.method == "POST":
        token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not token or not secrets.compare_digest(token, session["csrf_token"]):
            abort(400, "Jeton CSRF invalide.")


@bp.app_context_processor
def globals_for_templates():
    return {"app_version": current_app.config["VERSION"], "csrf_token": session.get("csrf_token", "")}


@bp.get("/")
def dashboard():
    con = get_db()
    counts = con.execute("""SELECT COUNT(*) total, SUM(article_type='hardware') hardware, SUM(article_type='software') software,
      SUM(article_type='service') services, SUM(article_type='pack') packs, SUM(external_status='verified') verified,
      SUM(external_status='not_found') not_found FROM products""").fetchone()
    quotes = con.execute("SELECT * FROM quote_requests_v4 ORDER BY id DESC LIMIT 6").fetchall()
    return render_template("dashboard.html", counts=counts, quotes=quotes)


@bp.get("/catalog")
def catalog():
    search = request.args.get("q", "").strip(); article_type = request.args.get("type", "").strip()
    products = list_products(get_db(), search, article_type)
    return render_template("catalog.html", products=products, search=search, article_type=article_type)


@bp.post("/catalog/import")
def catalog_import():
    upload = request.files.get("csv_file")
    if not upload or not upload.filename:
        flash("Sélectionnez un fichier CSV.", "error"); return redirect(url_for("main.catalog"))
    con = get_db()
    try:
        stats = import_csv(con, upload.read()); con.commit()
        flash(f"Import terminé : {stats['created']} créé(s), {stats['updated']} mis à jour, {stats['skipped']} ignoré(s), {len(stats['errors'])} erreur(s).", "success")
        for error in stats["errors"][:5]: flash(error, "error")
    except Exception as exc:
        con.rollback(); flash(str(exc), "error")
    return redirect(url_for("main.catalog"))


@bp.route("/catalog/new", methods=["GET", "POST"])
def article_new():
    if request.method == "POST":
        return _save_article(None)
    return render_template("article_form.html", product=None, effective={}, pack_text="")


@bp.route("/catalog/<code>/edit", methods=["GET", "POST"])
def article_edit(code: str):
    con = get_db(); product = get_product(con, code)
    if not product: abort(404)
    if request.method == "POST":
        return _save_article(product)
    return render_template("article_form.html", product=product, effective=effective_technical(product), pack_text=pack_items_text(con, code))


def _save_article(existing):
    con = get_db()
    try:
        form_data = request.form.to_dict()
        automatic_type = form_data.get("article_type") == "auto"
        if automatic_type:
            try:
                technical = json.loads(form_data.get("technical_manual_json") or "{}")
                form_data["article_type"] = classify_article(
                    current_app.config, form_data.get("designation", ""), form_data.get("category", ""), technical
                )
            except OllamaError:
                form_data["article_type"] = "auto"
        code = save_product(con, form_data, existing)
        product = get_product(con, code)
        if automatic_type:
            con.execute("UPDATE products SET type_source='automatic' WHERE code=?", (code,))
        if product["article_type"] == "pack": save_pack_items(con, code, request.form.get("pack_items", ""))
        else: con.execute("DELETE FROM pack_items WHERE pack_code=?", (code,))
        con.commit(); flash("Article enregistré.", "success")
        return redirect(url_for("main.article_edit", code=code))
    except (ValueError, json.JSONDecodeError) as exc:
        con.rollback(); flash(str(exc), "error")
        product = existing or request.form.to_dict()
        return render_template("article_form.html", product=product, effective={}, pack_text=request.form.get("pack_items", "")), 400


@bp.route("/quotes/new", methods=["GET", "POST"])
def quote_new():
    if request.method == "GET": return render_template("quote_new.html")
    needs = request.form.get("needs", "").strip()
    if not needs:
        flash("Décrivez les besoins du client.", "error"); return render_template("quote_new.html"), 400
    budget = parse_number(request.form.get("budget_ttc"))
    con = get_db()
    try:
        quote_id, proposal_id = create_quote_and_proposal(con, current_app.config, request.form.get("client_name", "").strip(), needs, budget, request.form.get("constraints_text", "").strip())
        con.commit(); return redirect(url_for("main.proposal_seller", proposal_id=proposal_id))
    except Exception as exc:
        con.rollback(); flash(str(exc), "error"); return render_template("quote_new.html"), 400


@bp.get("/proposals/<int:proposal_id>/seller")
def proposal_seller(proposal_id: int):
    bundle = get_proposal(get_db(), proposal_id)
    if not bundle: abort(404)
    quote, proposal, lines = bundle
    return render_template("proposal_seller.html", quote=quote, proposal=proposal, lines=lines,
                           arguments=json.loads(proposal["arguments_json"] or "[]"), compatibility=json.loads(proposal["compatibility_json"] or "[]"))


@bp.get("/proposals/<int:proposal_id>/client")
def proposal_client(proposal_id: int):
    bundle = get_proposal(get_db(), proposal_id)
    if not bundle: abort(404)
    quote, proposal, lines = bundle
    return render_template("proposal_client.html", quote=quote, proposal=proposal, lines=lines,
                           arguments=json.loads(proposal["arguments_json"] or "[]"))


@bp.post("/proposals/<int:proposal_id>/alternative")
def proposal_alternative(proposal_id: int):
    con = get_db(); bundle = get_proposal(con, proposal_id)
    if not bundle: abort(404)
    quote, proposal, _ = bundle
    variant = request.form.get("variant", "custom")
    if variant not in {"cheaper", "amd", "intel", "watercooling", "aircooling", "custom", "performance"}: variant = "custom"
    try:
        new_id = generate_proposal(con, current_app.config, quote["id"], quote["needs"], quote["budget_ttc"], quote["constraints_text"], variant, proposal_id, request.form.get("custom_instruction", "").strip())
        con.commit(); return redirect(url_for("main.compare", quote_id=quote["id"], focus=new_id))
    except Exception as exc:
        con.rollback(); flash(str(exc), "error"); return redirect(url_for("main.proposal_seller", proposal_id=proposal_id))


@bp.post("/proposals/<int:proposal_id>/select")
def proposal_select(proposal_id: int):
    con = get_db(); proposal = con.execute("SELECT * FROM proposals_v4 WHERE id=?", (proposal_id,)).fetchone()
    if not proposal: abort(404)
    con.execute("UPDATE proposals_v4 SET selected=0 WHERE quote_id=?", (proposal["quote_id"],))
    con.execute("UPDATE proposals_v4 SET selected=1 WHERE id=?", (proposal_id,))
    con.execute("UPDATE quote_requests_v4 SET selected_proposal_id=?,updated_at=? WHERE id=?", (proposal_id, utcnow(), proposal["quote_id"]))
    con.commit(); flash("Proposition principale mise à jour.", "success")
    return redirect(url_for("main.proposal_seller", proposal_id=proposal_id))


@bp.get("/quotes/<int:quote_id>/compare")
def compare(quote_id: int):
    con = get_db(); quote = con.execute("SELECT * FROM quote_requests_v4 WHERE id=?", (quote_id,)).fetchone()
    if not quote: abort(404)
    proposals = con.execute("SELECT * FROM proposals_v4 WHERE quote_id=? ORDER BY id", (quote_id,)).fetchall()
    line_map = {p["id"]: con.execute("SELECT * FROM proposal_lines_v4 WHERE proposal_id=? ORDER BY position", (p["id"],)).fetchall() for p in proposals}
    return render_template("compare.html", quote=quote, proposals=proposals, line_map=line_map)


@bp.get("/history")
def history():
    quotes = get_db().execute("""SELECT q.*,p.title,p.total_ttc FROM quote_requests_v4 q
      LEFT JOIN proposals_v4 p ON p.id=q.selected_proposal_id ORDER BY q.id DESC""").fetchall()
    return render_template("history.html", quotes=quotes)


@bp.route("/enrichment", methods=["GET", "POST"])
def enrichment():
    con = get_db()
    if request.method == "POST":
        codes = [r["code"] for r in con.execute("SELECT code FROM products WHERE active=1 AND article_type='hardware' AND enrichment_enabled=1 AND external_status IN ('unknown','failed') ORDER BY code")]
        if not codes: flash("Aucun article à enrichir.", "info")
        elif not current_app.config["ENRICHMENT_URL_TEMPLATE"]: flash("L'enrichissement sortant n'est pas configuré. Les données existantes restent disponibles.", "error")
        else:
            job_id = create_job(con, codes); con.commit(); start_job(job_id, current_app.config["DATABASE_PATH"], current_app.config)
            flash(f"Tâche {job_id} démarrée pour {len(codes)} article(s).", "success")
        return redirect(url_for("main.enrichment"))
    job = get_job(con)
    return render_template("enrichment.html", job=job)


@bp.get("/api/health")
def api_health():
    con = get_db(); con.execute("SELECT 1").fetchone()
    return jsonify(status="ok", database="ok", version=current_app.config["VERSION"])


@bp.get("/api/enrich/jobs/current")
def api_current_job():
    con = get_db(); job = get_job(con)
    catalog_counts = con.execute("""SELECT COUNT(*) total,SUM(external_status='verified') verified,
      SUM(external_status='not_found') not_found,SUM(external_status='failed') failed FROM products""").fetchone()
    return jsonify(job=dict(job) if job else None, catalog=dict(catalog_counts))


@bp.get("/api/articles/<code>")
def api_article(code: str):
    row = get_product(get_db(), code)
    if not row: abort(404)
    public = dict(row); public["technical_effective"] = effective_technical(row)
    for field in ("purchase_price_ht", "margin_ht", "margin_rate", "manual_fields_json"):
        public.pop(field, None)
    return jsonify(public)
