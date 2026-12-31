# OpsLab Inspector（巡检平台）

Flask + SQLAlchemy + Flask-Login + paramiko。

- **v0.1**：登录 + 主机管理（增删改查、搜索、筛选）
- **v0.5（当前）**：巡检任务（主机 + 7 类巡检项）、paramiko SSH 真实采集、巡检记录（列表/详情）、数据库切换到 db01 的 MySQL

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

## 配置 `.env`（当前指向 db01 MySQL）

`.env` 已被 `.gitignore` 忽略，不会提交到 Git。模板见 `.env.example`：

```ini
SECRET_KEY=<随机字符串>
DATABASE_URL=mysql+pymysql://opslab:OpsLab%402026@192.168.100.31:3306/opslab?charset=utf8mb4
```

密码里的 `@` 要写成 `%40`。启动后 `db.create_all()` 自动建表，`ensure_admin()` 自动创建 `admin / admin123`。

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
├── app.py                 # 入口：create_app、蓝图注册、默认管理员
├── config.py              # 配置（读 .env）
├── models.py              # 9 张表（users/hosts/inspect_*/alerts/settings）
├── collector.py           # v0.5 采集器：paramiko SSH + 7 类巡检项 + 结果落库
├── auth.py                # 登录/登出
├── views/
│   ├── dashboard.py       # 仪表盘
│   ├── hosts.py           # 主机 CRUD
│   ├── tasks.py           # 巡检任务 CRUD + 立即执行
│   └── records.py         # 巡检记录列表/详情
├── templates/             # base / login / dashboard / hosts / tasks / records
├── requirements.txt
└── .env.example
```

## 版本进度

| 版本 | 内容 | 状态 |
| --- | --- | --- |
| v0.1 | 登录 + 主机管理 | 已完成 |
| v0.5 | 巡检任务、SSH 采集、巡检记录、切 MySQL | 已完成（待页面验收） |
| v1.0 | 告警合并/恢复、钉钉通知、APScheduler 定时巡检、仪表盘图表 | Phase 3 |

## 已知简化

- 定时调度（APScheduler）与告警通知在 Phase 3 实现，`cron_expr` 字段先保留
- 单管理员账号，角色权限在 v1.0 之后再加
- 页面样式走 CDN（Bootstrap 5），离线时功能不受影响
