from flask import Flask
from flask_login import LoginManager

from config import Config
from models import User, db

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
    from views.dashboard import dashboard_bp
    from views.hosts import hosts_bp
    from views.records import records_bp
    from views.tasks import tasks_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(hosts_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(records_bp)

    with app.app_context():
        db.create_all()
        ensure_admin()

    return app


def ensure_admin() -> None:
    """首次启动时创建默认管理员 admin / admin123。"""
    if not User.query.filter_by(username="admin").first():
        user = User(username="admin", role="admin")
        user.set_password("admin123")
        db.session.add(user)
        db.session.commit()


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
