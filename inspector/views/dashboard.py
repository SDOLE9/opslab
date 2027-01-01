"""仪表盘（v1.0）：统计卡片 + 7 天巡检/告警趋势 + 主机状态分布 + 最近告警。"""
from datetime import datetime, timedelta

from flask import Blueprint, render_template
from flask_login import login_required

from models import Alert, Host, InspectResult, InspectRun, InspectTask

dashboard_bp = Blueprint("dashboard", __name__)

BEIJING_OFFSET = timedelta(hours=8)


@dashboard_bp.route("/")
@login_required
def index():
    utc_now = datetime.utcnow()
    local_now = utc_now + BEIJING_OFFSET
    local_today_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_start_utc = local_today_start - BEIJING_OFFSET

    latest_run = InspectRun.query.order_by(InspectRun.id.desc()).first()
    latest_pass_rate = None
    if latest_run:
        rows = InspectResult.query.filter_by(run_id=latest_run.id).all()
        if rows:
            latest_pass_rate = round(sum(1 for r in rows if r.passed) * 100 / len(rows), 1)

    stats = {
        "host_total": Host.query.count(),
        "host_online": Host.query.filter_by(status="online").count(),
        "today_runs": InspectRun.query.filter(InspectRun.started_at >= today_start_utc).count(),
        "active_alerts": Alert.query.filter_by(status="FIRING").count(),
        "tasks_total": InspectTask.query.count(),
        "latest_pass_rate": latest_pass_rate,
    }

    # 最近 7 天（按北京时间自然日）
    days = [local_now.date() - timedelta(days=i) for i in range(6, -1, -1)]
    day_labels = [d.strftime("%m-%d") for d in days]
    day_index = {d.isoformat(): i for i, d in enumerate(days)}
    since_utc = datetime.combine(days[0], datetime.min.time()) - BEIJING_OFFSET

    pass_counts = [0] * 7
    fail_counts = [0] * 7
    for r in InspectResult.query.filter(InspectResult.created_at >= since_utc).all():
        key = ((r.created_at or utc_now) + BEIJING_OFFSET).date().isoformat()
        if key in day_index:
            idx = day_index[key]
            if r.passed:
                pass_counts[idx] += 1
            else:
                fail_counts[idx] += 1

    alert_new = [0] * 7
    for a in Alert.query.filter(Alert.first_at >= since_utc).all():
        key = ((a.first_at or utc_now) + BEIJING_OFFSET).date().isoformat()
        if key in day_index:
            alert_new[day_index[key]] += 1

    alert_resolved = [0] * 7
    for a in Alert.query.filter(Alert.resolved_at >= since_utc).all():
        key = ((a.resolved_at or utc_now) + BEIJING_OFFSET).date().isoformat()
        if key in day_index:
            alert_resolved[day_index[key]] += 1

    charts = {
        "days": day_labels,
        "inspect_pass": pass_counts,
        "inspect_fail": fail_counts,
        "alert_new": alert_new,
        "alert_resolved": alert_resolved,
        "host_status": {
            "online": Host.query.filter_by(status="online").count(),
            "offline": Host.query.filter_by(status="offline").count(),
            "unknown": Host.query.filter(Host.status.notin_(["online", "offline"])).count(),
        },
    }

    recent_alerts = (
        Alert.query.filter_by(status="FIRING").order_by(Alert.last_at.desc()).limit(5).all()
    )
    host_ids = {a.host_id for a in recent_alerts}
    alert_hosts = {h.id: h for h in Host.query.filter(Host.id.in_(host_ids)).all()} if host_ids else {}

    recent_hosts = Host.query.order_by(Host.created_at.desc()).limit(5).all()
    return render_template(
        "dashboard.html", stats=stats, charts=charts, recent_hosts=recent_hosts,
        recent_alerts=recent_alerts, alert_hosts=alert_hosts,
    )
