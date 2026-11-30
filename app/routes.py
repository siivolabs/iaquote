from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
import uuid

from flask import Blueprint, Response, abort, current_app, flash, jsonify, redirect, render_template, request, url_for

from .db import connect, health, utcnow
from .diagnostics.runner import baseline_summary, category_cards, run_diagnostics
from .services.catalog import effective_technical
from .services.enrichment import EnrichmentConfigurationError, create_job as create_enrichment_job, run_job as run_enrichment_job
from .services.products import insert_compatible as _insert_product_compatible
from .services.products import update_compatible as _update_product_compatible
from .services.qualification import persist_qualification, qualification_stats, qualify_catalog
from .services.proposals import (
    OllamaError,
    create_quote,
    generate_proposal,
    get_proposal,
    get_request_for_proposal,
)


bp = Blueprint("main", __name__)


def _db():
    return connect(current_app.config["DATABASE_PATH"])


def _request_columns(con) -> set[str]:
    return {row["name"] for row in con.execute('PRAGMA table_info("quote_requests_v4")')}


def _historical_requests(con) -> bool:
    return "quote_id" not in _request_columns(con)


def _history_rows(con, limit: int = 300):
    if _historical_requests(con):
        return con.execute("""SELECT r.id,r.client_name AS customer_name,r.needs,r.budget_ttc,r.status,
                p.id AS proposal_id,p.total_ttc,r.created_at
            FROM quote_requests_v4 r
            LEFT JOIN proposals_v4 p ON p.id=COALESCE(
                r.selected_proposal_id,
                (SELECT p2.id FROM proposals_v4 p2 WHERE p2.quote_id=r.id
                 ORDER BY p2.selected DESC,p2.id DESC LIMIT 1)
            )
            ORDER BY r.id DESC LIMIT ?""", (limit,)).fetchall()
    return con.execute("""SELECT q.id,q.customer_name,r.needs,r.budget_ttc,q.status,
            p.id AS proposal_id,p.total_ttc,q.created_at
        FROM quotes q
        LEFT JOIN quote_requests_v4 r ON r.quote_id=q.id
        LEFT JOIN proposals_v4 p ON p.quote_id=q.id AND p.selected=1
        ORDER BY q.id DESC LIMIT ?""", (limit,)).fetchall()


def _checkbox(value) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on", "oui"}


def _service_options(payload) -> dict | None:
    if not _checkbox(payload.get("services_explicit")):
        return None
    return {
        role: _checkbox(payload.get(role))
        for role in ("assembly", "bios_update", "os_install", "os_license")
    }


@bp.get("/")
def dashboard():
    # The daily workflow starts with a quote. The historical endpoint remains a
    # redirect so bookmarks keep working without retaining a redundant screen.
    return redirect(url_for("main.quote_new"))


@bp.get("/api/health")
def api_health():
    try:
        result = health(current_app.config["DATABASE_PATH"])
        return jsonify(status="ok" if result == "ok" else "degraded", database=result, version=current_app.config["VERSION"])
    except Exception as exc:
        return jsonify(status="error", database=str(exc), version=current_app.config["VERSION"]), 503


@bp.route("/admin/diagnostics", methods=["GET", "POST"])
def diagnostics():
    """Run only the predefined, isolated diagnostic suites.

    No test name or command is accepted from the browser.  The runner starts a
    child process with explicit database and network guards, then returns a
    read-only report grouped by category.
    """
    result = None
    error = None
    selected = ""
    if request.method == "POST":
        selected = str(request.form.get("category") or "").strip()
        try:
            result = run_diagnostics(selected or None, version=current_app.config["VERSION"])
        except (ValueError, RuntimeError) as exc:
            error = str(exc)
    return render_template(
        "diagnostics.html",
        categories=category_cards(),
        baseline=baseline_summary(),
        result=result,
        selected=selected,
        error=error,
    )


@bp.post("/api/admin/diagnostics")
def api_diagnostics():
    payload = request.get_json(silent=True) or request.form
    category = str(payload.get("category") or "").strip()
    try:
        result = run_diagnostics(category or None, version=current_app.config["VERSION"])
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 409
    return jsonify(result), 200 if result["ok"] else 500


