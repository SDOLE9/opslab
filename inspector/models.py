"""数据模型：9 张表。v0.1 只用到 users 和 hosts，其余表为后续阶段预留。"""
from datetime import datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(16), nullable=False, default="admin")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, raw: str) -> None:
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw: str) -> bool:
        return check_password_hash(self.password_hash, raw)


class Host(db.Model):
    __tablename__ = "hosts"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    ip = db.Column(db.String(64), nullable=False, index=True)
    ssh_port = db.Column(db.Integer, nullable=False, default=22)
    env = db.Column(db.String(16), nullable=False, default="prod")
    owner = db.Column(db.String(64))
    ssh_user = db.Column(db.String(32), nullable=False, default="ops")
    status = db.Column(db.String(16), nullable=False, default="unknown")
    last_check_at = db.Column(db.DateTime)
    remark = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class InspectTask(db.Model):
    __tablename__ = "inspect_tasks"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    cron_expr = db.Column(db.String(64), nullable=False)
    timeout_seconds = db.Column(db.Integer, nullable=False, default=30)
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    last_run_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    items = db.relationship("InspectItem", backref="task", cascade="all, delete-orphan")
    hosts = db.relationship("Host", secondary="inspect_task_hosts")


class InspectTaskHost(db.Model):
    __tablename__ = "inspect_task_hosts"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("inspect_tasks.id"), nullable=False)
    host_id = db.Column(db.Integer, db.ForeignKey("hosts.id"), nullable=False)


class InspectItem(db.Model):
    __tablename__ = "inspect_items"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("inspect_tasks.id"), nullable=False)
    item_type = db.Column(db.String(32), nullable=False)
    target = db.Column(db.String(128))
    operator = db.Column(db.String(16), nullable=False)
    threshold = db.Column(db.String(64), nullable=False)
    level = db.Column(db.String(16), nullable=False, default="WARN")
    sort = db.Column(db.Integer, default=0)


class InspectRun(db.Model):
    __tablename__ = "inspect_runs"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("inspect_tasks.id"), nullable=False)
    trigger_type = db.Column(db.String(16), nullable=False, default="MANUAL")
    status = db.Column(db.String(16), nullable=False, default="RUNNING")
    host_total = db.Column(db.Integer, default=0)
    host_success = db.Column(db.Integer, default=0)
    host_fail = db.Column(db.Integer, default=0)
    duration_ms = db.Column(db.Integer)
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    finished_at = db.Column(db.DateTime)
    operator = db.Column(db.String(64))


class InspectResult(db.Model):
    __tablename__ = "inspect_results"

    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(db.Integer, db.ForeignKey("inspect_runs.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer)
    host_id = db.Column(db.Integer, db.ForeignKey("hosts.id"), nullable=False, index=True)
    item_id = db.Column(db.Integer)
    item_type = db.Column(db.String(32))
    target = db.Column(db.String(128))
    metric_value = db.Column(db.String(128))
    threshold = db.Column(db.String(64))
    operator = db.Column(db.String(16))
    level = db.Column(db.String(16))
    passed = db.Column(db.Boolean)
    message = db.Column(db.String(255))
    raw_output = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Alert(db.Model):
    __tablename__ = "alerts"

    id = db.Column(db.Integer, primary_key=True)
    host_id = db.Column(db.Integer, db.ForeignKey("hosts.id"), nullable=False)
    item_type = db.Column(db.String(32), nullable=False)
    target = db.Column(db.String(128), default="")
    level = db.Column(db.String(16), nullable=False)
    metric_value = db.Column(db.String(128))
    threshold = db.Column(db.String(64))
    status = db.Column(db.String(16), nullable=False, default="FIRING", index=True)
    message = db.Column(db.String(255))
    first_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_at = db.Column(db.DateTime, default=datetime.utcnow)
    resolved_at = db.Column(db.DateTime)
    hit_count = db.Column(db.Integer, default=1)      # 同一告警被合并（重复触发）的次数
    notify_count = db.Column(db.Integer, default=0)   # 已发送钉钉通知的次数

    host = db.relationship("Host")


class Setting(db.Model):
    __tablename__ = "settings"

    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.Text)
