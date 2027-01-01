"""钉钉自定义机器人通知（加签模式）。

配置优先级：数据库 settings 表（系统设置页可改） > inspector/.env（不提交 Git）：
    DINGTALK_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=xxx
    DINGTALK_SECRET=SECxxxxxxxx
    DINGTALK_ENABLED=1

命令行测试：
    python notifier.py --test
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

SETTING_KEYS = ("dingtalk_webhook", "dingtalk_secret", "notify_enabled")


def get_config() -> dict:
    """读取当前生效的钉钉配置（数据库设置优先，其次环境变量/.env）。"""
    webhook = os.getenv("DINGTALK_WEBHOOK", "").strip()
    secret = os.getenv("DINGTALK_SECRET", "").strip()
    enabled = os.getenv("DINGTALK_ENABLED", "1").strip() != "0"

    try:
        from flask import has_app_context

        if has_app_context():
            from models import Setting

            rows = {
                s.key: s.value
                for s in Setting.query.filter(Setting.key.in_(SETTING_KEYS)).all()
            }
            if rows.get("dingtalk_webhook"):
                webhook = rows["dingtalk_webhook"].strip()
            if rows.get("dingtalk_secret"):
                secret = rows["dingtalk_secret"].strip()
            if rows.get("notify_enabled") is not None:
                enabled = rows["notify_enabled"] == "1"
    except Exception:
        pass

    return {"webhook": webhook, "secret": secret, "enabled": enabled}


def mask_webhook(webhook: str) -> str:
    """隐藏 access_token，只保留末 4 位，用于页面展示。"""
    if not webhook:
        return ""
    try:
        parsed = urllib.parse.urlparse(webhook)
        params = urllib.parse.parse_qs(parsed.query)
        token = (params.get("access_token") or [""])[0]
        if token:
            masked = "****" + token[-4:]
            return f"{parsed.scheme}://{parsed.netloc}{parsed.path}?access_token={masked}"
    except Exception:
        pass
    return webhook[:40] + "..."


def _sign(secret: str, timestamp: str) -> str:
    """钉钉加签：HMAC-SHA256(secret, timestamp + "\\n" + secret) -> Base64 -> URL 编码。"""
    string_to_sign = f"{timestamp}\n{secret}"
    digest = hmac.new(
        secret.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256
    ).digest()
    return urllib.parse.quote_plus(base64.b64encode(digest))


def _build_url(webhook: str, secret: str) -> str:
    if not secret:
        return webhook
    timestamp = str(round(time.time() * 1000))
    sign = _sign(secret, timestamp)
    sep = "&" if "?" in webhook else "?"
    return f"{webhook}{sep}timestamp={timestamp}&sign={sign}"


def send_markdown(
    title: str,
    text: str,
    webhook: str | None = None,
    secret: str | None = None,
    force: bool = False,
) -> tuple[bool, str]:
    """发送 markdown 消息。返回 (是否成功, 说明)。

    webhook/secret 为 None 时读取 get_config()；force=True 时忽略“通知开关关闭”（用于测试按钮）。
    """
    cfg = get_config()
    if webhook is None:
        webhook = cfg["webhook"]
    if secret is None:
        secret = cfg["secret"]
    if not force and not cfg["enabled"]:
        return False, "钉钉通知已在系统设置中关闭"
    if not webhook:
        return False, "未配置 DINGTALK_WEBHOOK（请在系统设置或 inspector/.env 中填写）"

    payload = {"msgtype": "markdown", "markdown": {"title": title, "text": text}}
    req = urllib.request.Request(
        _build_url(webhook, secret),
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode("utf-8", "ignore") or "{}")
    except Exception as exc:  # 网络异常
        return False, f"请求失败: {type(exc).__name__}: {exc}"

    if body.get("errcode") == 0:
        return True, "发送成功"
    return False, f"钉钉返回错误: {body}"


def alert_card(host_name: str, host_ip: str, item_type: str, target: str,
               level: str, value: str, threshold: str, message: str,
               count: int = 1) -> tuple[str, str]:
    """生成「告警」markdown 卡片（title, text）。"""
    title = f"OpsLab 告警：{host_name} {item_type}"
    color = "#ff4d4f" if level == "CRIT" else "#faad14"
    text = (
        f"### 🔴 OpsLab 告警通知\n\n"
        f"- **主机**：{host_name}（{host_ip}）\n"
        f"- **巡检项**：{item_type} {target}\n"
        f"- **级别**：<font color=\"{color}\">{level}</font>\n"
        f"- **当前值**：{value}（阈值 {threshold}）\n"
        f"- **说明**：{message}\n"
        f"- **触发次数**：{count}\n"
        f"- **时间**：{time.strftime('%Y-%m-%d %H:%M:%S')}\n"
    )
    return title, text


def recovery_card(host_name: str, host_ip: str, item_type: str, target: str,
                  value: str) -> tuple[str, str]:
    """生成「已恢复」markdown 卡片（title, text）。"""
    title = f"OpsLab 恢复：{host_name} {item_type}"
    text = (
        f"### 🟢 OpsLab 告警恢复\n\n"
        f"- **主机**：{host_name}（{host_ip}）\n"
        f"- **巡检项**：{item_type} {target}\n"
        f"- **当前值**：{value}\n"
        f"- **时间**：{time.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        f"该项巡检已恢复正常，告警自动关闭。\n"
    )
    return title, text


if __name__ == "__main__":
    if "--test" in sys.argv:
        ok, msg = send_markdown(
            "OpsLab 测试消息",
            "### 🟢 OpsLab 钉钉通知测试\n\n"
            "如果你看到这条消息，说明 **Webhook + 加签** 配置成功。\n\n"
            f"- 时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n",
            force=True,
        )
        print(("OK: " if ok else "FAIL: ") + msg)
        sys.exit(0 if ok else 1)
    print("用法: python notifier.py --test")
