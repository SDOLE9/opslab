# OpsLab

> Linux 高可用集群 + 自研运维巡检平台（从 0 到 1 搭建）

6 节点高可用 Web 集群（Keepalived VIP + 双 Nginx + 双 Tomcat + MySQL 主从）+ 自研运维巡检平台（Flask + paramiko 采集 7 类指标，Gunicorn 双节点生产部署）+ Prometheus / Grafana / Alertmanager / Loki 监控日志体系 + Ansible 幂等下发 + Jenkins CI/CD 自动发布与回滚。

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
        数据存 db01 MySQL（主从共享）

  Jenkins CI/CD（app02）：git push ci main → 自动 clone → 语法检查 → 打包分发 app01/app02
        → 切 current 软链 → 重启 Gunicorn → 健康检查(/login 200) → 失败自动回滚上一版本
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
- **自研巡检平台（生产部署）**：Flask 蓝图 + SQLAlchemy 10 张表；paramiko 密钥一次连接采集 7 类只读指标；告警生成/合并/自动恢复 + 钉钉加签通知；定时巡检（APScheduler + flock 文件锁单实例）；Gunicorn + systemd 双节点部署，VIP 8081 统一入口
- **监控体系**：Prometheus + node_exporter（7 节点）+ Grafana 大盘 + Alertmanager 分组去重 + 4 条告警规则
- **日志集中**：Loki + Promtail 采集 7 台 system/nginx/tomcat/mysql 日志，Grafana LogQL 查询
- **数据备份**：mysqldump + systemd timer 每天 02:00 → sha256 校验 → scp 到 db02 → 保留 7 天，恢复演练通过（10 表数据核对）
- **配置自动化**：Ansible Role/Playbook 幂等下发（7 台 `changed=0`），Nginx 配置/SELinux/Promtail/安全基线全走代码
- **CI/CD**：Jenkins（本地 Git 镜像）自动构建发布到双节点，健康检查失败自动回滚上一版本（回滚演练实测）
- **安全基线**：SSH 禁 root + fail2ban 防爆破 + MySQL 账号网段白名单/单库最小权限 + 敏感文件 600（Ansible 统一下发）
- **真实踩坑 37 条**：SELinux（unit 文件标签、端口类型、布尔值）、MySQL `read_only` 拦不住 root、虚拟机时钟漂移、Nginx 502、Python 3.9 注解兼容、Jenkins Java 21/Fontconfig 等

## 文档

| 文档 | 说明 |
| --- | --- |
| ⭐ [环境与账号速查表](docs/07-环境与账号速查表.md) | 一页看全：节点/端口/账号/路径/发布回滚 SOP/故障速查 |
| ⭐ [项目总结（Phase 0~5）](docs/项目总结-Phase0到Phase5.md) | 复习/面试速记：完整链路、命令速查、代码说明、37 个踩坑 |
| [文档导航](docs/README.md) | 全部文档分类索引与阅读顺序 |
| [02-单机部署](docs/02-单机部署.md) / [03-高可用](docs/03-高可用.md) / [04-监控告警](docs/04-监控告警.md) / [05-日志备份与Ansible](docs/05-日志备份与Ansible.md) / [06-安全与CICD](docs/06-安全与CICD.md) | 各阶段手把手手册 |
| [phase1](docs/phase1-部署记录.md) / [phase2](docs/phase2-部署记录.md) / [phase3](docs/phase3-部署记录.md) / [phase4](docs/phase4-部署记录.md) / [phase5](docs/phase5-部署记录.md) 部署记录 | 真实验证输出与截图证据 |
| [截图清单](docs/截图清单.md) | GitHub 展示素材清单 |

## 效果预览

![巡检记录详情](docs/images/p2-task-run.png)
![Grafana 监控大盘](docs/images/p3-grafana-overview.png)
![VIP 漂移到 lb02 仍返回 200](docs/images/p2-vip-failover.png)
![Grafana 查 Loki 日志](docs/images/p4-grafana-loki-logs.png)
![Ansible PLAY RECAP 全绿](docs/images/p4-ansible-playbook.png)
![平台仪表盘（VIP 8081 生产部署）](docs/images/p5-platform-vip.png)
![Jenkins 构建 #4 发布成功](docs/images/p5-jenkins-build-success.png)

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
│   └── images/                  # 展示截图（p1-* ~ p4-*）
├── configs/                     # 已入库的服务配置（Ansible / 手册引用）
│   ├── tomcat/tomcat.service
│   ├── nginx/opslab.conf、inspector.conf.j2
│   ├── prometheus/prometheus.yml、opslab-rules.yml
│   ├── alertmanager/alertmanager.yml
│   ├── loki/config.yml
│   ├── promtail/promtail.yml.j2、promtail.service.override.conf
│   ├── jenkins/security.groovy、job.groovy      # Jenkins 自动初始化
│   ├── fail2ban/sshd.local
│   └── systemd/opslab-inspector.service、jenkins.service、opslab-backup.{service,timer}
├── scripts/
│   ├── init-node.sh             # 节点基线初始化
│   ├── backup-mysql.sh          # MySQL 备份（db01，timer 调用）
│   ├── deploy-inspector.sh      # 平台发布（Jenkins Stage3 调用，含自动回滚）
│   └── jenkins-ci-build.sh      # Jenkins 构建（clone→语法检查→发布）
├── ansible/                     # mon01 ~/opslab/ansible 同步源
│   ├── ansible.cfg / inventory.ini
│   ├── deploy.yml / check.yml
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
- 巡检平台：`http://192.168.100.100:8081`（admin / admin123）——Gunicorn 双节点，lb01/lb02 轮询
- Jenkins：`http://192.168.100.22:8082`（admin / OpsLab@2026）→ 作业 `opslab-deploy` → Build Now 触发发布
- Grafana：`http://192.168.100.41:3000`（admin / OpsLab@2026）

**本地开发跑平台**：
```powershell
cd inspector
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
python app.py
# 浏览器打开 http://127.0.0.1:5000 ，默认 admin / admin123
```

数据库由 `inspector/.env` 的 `DATABASE_URL` 决定：不配默认 SQLite（`opslab.db`），配了连 db01 的 MySQL。完整环境信息见 [07-环境与账号速查表](docs/07-环境与账号速查表.md)，各阶段步骤见 `docs/`。
