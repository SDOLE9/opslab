import os
from datetime import timedelta

from flask import Flask
from flask_login import LoginManager, current_user
from sqlalchemy import inspect, text

from config import Config
from models import Alert, User, db

login_manager = LoginManager()


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "请先登录"

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    from auth import auth_bp
    from views.alerts import alerts_bp
    from views.dashboard import dashboard_bp
    from views.hosts import hosts_bp
    from views.records import records_bp
    from views.settings import settings_bp
    from views.tasks import tasks_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(hosts_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(records_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(settings_bp)

    @app.template_filter("dt")
    def format_dt(value, fmt: str = "%Y-%m-%d %H:%M:%S"):
        """数据库里存的是 UTC 时间，页面展示统一转成北京时间（UTC+8）。"""
        if not value:
            return "-"
        return (value + timedelta(hours=8)).strftime(fmt)

    @app.context_processor
    def inject_nav():
        count = 0
        try:
            if current_user.is_authenticated:
                count = Alert.query.filter_by(status="FIRING").count()
        except Exception:
            pass
        return {"nav_firing_alerts": count}

    with app.app_context():
        db.create_all()
        ensure_schema()
        ensure_admin()

    return app


def ensure_schema() -> None:
    """轻量迁移：v0.5 建的 alerts 表没有 hit_count 列，这里自动补上（MySQL/SQLite 通用）。"""
    inspector = inspect(db.engine)
    if "alerts" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("alerts")}
        if "hit_count" not in cols:
            db.session.execute(text("ALTER TABLE alerts ADD COLUMN hit_count INTEGER DEFAULT 1"))
            db.session.commit()


def ensure_admin() -> None:
    """首次启动时创建默认管理员 admin / admin123。"""
    if not User.query.filter_by(username="admin").first():
        user = User(username="admin", role="admin")
        user.set_password("admin123")
        db.session.add(user)
        db.session.commit()


app = create_app()

# Gunicorn / systemd 部署：环境变量 OPSLAB_START_SCHEDULER=1 时启动调度器。
# 多 worker / 多节点场景由 scheduler._acquire_lock() 的文件锁保证只有一个进程真正运行调度器。
if os.environ.get("OPSLAB_START_SCHEDULER") == "1" and Config.SCHEDULER_ENABLED:
    from scheduler import start_scheduler

    start_scheduler(app)

if __name__ == "__main__":
    from scheduler import start_scheduler

    debug = True
    # Flask debug 模式会启动两个进程（reloader 父进程 + 真正干活的子进程），只允许子进程启动调度器，避免任务重复执行
    if Config.SCHEDULER_ENABLED and ((not debug) or os.environ.get("WERKZEUG_RUN_MAIN") == "true"):
        start_scheduler(app)
    app.run(host="127.0.0.1", port=5000, debug=debug)

import opslab_nonexistent_module_xyz  # 回滚演练：故意引入坏版本
