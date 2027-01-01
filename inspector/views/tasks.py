"""巡检任务（v0.5）：列表、新增、编辑、删除、立即执行。"""
from apscheduler.triggers.cron import CronTrigger
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from collector import ITEM_TYPES, execute_task, validate_item_config
from models import Host, InspectItem, InspectResult, InspectRun, InspectTask, InspectTaskHost, db
from scheduler import sync_jobs

tasks_bp = Blueprint("tasks", __name__, url_prefix="/tasks")

# 新建任务时的默认巡检项，用户可增删改
DEFAULT_ITEMS = [
    {"item_type": "CPU_USAGE", "target": "", "operator": ">=", "threshold": "80", "level": "WARN"},
    {"item_type": "MEM_USAGE", "target": "", "operator": ">=", "threshold": "80", "level": "WARN"},
    {"item_type": "DISK_USAGE", "target": "/", "operator": ">=", "threshold": "85", "level": "WARN"},
    {"item_type": "LOAD", "target": "", "operator": ">=", "threshold": "2.0", "level": "WARN"},
]


def _parse_form() -> tuple[dict, list, list[str]]:
    """解析任务表单。返回 (task_fields, selected_host_ids, form_items)；校验失败抛 ValueError。"""
    name = (request.form.get("name") or "").strip()
    cron_expr = (request.form.get("cron_expr") or "*/30 * * * *").strip()
    timeout_seconds = request.form.get("timeout_seconds", type=int) or 30
    enabled = request.form.get("enabled") == "on"
    host_ids = request.form.getlist("host_ids", type=int)

    if not name:
        raise ValueError("任务名称不能为空")
    if not (1 <= timeout_seconds <= 300):
        raise ValueError("超时时间需在 1~300 秒之间")
    try:
        CronTrigger.from_crontab(cron_expr)
    except Exception:
        raise ValueError("定时表达式不合法，应为 5 段 cron 格式，例如 */30 * * * *（每 30 分钟）") from None
    if not host_ids:
        raise ValueError("至少选择一台主机")

    names = request.form.getlist("item_type")
    targets = request.form.getlist("item_target")
    operators = request.form.getlist("item_operator")
    thresholds = request.form.getlist("item_threshold")
    levels = request.form.getlist("item_level")

    form_items = []
    for i, item_type in enumerate(names):
        if not item_type:
            continue
        raw = {
            "item_type": item_type,
            "target": targets[i] if i < len(targets) else "",
            "operator": operators[i] if i < len(operators) else ">=",
            "threshold": thresholds[i] if i < len(thresholds) else "",
            "level": levels[i] if i < len(levels) else "WARN",
        }
        try:
            form_items.append(validate_item_config(**raw))
        except ValueError as exc:
            raise ValueError(f"第 {len(form_items) + 1} 个巡检项：{exc}") from None

    if not form_items:
        raise ValueError("至少添加一个巡检项")

    fields = {"name": name, "cron_expr": cron_expr, "timeout_seconds": timeout_seconds, "enabled": enabled}
    return fields, host_ids, form_items


def _render_form(task, fields=None, host_ids=None, form_items=None):
    all_hosts = Host.query.order_by(Host.id.asc()).all()
    if fields is None:
        fields = {
            "name": task.name if task else "",
            "cron_expr": task.cron_expr if task else "*/30 * * * *",
            "timeout_seconds": task.timeout_seconds if task else 30,
            "enabled": task.enabled if task else True,
        }
    if host_ids is None:
        host_ids = [h.id for h in task.hosts] if task else []
    if form_items is None:
        if task:
            form_items = [
                {"item_type": it.item_type, "target": it.target or "", "operator": it.operator,
                 "threshold": it.threshold, "level": it.level}
                for it in sorted(task.items, key=lambda x: (x.sort or 0, x.id or 0))
            ]
        else:
            form_items = list(DEFAULT_ITEMS)
    return render_template(
        "tasks/form.html", task=task, hosts=all_hosts, item_types=ITEM_TYPES,
        fields=fields, selected_host_ids=host_ids, form_items=form_items,
    )


@tasks_bp.route("")
@login_required
def index():
    tasks = InspectTask.query.order_by(InspectTask.id.desc()).all()
    return render_template("tasks/list.html", tasks=tasks)


