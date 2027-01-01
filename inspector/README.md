# OpsLab Inspector（巡检平台）

Flask + SQLAlchemy + Flask-Login + paramiko + APScheduler。

- **v0.1**：登录 + 主机管理（增删改查、搜索、筛选）
- **v0.5**：巡检任务（主机 + 7 类巡检项）、paramiko SSH 真实采集、巡检记录（列表/详情）、数据库切换到 db01 的 MySQL
- **v1.0（当前）**：告警中心（生成 / 合并 / 自动恢复 / 手动恢复）、钉钉加签通知、APScheduler 定时巡检、ECharts 仪表盘、系统设置页

## 本地运行（Windows）

```powershell
cd "C:\Users\SDOLE9\Desktop\新建文件夹 (2)\opslab\inspector"
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
python app.py
```

浏览器打开 http://127.0.0.1:5000 ，默认账号 `admin / admin123`。

- **SSH 密钥**：采集器默认使用 `~/.ssh/id_ed25519`（Windows 用户目录），可用环境变量 `SSH_KEY_PATH` 指定其他私钥。
- **数据库**：由 `inspector/.env` 的 `DATABASE_URL` 决定；未配置时默认 SQLite（`inspector/opslab.db`）。
- **定时巡检**：用 `python app.py` 启动时后台调度器自动启动（Flask debug 重载模式下只在真正干活的子进程启动，避免重复执行）；系统设置页能看到每个任务的下次执行时间。

## 配置 `.env`（本地，不提交 Git）

模板见 `.env.example`：

```ini
SECRET_KEY=<随机字符串>
DATABASE_URL=mysql+pymysql://opslab:OpsLab%402026@192.168.100.31:3306/opslab?charset=utf8mb4
# 钉钉自定义机器人（加签），也可在「系统设置」页面保存（页面配置优先于 .env）
DINGTALK_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=xxx
DINGTALK_SECRET=SECxxxxxxxx
DINGTALK_ENABLED=1
```

密码里的 `@` 要写成 `%40`。启动后 `db.create_all()` 自动建表，`ensure_admin()` 自动创建 `admin / admin123`，`ensure_schema()` 自动给旧库补 `alerts.hit_count` 列。

## 告警规则（v1.0）

1. 巡检项异常（`passed=False`）：同一「主机 + 巡检项 + 目标」没有未恢复告警 → 新建 `FIRING` 告警并发一条钉钉告警卡片；已有未恢复告警 → **合并**（`hit_count+1`、刷新最近时间/指标值，不重复发通知）。
2. 巡检项恢复正常（`passed=True`）：把对应未恢复告警置为 `RESOLVED`，记录 `resolved_at`，发一条钉钉恢复卡片。
3. 告警中心可按状态 / 级别 / 主机筛选，支持「手动恢复」（不通知）。

钉钉通知模块可单独测试：

```powershell
python notifier.py --test
```

## 巡检项（7 类）

| item_type | 采集内容 | target | threshold 示例 |
| --- | --- | --- | --- |
| CPU_USAGE | CPU 使用率(%) | 留空 | `80`（>=80 判异常） |
| MEM_USAGE | 内存使用率(%) | 留空 | `80` |
| DISK_USAGE | 磁盘使用率(%) | 挂载点 `/` | `85` |
| LOAD | 1 分钟负载 | 留空 | `2.0` |
| PORT | 端口是否监听 | 端口号 `8080` | `LISTEN` |
| PROCESS | 进程是否存活 | 进程名 `java` / `mysqld` / `nginx` | `RUNNING` |
| HTTP | HTTP 状态码 | URL `http://192.168.100.100/` | `200` |

采集器只执行只读命令（`top/free/df/ss/pgrep/curl`），每台主机建立一次 SSH 连接复用执行全部巡检项。

## 目录结构

```
inspector/
├── app.py                 # 入口：create_app、蓝图注册、默认管理员、时间过滤器、轻量迁移
├── config.py              # 配置（读 .env）
├── models.py              # 9 张表（users/hosts/inspect_*/alerts/settings）
├── collector.py           # 采集器：paramiko SSH + 7 类巡检项 + 结果落库 + 触发告警处理
├── alerting.py            # v1.0 告警服务：生成/合并/自动恢复/手动恢复 + 钉钉通知
├── notifier.py            # v1.0 钉钉加签通知（告警/恢复/测试卡片，可命令行测试）
├── scheduler.py           # v1.0 APScheduler 定时巡检（按任务 cron 同步作业）
├── auth.py                # 登录/登出
├── views/
│   ├── dashboard.py       # 仪表盘（统计卡片 + ECharts 图表数据）
│   ├── hosts.py           # 主机 CRUD
│   ├── tasks.py           # 巡检任务 CRUD + 立即执行 + cron 校验
│   ├── records.py         # 巡检记录列表/详情
│   ├── alerts.py          # 告警中心列表/筛选/手动恢复
│   └── settings.py        # 系统设置：钉钉配置、测试发送、调度器状态
├── templates/             # base / login / dashboard / hosts / tasks / records / alerts / settings
├── requirements.txt
└── .env.example
```

## 版本进度

| 版本 | 内容 | 状态 |
| --- | --- | --- |
| v0.1 | 登录 + 主机管理 | 已完成 |
| v0.5 | 巡检任务、SSH 采集、巡检记录、切 MySQL | 已完成 |
| v1.0 | 告警合并/恢复、钉钉通知、APScheduler 定时巡检、仪表盘图表、系统设置 | 已完成 |

## 已知简化

- 调度器为单进程内存作业，部署到 app01/app02 双节点时需加 `fcntl.flock` 文件锁防重复执行（Phase 5）
- 单管理员账号，角色权限后续再加
- 页面样式与 ECharts 走 CDN，离线时图表不显示但功能不受影响
