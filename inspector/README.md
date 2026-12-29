# OpsLab Inspector（巡检平台）

Flask + SQLAlchemy + Flask-Login，v0.1 实现：登录 + 主机管理（增删改查、搜索、筛选）。

## 本地运行（Windows）

```powershell
cd "C:\Users\SDOLE9\Desktop\新建文件夹 (2)\opslab\inspector"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
python app.py
```

浏览器打开 http://127.0.0.1:5000 ，默认账号 `admin / admin123`。

> 默认用 SQLite（`inspector/opslab.db`），不需要 MySQL 就能跑。想重置数据：停掉服务，删掉 `opslab.db` 再启动。

## 切换到 db01 的 MySQL

复制 `.env.example` 为 `.env`，取消注释并改 `DATABASE_URL`：

```
DATABASE_URL=mysql+pymysql://opslab:OpsLab%402026@192.168.100.31:3306/opslab?charset=utf8mb4
```

密码里的 `@` 要写成 `%40`。启动后 `db.create_all()` 会自动建表。

## 目录结构

```
inspector/
├── app.py                 # 入口：create_app、蓝图注册、默认管理员
├── config.py              # 配置（读 .env）
├── models.py              # 9 张表
├── auth.py                # 登录/登出
├── views/
│   ├── dashboard.py       # 仪表盘
│   └── hosts.py           # 主机 CRUD
├── templates/             # base / login / dashboard / hosts
├── requirements.txt
└── .env.example
```

## 版本进度

| 版本 | 内容 | 状态 |
| --- | --- | --- |
| v0.1 | 登录 + 主机管理 | 本次 |
| v0.5 | 巡检任务、SSH 采集、巡检记录 | Phase 2 |
| v1.0 | 告警合并/恢复、钉钉通知、仪表盘图表 | Phase 3 |

## 已知简化

- 主机「连通性测试」按钮在 v0.5 加（依赖 paramiko）
- 单管理员账号，角色权限在 v1.0 之后再加
- 页面样式走 CDN（Bootstrap 5），离线时功能不受影响
