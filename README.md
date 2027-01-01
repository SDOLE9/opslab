# OpsLab

> Linux 高可用集群 + 自研运维巡检平台（从 0 到 1 搭建）

6 节点高可用 Web 集群（Keepalived VIP + 双 Nginx + 双 Tomcat + MySQL 主从）+ Flask 运维巡检平台（paramiko SSH 采集 7 类指标）+ Prometheus / Grafana / Alertmanager 监控体系。

## 架构

```text
                         用户浏览器
                             │
                   VIP 192.168.100.100（Keepalived 主备漂移）
                             │
              ┌──────────────┴──────────────┐
            lb01 (Nginx)                 lb02 (Nginx)          ← Keepalived MASTER/BACKUP
              │  upstream 轮询              │
              └──────────────┬──────────────┘
                 ┌───────────┴───────────┐
             app01 (Tomcat :8080)    app02 (Tomcat :8080)    ← 停一台仍 200，全停才 502
                 │
             db01 (MySQL 主，binlog ROW) ──主从复制──► db02 (MySQL 从，super_read_only)

  mon01：Prometheus :9090 + Grafana :3000 + Alertmanager :9093
         ↑ 每 15s 抓取 7 台 node_exporter(:9100)，4 条告警规则

  OpsLab Inspector（自研平台，Flask + SQLAlchemy + Flask-Login + paramiko + APScheduler）
        资产台账 / 巡检任务 / SSH 采集（CPU、内存、磁盘、负载、端口、进程、HTTP）/ 巡检记录
        告警中心（生成 / 合并 / 自动恢复）/ 钉钉加签通知 / 定时巡检 / ECharts 仪表盘
        数据存 db01 MySQL（主从共享）
```

## 项目进度

- [x] Phase 0 环境规划与基线（2026-12-23）
- [x] Phase 1 单机服务 + 平台 v0.1（2026-12-29）
- [x] Phase 2 高可用 + 平台 v0.5（2027-01-01）
- [x] Phase 3 监控告警 + 平台 v1.0（2027-01-02：Prometheus/Grafana/Alertmanager + 告警合并恢复 + 钉钉加签 + 定时巡检 + 故障闭环演练）
- [x] Phase 4 日志集中 + MySQL 自动备份 + Ansible 自动化（2027-01-02：Loki/Promtail、mysqldump+timer+恢复演练、Role/Playbook 幂等下发）
- [x] Phase 5 安全加固 + CI/CD（2027-01-02：平台 Gunicorn 双节点上线、SSH/fail2ban 基线、Jenkins 自动发布 + 回滚演练）
- [ ] Phase 6 故障演练 + 收尾展示

## 核心亮点

- **应用层高可用**：Nginx upstream 双 Tomcat，停任意一台业务不中断；实测 4 次切换全部 200
- **入口层高可用**：Keepalived VRRP 虚拟 IP 主备漂移 + 优先级回切，防火墙放行 VRRP
- **数据层高可用**：MySQL 8 主从复制（ROW binlog、repl 最小权限账号、`super_read_only` 从库保护）
- **自研巡检平台**：Flask 蓝图 + SQLAlchemy 9 张表；paramiko 密钥登录每台主机一次连接，7 类只读采集项，任务/记录页面，数据切 MySQL 共享
- **监控体系**：Prometheus + node_exporter（7 节点）+ Grafana 大盘 + Alertmanager 分组去重 + 4 条告警规则
- **真实踩坑**：SELinux（unit 文件标签、Nginx/Grafana 网络访问布尔值）、MySQL `read_only` 拦不住 root、虚拟机时钟漂移、Nginx 502 排查等

## 文档

| 文档 | 说明 |
| --- | --- |
| ⭐ [项目总结（Phase 0~5）](docs/项目总结-Phase0到Phase5.md) | 复习/面试速记：完整链路、命令速查、代码说明、29 个踩坑 |
| [文档导航](docs/README.md) | 全部文档分类索引与阅读顺序 |
| [02-单机部署](docs/02-单机部署.md) / [03-高可用](docs/03-高可用.md) / [04-监控告警](docs/04-监控告警.md) / [05-日志备份与Ansible](docs/05-日志备份与Ansible.md) / [06-安全与CICD](docs/06-安全与CICD.md) | 各阶段手把手手册 |
| [phase1](docs/phase1-部署记录.md) / [phase2](docs/phase2-部署记录.md) / [phase3](docs/phase3-部署记录.md) 部署记录 | 真实验证输出与截图证据 |
| [截图清单](docs/截图清单.md) | GitHub 展示素材清单 |

## 效果预览

![巡检记录详情](docs/images/p2-task-run.png)
![Grafana 监控大盘](docs/images/p3-grafana-overview.png)
![VIP 漂移到 lb02 仍返回 200](docs/images/p2-vip-failover.png)

## 目录结构

```text
opslab/
├── README.md
├── docs/                    # 手册、精讲、部署记录、截图
│   ├── README.md            # 文档导航
│   ├── 00-操作手册.md ~ 04-监控告警.md
│   ├── phase0-复盘.md / phase1~3-部署记录.md
│   ├── A1-Tomcat从零精讲.md / PartB-Python与平台启动精讲.md / Python最小补课路线.md
│   ├── 项目总结-Phase0到Phase5.md
│   ├── 截图清单.md
│   └── images/              # 展示截图（p1-*/p2-*/p3-*）
├── configs/                 # 已入库的服务配置（Ansible 会用到）
│   ├── tomcat/tomcat.service
│   ├── nginx/opslab.conf
│   ├── prometheus/prometheus.yml、opslab-rules.yml
│   └── alertmanager/alertmanager.yml
├── scripts/init-node.sh     # 节点基线初始化脚本
├── ansible/inventory.ini    # 主机清单
└── inspector/               # 自研巡检平台（Flask）
    ├── app.py / config.py / models.py / auth.py / collector.py
    ├── views/               # dashboard、hosts、tasks、records
    ├── templates/           # Bootstrap 5 页面
    ├── requirements.txt
    └── .env.example         # 配置模板（.env 本地不入库）
```

## 快速开始（本地跑巡检平台）

```powershell
cd inspector
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
python app.py
# 浏览器打开 http://127.0.0.1:5000 ，默认 admin / admin123
```

数据库由 `inspector/.env` 的 `DATABASE_URL` 决定：不配默认 SQLite（`opslab.db`），配了连 db01 的 MySQL。详细步骤见 `docs/`。