@bp.get("/admin/diagnostics/export")
def diagnostics_export():
    format_ = str(request.args.get("format") or "json").lower()
    category = str(request.args.get("category") or "").strip()
    if format_ not in {"json", "csv"}:
        abort(400)
    try:
        result = run_diagnostics(category or None, version=current_app.config["VERSION"])
    except (ValueError, RuntimeError) as exc:
        return jsonify(error=str(exc)), 409
    filename = f"iaquote-diagnostics-{current_app.config['VERSION']}.{format_}"
    if format_ == "json":
        body = json.dumps(result, ensure_ascii=False, indent=2)
        return Response(body, mimetype="application/json", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["version", "categorie", "id", "statut", "attendu", "composant", "detail", "duree_ms"])
    for group in result["categories"]:
        for test in group["tests"]:
            writer.writerow([
                result["version"], group["category"], test["id"], test["status"],
                test["expected"], test["component"], test.get("detail") or "", test["duration_ms"],
            ])
    return Response("\ufeff" + output.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@bp.route("/admin/qualification", methods=["GET", "POST"])
def qualification():
    con = _db()
    try:
        if request.method == "POST":
            result = qualify_catalog(con, only_unqualified=_checkbox(request.form.get("only_unqualified")))
            con.commit()
            flash(
                f"Qualification terminée : {result['identified']} identifiés, "
                f"{result['qualified']} qualifiés techniquement, {result['needs_review']} à compléter.",
                "success",
            )
            return redirect(url_for("main.qualification"))
        stats = qualification_stats(con)
        items = con.execute(
            """SELECT code,designation,category,functional_family,identification_source,
                       qualification_status,qualification_confidence,
                      qualification_issues_json,qualified_at
               FROM products WHERE active=1
               ORDER BY CASE COALESCE(qualification_status,'unqualified')
                    WHEN 'error' THEN 0 WHEN 'needs_review' THEN 1 WHEN 'unqualified' THEN 2
                    WHEN 'qualified' THEN 3 WHEN 'identified' THEN 4 ELSE 5 END,designation LIMIT 300"""
        ).fetchall()
        rows = []
        for item in items:
            data = dict(item)
            try:
                data["issues"] = json.loads(data.pop("qualification_issues_json") or "[]")
            except ValueError:
                data["issues"] = []
            rows.append(data)
        last_run = con.execute("SELECT * FROM qualification_runs ORDER BY id DESC LIMIT 1").fetchone()
        return render_template("qualification.html", stats=stats, items=rows, last_run=last_run)
    finally:
        con.close()


@bp.post("/api/admin/qualification")
def api_qualification():
    payload = request.get_json(silent=True) or request.form
    con = _db()
    try:
        result = qualify_catalog(con, only_unqualified=_checkbox(payload.get("only_unqualified")))
        con.commit()
        return jsonify(result)
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


@bp.get("/catalogue")
def catalogue():
    q = request.args.get("q", "").strip()
    type_ = request.args.get("type", "").strip()
    sql = "SELECT * FROM products WHERE active=1"
    args = []
    if q:
        sql += " AND (code LIKE ? OR designation LIKE ? OR category LIKE ? OR brand LIKE ?)"
        args.extend([f"%{q}%"] * 4)
    if type_:
        sql += " AND article_type=?"; args.append(type_)
    sql += " ORDER BY designation LIMIT 500"
    con = _db()
    try:
        return render_template("catalogue.html", products=con.execute(sql, args).fetchall(), q=q, type_=type_)
    finally:
        con.close()


def _product_payload(form) -> dict:
    technical = form.get("technical_json", "{}").strip() or "{}"
    parsed = json.loads(technical)
    if not isinstance(parsed, dict):
        raise ValueError("Les caractéristiques techniques doivent être un objet JSON.")
    manual_technical = form.get("manual_technical_json", "{}").strip() or "{}"
    manual_parsed = json.loads(manual_technical)
    if not isinstance(manual_parsed, dict):
        raise ValueError("Les corrections manuelles doivent être un objet JSON.")
    article_type = form.get("article_type", "hardware").strip()
    if article_type not in {"hardware", "software", "service", "pack"}:
        raise ValueError("Le type d'article est invalide.")
    return {
        "code": form.get("code", "").strip(), "designation": form.get("designation", "").strip(),
        "category": form.get("category", "").strip(), "article_type": article_type,
        "brand": form.get("brand", "").strip(), "sale_price_ttc": float(form.get("sale_price_ttc") or 0),
        "purchase_price_ht": float(form["purchase_price_ht"]) if form.get("purchase_price_ht") else None,
        "stock_shop": float(form.get("stock_shop") or 0), "stock_central": float(form.get("stock_central") or 0),
        "commercial_status": form.get("commercial_status", "active"), "technical_json": technical,
        "manual_technical_json": manual_technical,
        "knowledge_text": form.get("knowledge_text", "").strip(), "image_url": form.get("image_url", "").strip(),
    }


@bp.route("/catalogue/nouveau", methods=["GET", "POST"])
@bp.route("/catalogue/<code>/modifier", methods=["GET", "POST"])
def product_edit(code: str | None = None):
    con = _db()
    try:
        product = con.execute("SELECT * FROM products WHERE code=?", (code,)).fetchone() if code else None
        if request.method == "POST":
            try:
                data = _product_payload(request.form)
                if not data["code"] or not data["designation"]:
                    raise ValueError("La référence et la désignation sont obligatoires.")
                if code:
                    _update_product_compatible(con, code, data)
                else:
                    _insert_product_compatible(con, data)
                persist_qualification(con, data["code"])
                con.commit(); flash("Article enregistré.", "success")
                return redirect(url_for("main.catalogue"))
            except (ValueError, json.JSONDecodeError, sqlite3.Error, RuntimeError) as exc:
                con.rollback()
                flash(str(exc), "error")
        return render_template("product_form.html", product=product)
    finally:
        con.close()


@bp.get("/devis/nouveau")
def quote_new():
    return render_template("quote_form.html")


def _insert_event(con, run_id: str, stage: str, progress: int, message: str, meta: dict | None = None, level: str = "info"):
    detail = dict(meta or {})
    detail.pop("message", None)
    con.execute(
        """INSERT INTO generation_events_v4(run_id,stage,progress,level,message,detail_json,created_at)
           VALUES(?,?,?,?,?,?,?)""",
        (run_id, stage, int(progress), level, message[:1000], json.dumps(detail, ensure_ascii=False), utcnow()),
    )


def _insert_run(con, run_id: str, quote_id: int | None):
    now = utcnow()
    con.execute("""INSERT INTO generation_runs_v4(id,quote_id,status,stage,progress,model,created_at,updated_at)
        VALUES(?,?, 'queued','preparation',2,?,?,?)""", (run_id, quote_id, current_app.config["OLLAMA_MODEL"], now, now))
    _insert_event(con, run_id, "preparation", 2, "Je prépare la demande et le suivi de génération.")


def _worker(app, run_id: str, quote_id: int | None, request_id: int, needs: str, budget: float | None, constraints: str, variant: str, parent_id: int | None, service_options: dict | None = None):
    with app.app_context():
        con = connect(app.config["DATABASE_PATH"])
        def progress(stage: str, pct: int, meta: dict):
            con.execute("""UPDATE generation_runs_v4 SET stage=?,progress=?,attempts=COALESCE(?,attempts),candidate_count=COALESCE(?,candidate_count),validation_errors_json=?,prompt_chars=COALESCE(?,prompt_chars),prompt_tokens=COALESCE(?,prompt_tokens),completion_tokens=COALESCE(?,completion_tokens),model_calls=COALESCE(?,model_calls),updated_at=? WHERE id=?""",
                (stage, pct, meta.get("attempt"), meta.get("candidate_count"), json.dumps(meta.get("errors") or [], ensure_ascii=False), meta.get("prompt_chars"), meta.get("prompt_tokens"), meta.get("completion_tokens"), meta.get("model_calls"), utcnow(), run_id))
            if meta.get("message"):
                _insert_event(con, run_id, stage, pct, str(meta["message"]), meta)
            con.commit()
        try:
            proposal_id, result = generate_proposal(
                con, app.config, quote_id, needs, budget, constraints,
                variant, parent_id, progress, request_id=request_id,
                service_options=service_options,
            )
            con.execute("""UPDATE generation_runs_v4 SET proposal_id=?,status='completed',stage='termine',progress=100,attempts=?,candidate_count=?,duration_ms=?,validation_errors_json=?,prompt_chars=?,prompt_tokens=?,completion_tokens=?,model_calls=?,updated_at=? WHERE id=?""",
                (proposal_id, result["attempts"], result["candidate_count"], result["duration_ms"], json.dumps(result.get("validation_errors") or [], ensure_ascii=False), result.get("prompt_chars", 0), result.get("prompt_tokens", 0), result.get("completion_tokens", 0), result.get("model_calls", 0), utcnow(), run_id))
            con.commit()
        except Exception as exc:
            con.rollback()
            kind = exc.kind if isinstance(exc, OllamaError) else "validation" if isinstance(exc, ValueError) else "internal"
            duration = getattr(exc, "duration_ms", None)
            con.execute("""UPDATE generation_runs_v4 SET status='failed',stage='echec',progress=100,error_type=?,error_message=?,duration_ms=COALESCE(?,duration_ms),updated_at=? WHERE id=?""",
                (kind, str(exc)[:2000], duration, utcnow(), run_id))
            _insert_event(con, run_id, "echec", 100, str(exc)[:1000], {"error_type": kind}, level="error")
            con.commit()
        finally:
            con.close()


@bp.post("/api/generations")
def start_generation():
    payload = request.get_json(silent=True) or request.form
    needs = str(payload.get("needs") or "").strip()
    constraints = str(payload.get("constraints") or "").strip()
    customer = str(payload.get("customer_name") or "").strip()
    service_options = _service_options(payload)
    try:
        budget = float(payload["budget_ttc"]) if payload.get("budget_ttc") not in (None, "") else None
    except (TypeError, ValueError):
        return jsonify(error="Le budget doit être un nombre."), 400
    if not needs:
        return jsonify(error="Les besoins du client sont obligatoires."), 400
    con = _db()
    try:
        quote_id, request_id = create_quote(con, customer, needs, budget, constraints, service_options)
        run_id = str(uuid.uuid4())
        _insert_run(con, run_id, quote_id)
        con.commit()
    except Exception as exc:
        con.rollback()
        current_app.logger.exception("Impossible d'initialiser la génération")
        return jsonify(error="Impossible d'enregistrer la demande.", detail=str(exc)), 500
    finally:
        con.close()
    app = current_app._get_current_object()
    threading.Thread(target=_worker, args=(app, run_id, quote_id, request_id, needs, budget, constraints, "main", None, service_options), daemon=True).start()
    return jsonify(id=run_id, quote_id=quote_id, status="queued"), 202


@bp.get("/api/generations/<run_id>")
def generation_status(run_id: str):
    con = _db()
    try:
        row = con.execute("SELECT * FROM generation_runs_v4 WHERE id=?", (run_id,)).fetchone()
        if not row:
            abort(404)
        data = dict(row)
        data["validation_errors"] = json.loads(data.pop("validation_errors_json") or "[]")
        events = []
        for event in con.execute(
            "SELECT id,stage,progress,level,message,detail_json,created_at FROM generation_events_v4 WHERE run_id=? ORDER BY id LIMIT 100",
            (run_id,),
        ):
            item = dict(event)
            item["detail"] = json.loads(item.pop("detail_json") or "{}")
            events.append(item)
        data["events"] = events
        data["message"] = events[-1]["message"] if events else "Traitement en cours…"
        if data.get("proposal_id"):
            data["result_url"] = url_for("main.proposal_seller", proposal_id=data["proposal_id"])
        return jsonify(data)
    finally:
        con.close()


@bp.post("/api/propositions/<int:proposal_id>/variantes")
def start_variant(proposal_id: int):
    payload = request.get_json(silent=True) or request.form
    variant = str(payload.get("variant") or "economic")
    if variant not in {"economic", "performance", "amd", "intel", "watercooling", "aircooling"}:
        return jsonify(error="Variante inconnue."), 400
    con = _db()
    try:
        proposal = con.execute("SELECT * FROM proposals_v4 WHERE id=?", (proposal_id,)).fetchone()
        if not proposal: abort(404)
        req = get_request_for_proposal(con, proposal)
        if not req: return jsonify(error="Demande source introuvable."), 409
        extra = {"economic":"privilégier le coût sans perdre la cohérence", "performance":"privilégier les performances dans le budget", "amd":"processeur AMD", "intel":"processeur Intel", "watercooling":"refroidissement watercooling", "aircooling":"refroidissement à air"}[variant]
        constraints = f"{req['constraints']} ; variante : {extra}".strip(" ;")
        service_options = req.get("_service_options")
        request_id = int(req["_request_id"])
        if _historical_requests(con):
            linked = con.execute(
                "SELECT quote_id FROM generation_runs_v4 WHERE proposal_id=? ORDER BY created_at DESC LIMIT 1",
                (proposal_id,),
            ).fetchone()
            quote_id = linked["quote_id"] if linked else None
        else:
            quote_id = int(proposal["quote_id"])
        run_id = str(uuid.uuid4()); _insert_run(con, run_id, quote_id); con.commit()
        needs, budget = req["needs"], req["budget_ttc"]
    finally:
        con.close()
    app = current_app._get_current_object()
    threading.Thread(target=_worker, args=(app, run_id, quote_id, request_id, needs, budget, constraints, variant, proposal_id, service_options), daemon=True).start()
    return jsonify(id=run_id, quote_id=quote_id or proposal["quote_id"], status="queued"), 202


@bp.get("/propositions/comparer")
def compare_proposals():
    try:
        ids = [int(x) for x in request.args.get("ids", "").split(",") if x.strip()][:4]
    except ValueError:
        ids = []
    con = _db()
    try:
        proposals = []
        for pid in ids:
            _, proposal, lines = get_proposal(con, pid)
            if proposal:
                proposals.append((proposal, lines))
        return render_template("compare.html", proposals=proposals)
    finally:
        con.close()


@bp.get("/propositions/<int:proposal_id>/vendeur")
def proposal_seller(proposal_id: int):
    con = _db()
    try:
        quote, proposal, lines = get_proposal(con, proposal_id)
        if not proposal: abort(404)
        request_row = get_request_for_proposal(con, proposal)
        return render_template("proposal_seller.html", quote=quote, proposal=proposal, lines=lines, request_row=request_row,
            arguments=json.loads(proposal["arguments_json"] or "[]"), compatibility=json.loads(proposal["compatibility_json"] or "[]"))
    finally:
        con.close()


@bp.get("/propositions/<int:proposal_id>/client")
def proposal_client(proposal_id: int):
    con = _db()
    try:
        quote, proposal, lines = get_proposal(con, proposal_id)
        if not proposal: abort(404)
        return render_template("proposal_client.html", quote=quote, proposal=proposal, lines=lines, arguments=json.loads(proposal["arguments_json"] or "[]"))
    finally:
        con.close()


@bp.get("/historique")
def history():
    con = _db()
    try:
        rows = _history_rows(con, 300)
        return render_template("history.html", rows=rows)
    finally:
        con.close()


@bp.get("/enrichissement")
def enrichment():
    con = _db()
    try:
        total = con.execute("SELECT COUNT(*) FROM products WHERE active=1").fetchone()[0]
        verified = con.execute("SELECT COUNT(*) FROM products WHERE active=1 AND external_status='verified'").fetchone()[0]
        items = con.execute("SELECT code,designation,external_status,qualification_status FROM products WHERE active=1 ORDER BY updated_at DESC,designation LIMIT 150").fetchall()
        job = con.execute("SELECT * FROM enrichment_jobs ORDER BY id DESC LIMIT 1").fetchone()
        configured = bool(current_app.config.get("ENRICHMENT_URL_TEMPLATE") and current_app.config.get("ENRICHMENT_ALLOWED_HOSTS"))
        return render_template("enrichment.html", total=total, verified=verified, items=items, job=job, configured=configured)
    finally:
        con.close()


@bp.post("/enrichissement/lancer")
def enrichment_start():
    con = _db()
    try:
        running = con.execute("SELECT id FROM enrichment_jobs WHERE status IN ('queued','running') ORDER BY id DESC LIMIT 1").fetchone()
        if running:
            flash("Une tâche d'enrichissement est déjà en cours.", "error")
            return redirect(url_for("main.enrichment"))
        try:
            job_id = create_enrichment_job(con, current_app.config)
        except EnrichmentConfigurationError as exc:
            flash(str(exc), "error")
            return redirect(url_for("main.enrichment"))
        con.commit()
    finally:
        con.close()
    app = current_app._get_current_object()
    threading.Thread(
        target=run_enrichment_job,
        args=(app.config["DATABASE_PATH"], dict(app.config), job_id),
        daemon=True,
    ).start()
    flash("Enrichissement démarré. Le traitement reste séquentiel et s'arrête au premier refus réseau.", "success")
    return redirect(url_for("main.enrichment"))


@bp.get("/api/admin/enrichissements/<int:job_id>")
def enrichment_status(job_id: int):
    con = _db()
    try:
        job = con.execute("SELECT * FROM enrichment_jobs WHERE id=?", (job_id,)).fetchone()
        if not job:
            abort(404)
        counts = {
            row["status"]: row["count"]
            for row in con.execute(
                "SELECT status,COUNT(*) AS count FROM enrichment_job_items WHERE job_id=? GROUP BY status",
                (job_id,),
            )
        }
        return jsonify({**dict(job), "item_counts": counts})
    finally:
        con.close()