@tasks_bp.route("/create", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        try:
            fields, host_ids, form_items = _parse_form()
        except ValueError as exc:
            flash(str(exc), "danger")
            return _render_form(None, form_items=_raw_items())
        task = InspectTask(**fields)
        task.hosts = Host.query.filter(Host.id.in_(host_ids)).all()
        task.items = [InspectItem(sort=i, **item) for i, item in enumerate(form_items)]
        db.session.add(task)
        db.session.commit()
        _safe_sync_jobs()
        flash(f"巡检任务「{task.name}」创建成功", "success")
        return redirect(url_for("tasks.index"))
    return _render_form(None)


@tasks_bp.route("/<int:task_id>/edit", methods=["GET", "POST"])
@login_required
def edit(task_id: int):
    task = db.get_or_404(InspectTask, task_id)
    if request.method == "POST":
        try:
            fields, host_ids, form_items = _parse_form()
        except ValueError as exc:
            flash(str(exc), "danger")
            return _render_form(task, host_ids=request.form.getlist("host_ids", type=int), form_items=_raw_items())
        task.name = fields["name"]
        task.cron_expr = fields["cron_expr"]
        task.timeout_seconds = fields["timeout_seconds"]
        task.enabled = fields["enabled"]
        task.hosts = Host.query.filter(Host.id.in_(host_ids)).all()
        task.items.clear()  # delete-orphan：清空旧巡检项
        db.session.flush()
        task.items = [InspectItem(sort=i, **item) for i, item in enumerate(form_items)]
        db.session.commit()
        _safe_sync_jobs()
        flash(f"巡检任务「{task.name}」已更新", "success")
        return redirect(url_for("tasks.index"))
    return _render_form(task)


def _raw_items() -> list[dict]:
    """校验失败回显：把用户刚填的原始巡检项原样拿回来（不做规范化）。"""
    names = request.form.getlist("item_type")
    targets = request.form.getlist("item_target")
    operators = request.form.getlist("item_operator")
    thresholds = request.form.getlist("item_threshold")
    levels = request.form.getlist("item_level")
    items = []
    for i, item_type in enumerate(names):
        if not item_type:
            continue
        items.append({
            "item_type": item_type,
            "target": targets[i] if i < len(targets) else "",
            "operator": operators[i] if i < len(operators) else ">=",
            "threshold": thresholds[i] if i < len(thresholds) else "",
            "level": levels[i] if i < len(levels) else "WARN",
        })
    return items or list(DEFAULT_ITEMS)


@tasks_bp.route("/<int:task_id>/run", methods=["POST"])
@login_required
def run(task_id: int):
    task = db.get_or_404(InspectTask, task_id)
    if not task.hosts:
        flash("该任务没有关联主机，无法执行", "warning")
        return redirect(url_for("tasks.index"))
    if not task.items:
        flash("该任务没有巡检项，无法执行", "warning")
        return redirect(url_for("tasks.index"))
    run_obj = execute_task(task, trigger_type="MANUAL", operator=current_user.username)
    total = InspectResult.query.filter_by(run_id=run_obj.id).count()
    alerts = getattr(run_obj, "alert_summary", None) or {}
    alert_text = ""
    if alerts.get("created") or alerts.get("resolved"):
        alert_text = f"；告警新增 {alerts.get('created', 0)} / 合并 {alerts.get('merged', 0)} / 恢复 {alerts.get('resolved', 0)}"
    flash(
        f"「{task.name}」执行完成：成功 {run_obj.host_success} 台 / 失败 {run_obj.host_fail} 台，共 {total} 条结果，耗时 {run_obj.duration_ms} ms{alert_text}",
        "success" if run_obj.status == "SUCCESS" and not alerts.get("created") else "warning",
    )
    return redirect(url_for("records.detail", run_id=run_obj.id))


@tasks_bp.route("/<int:task_id>/delete", methods=["POST"])
@login_required
def delete(task_id: int):
    task = db.get_or_404(InspectTask, task_id)
    name = task.name
    # 先清理关联数据，避免 MySQL 外键约束阻止删除
    InspectResult.query.filter_by(task_id=task.id).delete()
    InspectRun.query.filter_by(task_id=task.id).delete()
    InspectTaskHost.query.filter_by(task_id=task.id).delete()
    db.session.delete(task)
    db.session.commit()
    _safe_sync_jobs()
    flash(f"巡检任务「{name}」已删除（含历史记录）", "info")
    return redirect(url_for("tasks.index"))


def _safe_sync_jobs() -> None:
    """任务变更后同步定时调度作业；调度器未启动（如测试环境）或同步失败时不影响页面。"""
    try:
        sync_jobs(current_app._get_current_object())
    except Exception:
        current_app.logger.exception("同步定时任务失败")
