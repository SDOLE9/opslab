"""登录 / 登出。"""
from __future__ import annotations

from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from models import User

auth_bp = Blueprint("auth", __name__)


def _safe_next(url: str | None) -> str | None:
    """只允许站内相对路径，防止开放重定向。"""
    if not url:
        return None
    if not url.startswith("/") or url.startswith("//"):
        return None
    if urlparse(url).netloc:
        return None
    return url


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=True)
            return redirect(_safe_next(request.args.get("next")) or url_for("dashboard.index"))
        flash("用户名或密码错误", "danger")

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("已退出登录", "info")
    return redirect(url_for("auth.login"))
