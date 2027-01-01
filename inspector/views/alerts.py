"""告警中心（v1.0）：告警列表、筛选、手动恢复。"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from alerting import resolve_alert
from collector import ITEM_TYPE_LABELS
from models import Alert, Host, db

alerts_bp = Blueprint("alerts", __name__, url_prefix="/alerts")


@alerts_bp.route("")
@login_required
def index():
    status = (request.args.get("status") or "FIRING").upper()
    level = (request.args.get("level") or "").upper()
    host_id = request.args.get("host_id", type=int)

    query = Alert.query
    if status in ("FIRING", "RESOLVED"):
        query = query.filter(Alert.status == status)
    if level in ("WARN", "CRIT"):
        query = query.filter(Alert.level == level)
    if host_id:
        query = query.filter(Alert.host_id == host_id)

    alerts = query.order_by(Alert.last_at.desc(), Alert.id.desc()).limit(200).all()
    hosts = Host.query.order_by(Host.id.asc()).all()
    host_map = {h.id: h for h in hosts}
    counts = {
        "firing": Alert.query.filter_by(status="FIRING").count(),
        "resolved": Alert.query.filter_by(status="RESOLVED").count(),
        "total": Alert.query.count(),
    }
    return render_template(
        "alerts/list.html", alerts=alerts, hosts=hosts, host_map=host_map,
        counts=counts, status=status, level=level, host_id=host_id,
        item_labels=ITEM_TYPE_LABELS,
    )


@alerts_bp.route("/<int:alert_id>/resolve", methods=["POST"])
@login_required
def resolve(alert_id: int):
    alert = db.get_or_404(Alert, alert_id)
    if alert.status == "FIRING":
        resolve_alert(alert)
        db.session.commit()
        flash(f"告警 #{alert.id} 已手动标记为已恢复", "success")
    return redirect(url_for("alerts.index", status=request.args.get("status") or "FIRING"))
