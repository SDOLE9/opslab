"""仪表盘。v0.1 只统计主机和告警，巡检数据等 Phase 2 接入。"""
from datetime import datetime

from flask import Blueprint, render_template
from flask_login import login_required

from models import Alert, Host, InspectRun, db

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def index():
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    stats = {
        "host_total": Host.query.count(),
        "host_online": Host.query.filter_by(status="online").count(),
        "today_runs": InspectRun.query.filter(InspectRun.started_at >= today_start).count(),
        "active_alerts": Alert.query.filter_by(status="FIRING").count(),
    }
    recent_hosts = Host.query.order_by(Host.created_at.desc()).limit(5).all()
    return render_template("dashboard.html", stats=stats, recent_hosts=recent_hosts)
