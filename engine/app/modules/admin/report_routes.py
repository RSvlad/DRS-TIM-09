"""Administratorski pregled i PDF izvestaj (#18). Sve rute su samo za administratora (inace 403).

    GET  /admin/stats              broj korisnika po ulozi i ukupan broj lokacija
    POST /admin/reports            pravi posao za PDF izvestaj (202); PDF pravi zaseban proces (`report-worker`)
    GET  /admin/reports/<id>       stanje posla: queued, running, done ili failed
    GET  /admin/reports/<id>/pdf   preuzimanje gotovog PDF-a

Detalji toka (red u Redis-u, worker, rok trajanja) su u `app/reports/__init__.py`.
"""
from __future__ import annotations

from flask import Response, jsonify

from ... import reports
from ...errors import ConflictError, NotFoundError
from ...models.user import Role
from ...reports import stats
from ..auth.decorators import current_user, role_required
from . import bp

REPORT_NOT_FOUND = "Izvestaj ne postoji ili je istekao. Napravite novi."


def _job_or_404(job_id: str) -> dict:
    job = reports.get_job(job_id)
    if job is None:
        raise NotFoundError(REPORT_NOT_FOUND, code="report_not_found")
    return job


@bp.get("/stats")
@role_required(Role.ADMINISTRATOR)
def platform_stats():
    """`{"users": {"ribolovac", "autor", "administrator", "total"}, "locations": {"total"}}`.

    `users.total` su autori i ribolovci (bez administratora). `locations.total` je `null` dok lokacije (#19)
    nisu deo platforme.
    """
    return jsonify(stats.overview())


@bp.post("/reports")
@role_required(Role.ADMINISTRATOR)
def create_report():
    """Stavlja izvestaj u red i odmah vraca 202 `{"report": {"id", "status", ...}}`. Redis nedostupan: 503."""
    job = reports.enqueue_report(current_user().id)
    return jsonify({"report": reports.public_job(job)}), 202


@bp.get("/reports/<job_id>")
@role_required(Role.ADMINISTRATOR)
def report_status(job_id: str):
    """`{"report": {"id", "status", "created_at", "finished_at", "error"}}`; nepostojeci ili istekao posao: 404."""
    return jsonify({"report": reports.public_job(_job_or_404(job_id))})


@bp.get("/reports/<job_id>/pdf")
@role_required(Role.ADMINISTRATOR)
def report_pdf(job_id: str):
    """Gotov PDF kao prilog. Posao koji jos nije zavrsen (ili nije uspeo): 409 `report_not_ready`."""
    job = _job_or_404(job_id)
    data = reports.get_pdf(job_id) if job.get("status") == reports.STATUS_DONE else None
    if data is None:
        if job.get("status") == reports.STATUS_DONE:  # PDF je istekao pre posla
            raise NotFoundError(REPORT_NOT_FOUND, code="report_not_found")
        raise ConflictError("Izvestaj jos nije spreman.", code="report_not_ready")
    response = Response(data, mimetype="application/pdf")
    response.headers["Content-Disposition"] = 'attachment; filename="{}"'.format(reports.filename_for(job))
    response.headers["Cache-Control"] = "no-store"
    return response
