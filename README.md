# OpsLab —— Linux 高可用集群 + 自研运维巡检平台

![Platform](https://img.shields.io/badge/platform-Rocky%20Linux%209-f00?logo=linux)
![HA](https://img.shields.io/badge/HA-Keepalived%20%2B%20Nginx%20%2B%20MySQL-blue)
![Monitor](https://img.shields.io/badge/monitoring-Prometheus%20%2B%20Grafana%20%2B%20Loki-orange)
![CI/CD](https://img.shields.io/badge/CI%2FCD-Jenkins%20auto--deploy%20%2B%20rollback-8b0000)
![IaC](https://img.shields.io/badge/IaC-Ansible%20idempotent-4b0082)

> **一句话**：从零规划 7 节点 Linux 高可用集群，并为其自研一套运维巡检平台，跑通「监控告警 → 日志集中 → 自动备份 → 配置自动化 → CI/CD 自动发布与回滚」的完整运维闭环。所有部署过程真实可复现（37 条踩坑记录 + 各阶段部署证据）。

**为什么做这个项目**：工作时接触的是单台云主机和成套交付，缺少「一套系统从规划、部署、高可用、监控到持续发布」的全局实践；于是用业余时间搭了一个贴近生产形态的实验集群，把运维岗需要的核心能力逐项落地，并自己写平台工具来管它。

## 架构

```text
                                用户浏览器
                       ┌────────────┴────────────┐
              业务 :80（Tomcat 站点）      平台 :8081（巡检平台）
                       │                          │
              VIP 192.168.100.100（Keepalived 主备漂移，平时在 lb01）
                       │
          ┌────────────┴────────────┐
        lb01 (Nginx :80/:8081)    lb02 (Nginx :80/:8081)        ← Keepalived MASTER/BACKUP
          │  upstream 轮询           │
          └────────────┬────────────┘
            ┌──────────┴──────────┐
      app01                     app02                        ← 停一台仍 200，全停才 502
      Tomcat :8080              Tomcat :8080
      Gunicorn 平台 :5000       Gunicorn 平台 :5000
      （调度器启用）             Jenkins :8082 + Git 镜像 /srv/git/opslab.git
            │                          │
            └──────────┬──────────────┘
        db01 (MySQL 主，binlog ROW) ──主从复制──► db02 (MySQL 从，super_read_only)

  mon01：Prometheus :9090 + Grafana :3000 + Alertmanager :9093 + Loki :3100 + Ansible 控制节点
         ↑ 每 15s 抓取 7 台 node_exporter(:9100)，4 条告警规则
         ← 7 台 Promtail(:9080) 推送 system/nginx/tomcat/mysql 日志到 Loki

  OpsLab Inspector（自研平台，Flask + SQLAlchemy + Flask-Login + paramiko + APScheduler + Gunicorn）
        资产台账 / 巡检任务 / SSH 采集（CPU、内存、磁盘、负载、端口、进程、HTTP）/ 巡检记录
        告警中心（生成 / 合并 / 自动恢复）/ 钉钉加签通知 / 定时巡检（文件锁单实例）/ ECharts 仪表盘

  Jenkins CI/CD（app02）：git push → 自动 clone → 语法检查 → 打包分发 app01/app02
        → 切 current 软链 → 重启 Gunicorn → 健康检查(/login 200) → 失败自动回滚上一版本
```

## 核心亮点

| 方向 | 做法 | 实测结果 |
| --- | --- | --- |
| **入口/应用层高可用** | Keepalived VIP 主备漂移 + Nginx upstream 双 Tomcat | 停单台业务零中断；VIP 漂移/回切实测通过 |
| **数据层高可用** | MySQL 8 主从（ROW binlog、repl 最小权限账号、`super_read_only` 从库保护） | 主从同步正常，从库误写被拦截 |
| **自研巡检平台** | Flask + paramiko SSH 采集 7 类指标；告警合并/自动恢复 + 钉钉加签；APScheduler + flock 文件锁单实例 | 双节点部署运行中，定时巡检每日自动执行 |
| **监控告警** | Prometheus + node_exporter×7 + Grafana 大盘 + Alertmanager 分组抑制 | Targets 全 UP；停服务 60 秒内告警到钉钉 |
| **日志集中** | Loki + Promtail 采集 system/Nginx/Tomcat/MySQL 四类日志 | Grafana LogQL 统一检索 |
| **数据备份** | mysqldump + systemd timer 每日 02:00 → sha256 → 异地保存 → 7 天保留 | 恢复演练通过（10 表数据逐项核对） |
| **配置自动化** | Ansible Role/Playbook 管理全部节点（含安全基线下发） | 重复执行 `changed=0` 幂等实测 |
| **CI/CD** | Jenkins 自动构建 → 双机发布 → 健康检查 → 失败自动回滚上一版本 | 正常发布 SUCCESS；坏版本秒级自动回滚实测 |
| **安全基线** | SSH 禁 root、fail2ban、数据库账号网段白名单 + 单库最小权限、敏感文件 600 | Ansible 统一下发，`sshd -T` / `fail2ban-client` 验证 |

## 效果预览

![巡检记录详情](docs/images/p2-task-run.png)
![Grafana 监控大盘](docs/images/p3-grafana-overview.png)
![VIP 漂移到 lb02 仍返回 200](docs/images/p2-vip-failover.png)
![Grafana 查 Loki 日志](docs/images/p4-grafana-loki-logs.png)
![Ansible PLAY RECAP 全绿](docs/images/p4-ansible-playbook.png)
![平台仪表盘（VIP 8081 生产部署）](docs/images/p5-platform-vip.png)
![Jenkins 构建 #4 发布成功](docs/images/p5-jenkins-build-success.png)
![Jenkins 构建 #5 坏版本自动回滚](docs/images/p5-jenkins-rollback.png)

## 5 分钟了解这个项目

| 想看什么 | 去哪看 |
| --- | --- |
| 全套环境信息（节点/端口/账号/路径/SOP） | [docs/07-环境与账号速查表.md](docs/07-环境与账号速查表.md) |
| 项目全貌与面试要点 | [docs/项目总结-Phase0到Phase5.md](docs/项目总结-Phase0到Phase5.md)（五条链路 + 37 条踩坑） |
| CI/CD 自动发布与回滚 | [docs/06-安全与CICD.md](docs/06-安全与CICD.md) + 上方构建 #4/#5 截图 |
| 每一步怎么做的（手把手） | [docs/README.md](docs/README.md) → 00~06 阶段手册 |
| 真实部署证据 | [docs/phase1](docs/phase1-部署记录.md) ~ [phase5](docs/phase5-部署记录.md) 部署记录 |

## 目录结构

```text
opslab/
├── README.md
├── docs/                        # 手册、精讲、部署记录、截图
│   ├── README.md                # 文档导航
│   ├── 00-操作手册.md ~ 06-安全与CICD.md
│   ├── 07-环境与账号速查表.md    # 节点/端口/账号/路径/发布回滚 SOP
│   ├── phase0-复盘.md / phase1~5-部署记录.md
│   ├── A1-Tomcat从零精讲.md / PartB-Python与平台启动精讲.md / Python最小补课路线.md
│   ├── 项目总结-Phase0到Phase5.md
│   ├── 截图清单.md
│   └── images/                  # 展示截图（p1-* ~ p5-*）
├── configs/                     # 已入库的服务配置（Ansible / 手册引用）
│   ├── tomcat/ nginx/ prometheus/ alertmanager/
│   ├── loki/ promtail/
│   ├── jenkins/security.groovy、job.groovy      # Jenkins 自动初始化
│   ├── fail2ban/sshd.local
│   └── systemd/opslab-inspector.service、jenkins.service、opslab-backup.{service,timer}
├── scripts/
│   ├── init-node.sh             # 节点基线初始化
│   ├── backup-mysql.sh          # MySQL 备份（db01，timer 调用）
│   ├── deploy-inspector.sh      # 平台发布（Jenkins 调用，含自动回滚）
│   └── jenkins-ci-build.sh      # Jenkins 构建（clone→语法检查→发布）
├── ansible/                     # Ansible 控制节点配置（mon01 同步源）
│   ├── ansible.cfg / inventory.ini / deploy.yml / check.yml
│   └── roles/common / roles/nginx
└── inspector/                   # 自研巡检平台（Flask）
    ├── app.py / config.py / models.py / auth.py / collector.py
    ├── scheduler.py / alerting.py / notifier.py   # 定时巡检 / 告警 / 钉钉
    ├── views/                   # dashboard、hosts、tasks、records、alerts、settings
    ├── templates/               # Bootstrap 5 页面
    ├── requirements.txt
    └── .env.example             # 配置模板（.env 本地不入库）
```

## 快速开始

**生产环境（虚拟机集群）**：
- 业务站点：`http://192.168.100.100`（VIP）
- 巡检平台：`http://192.168.100.100:8081`（登录账号见速查表）——Gunicorn 双节点，lb01/lb02 轮询
- Jenkins：`http://192.168.100.22:8082` → 作业 `opslab-deploy` → Build Now 触发发布
- Grafana：`http://192.168.100.41:3000`

**本地开发跑平台**：
```powershell
cd inspector
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
python app.py
# 浏览器打开 http://127.0.0.1:5000 ，默认 admin / admin123
```

数据库由 `inspector/.env` 的 `DATABASE_URL` 决定：不配默认 SQLite（`opslab.db`），配了连 db01 的 MySQL。完整环境信息见 [07-环境与账号速查表](docs/07-环境与账号速查表.md)。

## 路线图

- [x] Phase 0 环境规划与基线（2026-12-23）
- [x] Phase 1 单机服务 + 平台 v0.1（2026-12-29）
- [x] Phase 2 高可用 + 平台 v0.5（2027-01-01）
- [x] Phase 3 监控告警 + 平台 v1.0（告警合并恢复 + 钉钉加签 + 定时巡检 + 故障闭环演练）
- [x] Phase 4 日志集中 + MySQL 自动备份 + Ansible 自动化
- [x] Phase 5 安全加固 + CI/CD（平台双节点上线、SSH/fail2ban 基线、Jenkins 自动发布 + 回滚演练）
- [ ] Phase 6 收尾展示（展示版 README、简历、脱敏）
