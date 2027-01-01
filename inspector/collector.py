"""巡检采集器（v0.5）：通过 paramiko SSH 到目标主机执行只读命令并判定结果。

设计要点：
- 只执行只读命令（top/free/df/ss/pgrep/curl），不修改目标主机任何状态；
- 每台主机建立一次 SSH 连接，复用执行该主机的所有巡检项，减少连接开销；
- 单个巡检项失败（命令不存在/超时/解析失败）只标记该项异常，不影响同主机其他项；
- 结果写入 inspect_runs / inspect_results，并更新 host.status / last_check_at。

7 类巡检项：
  CPU_USAGE  CPU 使用率(%)       数值型，超过阈值告警   例：>= 80
  MEM_USAGE  内存使用率(%)       数值型，超过阈值告警   例：>= 80
  DISK_USAGE 磁盘使用率(%)       数值型，target=挂载点  例：target=/  >= 85
  LOAD       1 分钟负载          数值型，超过阈值告警   例：>= 2.0
  PORT       端口监听            target=端口号，期望 LISTEN
  PROCESS    进程存活            target=进程名，期望 RUNNING
  HTTP       HTTP 状态码         target=URL，期望状态码   例：threshold=200
"""
from __future__ import annotations

import os
import re
from datetime import datetime

import paramiko

from alerting import process_host_results
from models import Host, InspectResult, InspectRun, db

ITEM_TYPES = [
    ("CPU_USAGE", "CPU 使用率"),
    ("MEM_USAGE", "内存使用率"),
    ("DISK_USAGE", "磁盘使用率"),
    ("LOAD", "系统负载(1分钟)"),
    ("PORT", "端口监听"),
    ("PROCESS", "进程存活"),
    ("HTTP", "HTTP 状态码"),
]
ITEM_TYPE_LABELS = dict(ITEM_TYPES)

NUMERIC_TYPES = {"CPU_USAGE", "MEM_USAGE", "DISK_USAGE", "LOAD"}
NUMERIC_OPERATORS = {">=", ">", "<=", "<"}

_SAFE_MOUNT = re.compile(r"^/[A-Za-z0-9_./-]*$")
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,15}$")
_SAFE_URL = re.compile(r"^https?://[^\s'\"`]+$")


def key_path() -> str:
    """SSH 私钥路径，默认 Windows 用户目录 ~/.ssh/id_ed25519，可用环境变量 SSH_KEY_PATH 覆盖。"""
    return os.path.expanduser(os.getenv("SSH_KEY_PATH", "~/.ssh/id_ed25519"))


def validate_item_config(item_type: str, target: str, operator: str, threshold: str, level: str = "WARN") -> dict:
    """校验并规范化单个巡检项配置；不合法时抛 ValueError（中文提示，直接展示给用户）。"""
    item_type = (item_type or "").strip()
    target = (target or "").strip()
    operator = (operator or "").strip()
    threshold = (threshold or "").strip()
    level = (level or "WARN").strip().upper()

    if item_type not in ITEM_TYPE_LABELS:
        raise ValueError(f"未知巡检项类型：{item_type}")
    if level not in {"WARN", "CRIT"}:
        raise ValueError("级别只能是 WARN 或 CRIT")

    if item_type in NUMERIC_TYPES:
        if operator not in NUMERIC_OPERATORS:
            raise ValueError(f"{ITEM_TYPE_LABELS[item_type]} 的比较符只能是 >= > <= <")
        try:
            float(threshold)
        except ValueError:
            raise ValueError(f"{ITEM_TYPE_LABELS[item_type]} 的阈值必须是数字，例如 80") from None
        if item_type == "DISK_USAGE":
            target = target or "/"
            if not _SAFE_MOUNT.match(target):
                raise ValueError("磁盘挂载点必须以 / 开头，只能包含字母数字和 _ . / -")
        else:
            target = ""

    elif item_type == "PORT":
        if not target.isdigit() or not (1 <= int(target) <= 65535):
            raise ValueError("端口巡检的 target 必须是 1~65535 的数字端口，例如 8080")
        operator = "=="
        threshold = threshold or "LISTEN"

    elif item_type == "PROCESS":
        if not _SAFE_NAME.match(target):
            raise ValueError("进程名只能包含字母/数字/._-，长度 1~15（如 nginx、java、mysqld）")
        operator = "=="
        threshold = threshold or "RUNNING"

    elif item_type == "HTTP":
        if not _SAFE_URL.match(target):
            raise ValueError("HTTP 巡检的 target 必须是 http:// 或 https:// 开头的 URL")
        operator = "=="
        if not threshold:
            threshold = "200"
        if not threshold.isdigit() or not (100 <= int(threshold) <= 599):
            raise ValueError("HTTP 期望状态码必须是 100~599 的数字，例如 200")

    return {"item_type": item_type, "target": target, "operator": operator, "threshold": threshold, "level": level}


