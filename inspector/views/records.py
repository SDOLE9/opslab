"""巡检记录（v0.5）：执行历史列表与单次执行详情。"""
from flask import Blueprint, render_template
from flask_login import login_required

from collector import ITEM_TYPE_LABELS
from models import Host, InspectResult, InspectRun, InspectTask, db

records_bp = Blueprint("records", __name__, url_prefix="/records")


@records_bp.route("")
@login_required
def index():
    runs = InspectRun.query.order_by(InspectRun.id.desc()).limit(100).all()
    tasks = {t.id: t for t in InspectTask.query.all()}
    return render_template("records/list.html", runs=runs, tasks=tasks)


@records_bp.route("/<int:run_id>")
@login_required
def detail(run_id: int):
    run = db.get_or_404(InspectRun, run_id)
    task = db.session.get(InspectTask, run.task_id)
    results = (
        InspectResult.query.filter_by(run_id=run.id)
        .order_by(InspectResult.host_id.asc(), InspectResult.id.asc())
        .all()
    )
    host_ids = {r.host_id for r in results}
    hosts = {h.id: h for h in Host.query.filter(Host.id.in_(host_ids)).all()} if host_ids else {}

    grouped: dict[int, list[InspectResult]] = {}
    for r in results:
        grouped.setdefault(r.host_id, []).append(r)

    summary = {
        "total": len(results),
        "passed": sum(1 for r in results if r.passed),
        "failed": sum(1 for r in results if not r.passed),
    }
    return render_template(
        "records/detail.html", run=run, task=task, grouped=grouped, hosts=hosts, summary=summary,
        item_labels=ITEM_TYPE_LABELS,
    )
