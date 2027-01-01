"""系统设置（v1.0）：钉钉通知配置（存 settings 表，优先级高于 .env）与定时巡检状态。"""
import os

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required

from models import InspectTask, Setting, db
from notifier import get_config, mask_webhook, send_markdown
from scheduler import scheduler_status

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


def _set_setting(key: str, value: str) -> None:
    row = db.session.get(Setting, key)
    if row:
        row.value = value
    else:
        db.session.add(Setting(key=key, value=value))


@settings_bp.route("", methods=["GET", "POST"])
@login_required
def index():
    if request.method == "POST":
        action = request.form.get("action")

        if action == "save_dingtalk":
            webhook = (request.form.get("webhook") or "").strip()
            secret = (request.form.get("secret") or "").strip()
            enabled = request.form.get("enabled") == "on"
            if webhook and not webhook.startswith("https://oapi.dingtalk.com/robot/send"):
                flash("Webhook 格式不正确，应形如 https://oapi.dingtalk.com/robot/send?access_token=...", "danger")
                return redirect(url_for("settings.index"))
            if webhook:
                _set_setting("dingtalk_webhook", webhook)
            if secret:
                _set_setting("dingtalk_secret", secret)
            _set_setting("notify_enabled", "1" if enabled else "0")
            db.session.commit()
            flash("钉钉通知配置已保存", "success")

        elif action == "test":
            ok, detail = send_markdown(
                "OpsLab 测试消息",
                "### 🟢 OpsLab 钉钉通知测试\n\n"
                "如果你看到这条消息，说明 **Webhook + 加签** 配置成功。\n",
                force=True,
            )
            flash("测试消息发送成功，请到钉钉群查看" if ok else f"发送失败：{detail}",
                  "success" if ok else "danger")

        return redirect(url_for("settings.index"))

    cfg = get_config()
    tasks = {t.id: t for t in InspectTask.query.all()}
    return render_template(
        "settings/index.html",
        cfg=cfg,
        webhook_masked=mask_webhook(cfg["webhook"]),
        scheduler=scheduler_status(),
        tasks=tasks,
        env_webhook=bool(os.getenv("DINGTALK_WEBHOOK", "").strip()),
    )