def _connect(host: Host, timeout: int) -> paramiko.SSHClient:
    """建立到目标主机的 SSH 连接（密钥认证）。"""
    client = paramiko.SSHClient()
    # 实验环境自动信任主机指纹；生产环境建议改为加载 known_hosts 校验
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=host.ip,
        port=int(host.ssh_port or 22),
        username=host.ssh_user or "ops",
        pkey=paramiko.Ed25519Key.from_private_key_file(key_path()),
        timeout=timeout,
        banner_timeout=timeout,
        auth_timeout=timeout,
        look_for_keys=False,
        allow_agent=False,
    )
    return client


def _build_command(item_type: str, target: str) -> str:
    """按巡检项类型拼出只读采集命令。"""
    if item_type == "CPU_USAGE":
        # top 的 %Cpu(s) 行按逗号切分，$4 形如 " 96.8 id"，Python 侧用 100 - idle 得到使用率
        return r"""LC_ALL=C top -bn1 | awk -F',' '/Cpu\(s\)/ {print $4}'"""
    if item_type == "MEM_USAGE":
        # free -m：$2=total，$7=available，使用率 = (total - available) / total * 100
        return r"""free -m | awk 'NR==2 {printf "%.1f", ($2-$7)*100/$2}'"""
    if item_type == "DISK_USAGE":
        return f"""df -P {target} | awk 'NR==2 {{gsub(/%/,"",$5); print $5}}'"""
    if item_type == "LOAD":
        return r"""awk '{print $1}' /proc/loadavg"""
    if item_type == "PORT":
        return "ss -lnt"
    if item_type == "PROCESS":
        return f"pgrep -x -- {target} >/dev/null && echo RUNNING || echo NOT_RUNNING"
    if item_type == "HTTP":
        return f"curl -s -o /dev/null -m 5 -w '%{{http_code}}' -- {target}"
    raise ValueError(f"未知巡检项类型：{item_type}")


def _run_command(client: paramiko.SSHClient, command: str, timeout: int) -> tuple[str, str]:
    _, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", "ignore").strip()
    err = stderr.read().decode("utf-8", "ignore").strip()
    return out, err


def _compare(value: float, operator: str, limit: float) -> bool:
    if operator == ">=":
        return value >= limit
    if operator == ">":
        return value > limit
    if operator == "<=":
        return value <= limit
    if operator == "<":
        return value < limit
    raise ValueError(f"不支持的比较符：{operator}")


def _evaluate(item_type: str, target: str, raw: str, operator: str, threshold: str) -> tuple[str, bool, str]:
    """把原始输出解析成 (指标值, 是否通过, 说明文字)。"""
    raw = (raw or "").strip()
    threshold = (threshold or "").strip()

    if item_type in NUMERIC_TYPES:
        if item_type == "CPU_USAGE":
            idle = float(raw.split()[0])       # "96.8 id" -> 96.8
            value = round(100.0 - idle, 1)
            label, unit = "CPU 使用率", "%"
        elif item_type == "MEM_USAGE":
            value = float(raw)
            label, unit = "内存使用率", "%"
        elif item_type == "DISK_USAGE":
            value = float(raw)
            label, unit = f"磁盘 {target} 使用率", "%"
        else:
            value = float(raw)
            label, unit = "1 分钟负载", ""
        limit = float(threshold)
        hit = _compare(value, operator, limit)
        passed = not hit
        state = "正常" if passed else "超过阈值，异常"
        return f"{value}{unit}", passed, f"{label} {value}{unit}（阈值 {operator}{threshold}{unit}）{state}"

    if item_type == "PORT":
        port = (target or "").strip()
        listening = False
        for line in raw.splitlines():
            cols = line.split()
            # ss -lnt 每行：State Recv-Q Send-Q Local Address:Port Peer Address:Port
            if len(cols) >= 4 and cols[0].upper() == "LISTEN" and cols[3].endswith(f":{port}"):
                listening = True
                break
        observed = "LISTENING" if listening else "NOT_LISTENING"
        passed = listening
        return observed, passed, f"端口 {port} " + ("正在监听，正常" if passed else "未监听，异常")

    if item_type == "PROCESS":
        running = raw.splitlines()[-1].strip() == "RUNNING" if raw else False
        observed = "RUNNING" if running else "NOT_RUNNING"
        passed = running
        return observed, passed, f"进程 {target} " + ("存活，正常" if passed else "未运行，异常")

    if item_type == "HTTP":
        code = raw.splitlines()[-1].strip() if raw else "000"
        passed = code == threshold
        return code, passed, f"{target} 返回 HTTP {code}（期望 {threshold}）" + ("，正常" if passed else "，异常")

    raise ValueError(f"未知巡检项类型：{item_type}")


