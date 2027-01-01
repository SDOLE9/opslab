"""告警服务（v1.0）：把巡检结果转成告警，并负责合并、自动恢复与钉钉通知。

核心规则：
- 巡检项异常（passed=False）：
    * 同一「主机 + 巡检项 + 目标」没有未恢复告警 -> 新建 FIRING 告警并发送钉钉「告警」卡片；
    * 已有未恢复告警 -> 合并（不重复插入、不重复发通知），hit_count +1，刷新最近时间/指标值。
- 巡检项恢复正常（passed=True）：
    * 如果存在对应的未恢复告警 -> 自动置为 RESOLVED，记录 resolved_at，并发送钉钉「恢复」卡片。
"""
from __future__ import annotations

from datetime import datetime

from models import Alert, db
import notifier


def _item_label(item_type: str) -> str:
    try:
        from collector import ITEM_TYPE_LABELS

        return ITEM_TYPE_LABELS.get(item_type, item_type)
    except Exception:
        return item_type or ""


def _notify_alert(alert: Alert, host) -> bool:
    title, text = notifier.alert_card(
        host.name, host.ip, _item_label(alert.item_type), alert.target or "",
        alert.level, alert.metric_value or "-", alert.threshold or "-",
        alert.message or "", alert.hit_count or 1,
    )
    ok, _detail = notifier.send_markdown(title, text)
    return ok


def _notify_recovery(alert: Alert, host) -> bool:
    title, text = notifier.recovery_card(
        host.name, host.ip, _item_label(alert.item_type), alert.target or "",
        alert.metric_value or "-",
    )
    ok, _detail = notifier.send_markdown(title, text)
    return ok


def process_host_results(host, results, notify: bool = True) -> dict:
    """处理一台主机本次巡检的所有结果，返回统计：created/merged/resolved/notified。"""
    now = datetime.utcnow()
    summary = {"created": 0, "merged": 0, "resolved": 0, "notified": 0}

    for r in results:
        item_type = r.item_type or ""
        target = r.target or ""
        firing = Alert.query.filter_by(
            host_id=host.id, item_type=item_type, target=target, status="FIRING"
        ).first()

        if not r.passed:
            if firing:
                firing.last_at = now
                firing.hit_count = (firing.hit_count or 1) + 1
                firing.metric_value = (r.metric_value or "")[:120]
                firing.threshold = r.threshold
                firing.level = r.level or firing.level
                firing.message = (r.message or "")[:250]
                summary["merged"] += 1
            else:
                alert = Alert(
                    host_id=host.id,
                    item_type=item_type,
                    target=target,
                    level=r.level or "WARN",
                    metric_value=(r.metric_value or "")[:120],
                    threshold=r.threshold,
                    status="FIRING",
                    message=(r.message or "")[:250],
                    first_at=now,
                    last_at=now,
                    hit_count=1,
                    notify_count=0,
                )
                db.session.add(alert)
                db.session.flush()  # 拿到 alert.id，并让后续查询能看到它
                summary["created"] += 1
                if notify and _notify_alert(alert, host):
                    alert.notify_count = 1
                    summary["notified"] += 1
        else:
            if firing:
                firing.status = "RESOLVED"
                firing.resolved_at = now
                firing.last_at = now
                firing.metric_value = (r.metric_value or "")[:120]
                firing.message = (r.message or "")[:250]
                summary["resolved"] += 1
                if notify and _notify_recovery(firing, host):
                    firing.notify_count = (firing.notify_count or 0) + 1
                    summary["notified"] += 1

    return summary


def resolve_alert(alert: Alert) -> None:
    """手动恢复告警（不发送钉钉通知）。"""
    now = datetime.utcnow()
    alert.status = "RESOLVED"
    alert.resolved_at = now
    alert.last_at = now
