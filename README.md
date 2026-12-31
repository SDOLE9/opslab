# OpsLab

> 高可用 Web 运维平台：自研巡检系统（OpsLab Inspector）+ 6 节点高可用集群

## 项目状态

- [x] Phase 0 环境规划与基线
- [x] Phase 1 单机服务 + 平台 v0.1（2026-12-29 完成）
- [x] Phase 2 高可用 + 平台 v0.5（2027-01-01 完成）
- [ ] Phase 3 监控告警 + 平台 v1.0（进行中）
- [ ] Phase 3 监控告警 + 平台 v1.0
- [ ] Phase 4 日志备份 + Ansible
- [ ] Phase 5 安全加固 + CI/CD
- [ ] Phase 6 故障演练 + 收尾

## 目录

```
opslab/
├── README.md
├── docs/
│   ├── 00-操作手册.md          # Phase 0 手把手步骤
│   ├── 01-环境规划.md          # 节点、IP、命名规范
│   ├── 02-单机部署.md          # Phase 1 单机服务与平台部署
│   ├── 03-高可用.md            # Phase 2 高可用与平台 v0.5
│   ├── 04-监控告警.md          # Phase 3 监控告警与平台 v1.0
│   ├── phase2-部署记录.md       # Phase 2 真实验证档案
│   ├── phase3-部署记录.md       # Phase 3 监控告警验证档案
│   ├── A1-Tomcat从零精讲.md     # A1 命令逐条解析与踩坑复盘
│   ├── PartB-Python与平台启动精讲.md # venv/pip/Flask 启动原理精讲
│   ├── Python最小补课路线.md        # 零基础补 Python（1~2 天精准学习清单）
│   ├── phase0-复盘.md          # Phase 0 复盘
│   ├── 截图清单.md             # GitHub 展示素材打卡清单
│   └── images/                 # 展示截图与动图
├── scripts/
│   └── init-node.sh        # 节点基线初始化脚本
└── ansible/
    └── inventory.ini       # 主机清单
```

## 架构

```
用户 → VIP(Keepalived) → Nginx ×2 → Gunicorn(巡检平台) ×2 / Tomcat ×2 → MySQL 主从
                                    ↑
                     mon01: Prometheus + Grafana + Alertmanager + Loki + Ansible
```

## 快速开始

见 `docs/00-操作手册.md`。各阶段手册、踩坑复盘见 `docs/` 目录，展示截图归档在 `docs/images/`。