def execute_task(task, trigger_type: str = "MANUAL", operator: str = "admin"):
    """执行一次巡检任务，返回落库后的 InspectRun。"""
    started = datetime.utcnow()
    hosts = list(task.hosts)
    items = sorted(task.items, key=lambda i: (i.sort or 0, i.id or 0))
    timeout = int(task.timeout_seconds or 30)

    run = InspectRun(
        task_id=task.id,
        trigger_type=trigger_type,
        status="RUNNING",
        host_total=len(hosts),
        started_at=started,
        operator=operator,
    )
    db.session.add(run)
    db.session.commit()  # 先拿到 run.id，后续结果才能挂到这次执行记录上

    success_hosts = 0
    fail_hosts = 0
    alert_total = {"created": 0, "merged": 0, "resolved": 0, "notified": 0}

    for host in hosts:
        client = None
        host_results = []
        try:
            client = _connect(host, timeout)
            success_hosts += 1
            host.status = "online"
        except Exception as exc:  # 连接失败：该主机所有巡检项记为异常
            fail_hosts += 1
            host.status = "offline"
            host.last_check_at = datetime.utcnow()
            message = f"SSH 连接失败：{type(exc).__name__}: {exc}"[:250]
            for item in items:
                result = InspectResult(
                    run_id=run.id, task_id=task.id, host_id=host.id, item_id=item.id,
                    item_type=item.item_type, target=item.target, metric_value="",
                    threshold=item.threshold, operator=item.operator, level=item.level,
                    passed=False, message=message, raw_output="",
                )
                db.session.add(result)
                host_results.append(result)
            db.session.flush()
            _merge_alert_summary(alert_total, process_host_results(host, host_results))
            continue

        host.last_check_at = datetime.utcnow()
        for item in items:
            raw = ""
            try:
                cfg = validate_item_config(item.item_type, item.target, item.operator, item.threshold, item.level)
                command = _build_command(cfg["item_type"], cfg["target"])
                raw, _err = _run_command(client, command, timeout)
                metric_value, passed, message = _evaluate(
                    cfg["item_type"], cfg["target"], raw, cfg["operator"], cfg["threshold"]
                )
            except Exception as exc:  # 单项失败不影响同主机其他项
                metric_value, passed, message = "ERROR", False, f"采集失败：{type(exc).__name__}: {exc}"[:250]
            result = InspectResult(
                run_id=run.id, task_id=task.id, host_id=host.id, item_id=item.id,
                item_type=item.item_type, target=item.target,
                metric_value=str(metric_value)[:120], threshold=item.threshold,
                operator=item.operator, level=item.level, passed=passed,
                message=message[:250], raw_output=raw[:2000],
            )
            db.session.add(result)
            host_results.append(result)
        db.session.flush()
        _merge_alert_summary(alert_total, process_host_results(host, host_results))
        try:
            client.close()
        except Exception:
            pass

    finished = datetime.utcnow()
    run.host_total = len(hosts)
    run.host_success = success_hosts
    run.host_fail = fail_hosts
    if fail_hosts == 0:
        run.status = "SUCCESS"
    elif success_hosts > 0:
        run.status = "PARTIAL"
    else:
        run.status = "FAILED"
    run.finished_at = finished
    run.duration_ms = int((finished - started).total_seconds() * 1000)
    task.last_run_at = finished
    db.session.commit()
    run.alert_summary = alert_total  # 非持久化属性，供页面 flash 提示用
    return run


def _merge_alert_summary(total: dict, part: dict) -> None:
    for key in total:
        total[key] += part.get(key, 0)
