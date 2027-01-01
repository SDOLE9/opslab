"""定时巡检调度器（v1.0）：基于 APScheduler，按任务的 cron_expr 自动执行巡检。

设计说明：
- 每个启用的巡检任务对应一个 cron 作业（job id = task-<id>），任务新增/修改/删除时调用 sync_jobs 同步；
- 作业执行时在应用上下文中调用 collector.execute_task，与手动执行走同一条链路（采集 -> 落库 -> 告警/钉钉）；
- 单进程内 max_instances=1，避免同一任务上一次还没跑完又启动下一次；
- 部署到 app01/app02 双节点时，需要再加 fcntl 文件锁防止两个节点重复执行（Phase 5 部署时处理）。
"""
from __future__ import annotations

import logging
import os
import socket
from datetime import timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

log = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None
_lock_handle = None


def _acquire_lock() -> bool:
    """用文件锁保证多节点/多 worker 只有一个进程启动调度器（Linux fcntl.flock）。"""
    global _lock_handle
    if _lock_handle is not None:
        return True
    try:
        import fcntl
    except ImportError:  # Windows 本地开发单进程，无需文件锁
        return True
    path = os.getenv("SCHEDULER_LOCK_FILE", "/tmp/opslab-scheduler.lock")
    handle = open(path, "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        log.warning("调度器文件锁被其他进程/节点持有（%s），本进程不启动调度器", path)
        return False
    handle.write(f"{socket.gethostname()} pid={os.getpid()}\n")
    handle.flush()
    _lock_handle = handle
    return True


def _run_task_job(app, task_id: int) -> None:
    """定时作业入口：在应用上下文里执行指定任务。"""
    with app.app_context():
        from collector import execute_task
        from models import InspectTask, db

        task = db.session.get(InspectTask, task_id)
        if not task or not task.enabled:
            return
        if not task.hosts or not task.items:
            log.warning("定时任务 %s 缺少主机或巡检项，跳过", task.name)
            return
        try:
            run = execute_task(task, trigger_type="SCHEDULE", operator="scheduler")
            log.info("定时巡检完成: task=%s run=%s status=%s", task.name, run.id, run.status)
        except Exception:
            log.exception("定时巡检执行失败: task=%s", task.name)


def start_scheduler(app):
    """启动后台调度器并加载当前启用的任务（多节点部署时只有抢到文件锁的节点真正启动）。"""
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    if not _acquire_lock():
        return None
    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.start()
    sync_jobs(app)
    log.info("APScheduler 已启动: host=%s pid=%s", socket.gethostname(), os.getpid())
    return _scheduler


def sync_jobs(app) -> None:
    """把数据库里启用的任务同步成调度作业（增/改/删任务后调用）。"""
    if _scheduler is None:
        return
    from models import InspectTask

    with app.app_context():
        tasks = InspectTask.query.filter_by(enabled=True).all()
        wanted = {}
        for task in tasks:
            try:
                trigger = CronTrigger.from_crontab(task.cron_expr)
            except Exception:
                log.warning("任务 %s 的 cron 表达式不合法，已跳过: %s", task.name, task.cron_expr)
                continue
            wanted[f"task-{task.id}"] = (task, trigger)

        for job in _scheduler.get_jobs():
            if job.id not in wanted:
                try:
                    job.remove()
                except Exception:
                    pass

        for job_id, (task, trigger) in wanted.items():
            _scheduler.add_job(
                _run_task_job,
                trigger=trigger,
                id=job_id,
                args=[app, task.id],
                replace_existing=True,
                max_instances=1,
                coalesce=True,
                misfire_grace_time=120,
            )


def scheduler_status() -> dict:
    """返回调度器运行状态与作业列表（供系统设置页展示）。"""
    if _scheduler is None:
        return {"running": False, "jobs": []}
    jobs = []
    for job in _scheduler.get_jobs():
        next_run = getattr(job, "next_run_time", None)
        # next_run_time 是带时区的本地时间（如 00:30+08:00）；统一转成 UTC 无时区，
        # 模板里的 |dt 过滤器会再加 8 小时显示成北京时间，避免重复加 8 小时
        if next_run is not None and next_run.tzinfo is not None:
            next_run = next_run.astimezone(timezone.utc).replace(tzinfo=None)
        jobs.append({"id": job.id, "next_run": next_run})
    jobs.sort(key=lambda j: j["id"])
    return {"running": _scheduler.running, "jobs": jobs}
