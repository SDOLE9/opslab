# 文档导航（docs/）

> 文档不少，按下面分类看就不乱了。**忘了前面做过什么 → 直接看 [项目总结-Phase0到Phase5.md](./项目总结-Phase0到Phase5.md)。**

## 1. 先看这两份（速查 / 复习面试）

| 文档 | 内容 | 什么时候看 |
| --- | --- | --- |
| [07-环境与账号速查表.md](./07-环境与账号速查表.md) | 节点/端口/账号/路径全表、Web 入口、发布与回滚 SOP、常见故障速查、快照版本、SELinux 调整汇总 | 日常操作、排障、面试前过一遍 |
| [项目总结-Phase0到Phase5.md](./项目总结-Phase0到Phase5.md) | 一页看懂项目、五条完整链路、时间线、命令速查表、代码文件说明、37 个踩坑合集、已完成/待办、面试速记 | 忘了细节、面试前复习 |

## 2. 主线手册（按阶段一步步做的教程）

| 文档 | 对应阶段 | 内容 |
| --- | --- | --- |
| [00-操作手册.md](./00-操作手册.md) | Phase 0 | 装 VMware、VMnet8、Rocky 模板机、克隆 7 台、改 IP/主机名、SSH 密钥、初始化脚本 |
| [01-环境规划.md](./01-环境规划.md) | Phase 0 | 节点表、网络规划、账号规范、快照规范、磁盘系统规范 |
| [02-单机部署.md](./02-单机部署.md) | Phase 1 | app01 Tomcat、db01 MySQL、lb01 Nginx 反代、A4 200/502 演练、平台 v0.1 本地运行 |
| [03-高可用.md](./03-高可用.md) | Phase 2 | P2-A 双 Tomcat、P2-B Keepalived VIP、P2-C MySQL 主从、P2-D 平台 v0.5 |
| [04-监控告警.md](./04-监控告警.md) | Phase 3 | P3-A Prometheus/Grafana/Alertmanager/node_exporter；P3-B 平台 v1.0（告警中心/钉钉/定时巡检/仪表盘）；P3-C 故障闭环演练 |
| [05-日志备份与Ansible.md](./05-日志备份与Ansible.md) | Phase 4 | P4-A Loki+Promtail 日志集中；P4-B MySQL 自动备份与恢复演练；P4-C Ansible 角色/Playbook（幂等下发 + 健康检查） |
| [06-安全与CICD.md](./06-安全与CICD.md) | Phase 5 | P5-A 平台双节点 Gunicorn 部署 + 文件锁；P5-B 安全基线（SSH/fail2ban/最小权限）；P5-C Jenkins 自动构建发布与回滚 |

## 3. 精讲 / 补课（按需查阅，不用从头读）

| 文档 | 内容 |
| --- | --- |
| [A1-Tomcat从零精讲.md](./A1-Tomcat从零精讲.md) | 逐条解释 Tomcat 安装命令/参数、unit 文件每一行、8 个踩坑、五步排障法 |
| [PartB-Python与平台启动精讲.md](./PartB-Python与平台启动精讲.md) | PATH、venv、激活原理、pip/requirements、`.gitignore` 设计、Flask 启动代码、密码哈希、SQLite vs MySQL |
| [Python最小补课路线.md](./Python最小补课路线.md) | 零基础 Python 精准补课（已附视频版清单：林粒粒呀 17 集 + 码农高天装饰器） |

## 4. 过程档案（真实部署验证记录，GitHub 展示用）

| 文档 | 内容 |
| --- | --- |
| [phase0-复盘.md](./phase0-复盘.md) | Phase 0 成果、知识点、踩坑、红线、自测题 |
| [phase1-部署记录.md](./phase1-部署记录.md) | A1/A2/A3/A4/PartB 的真实命令输出与截图证据 |
| [phase2-部署记录.md](./phase2-部署记录.md) | P2-A 双节点切换、P2-B VIP 漂移回切、P2-C 主从、P2-D 平台 v0.5 验证 |
| [phase3-部署记录.md](./phase3-部署记录.md) | P3-A 监控部署、Targets 8/8、Grafana 大盘、SELinux 踩坑；P3-B 平台 v1.0 验证；P3-C 故障闭环演练与钉钉截图 |
| [phase4-部署记录.md](./phase4-部署记录.md) | P4-A Loki+Promtail 验证与 SELinux 端口类型踩坑；P4-B 备份/恢复演练；P4-C Ansible 幂等验证 |
| [phase5-部署记录.md](./phase5-部署记录.md) | P5-A 平台上线踩坑（Python3.9 注解/SELinux 8081/502）；P5-B 加固验证；P5-C 构建 #4 成功与 #5 回滚演练 |

## 5. 展示素材

| 内容 | 位置 |
| --- | --- |
| 截图/动图打卡清单（按 Phase 列出该拍什么、已拍打勾） | [截图清单.md](./截图清单.md) |
| 所有展示截图（`p1-*`、`p2-*`、`p3-*`、`p4-*`、`p5-*`） | [images/](./images/) |

## 当前进度

| 阶段 | 状态 |
| --- | --- |
| Phase 0 环境基线 | ✅ |
| Phase 1 单机部署 + 平台 v0.1 | ✅ |
| Phase 2 高可用 + 平台 v0.5 | ✅ |
| Phase 3-A 监控基础（Prometheus/Grafana/Alertmanager/node_exporter） | ✅ |
| Phase 3-B 平台 v1.0（告警中心/钉钉/定时巡检/图表） | ✅ |
| Phase 3-C 故障演练（停 Tomcat → 告警 → 恢复闭环） | ✅ |
| Phase 4 日志集中 + 备份 + Ansible | ✅ |
| Phase 5 安全加固 + CI/CD | ✅（含截图归档与快照 v0.6-p5-cicd） |
| Phase 6 故障演练合集 + README/简历/发布 | ⏳ |

## 维护约定（自己也要遵守）

- 每完成一个步骤：先更新对应 `phaseX-部署记录.md`，再在 `截图清单.md` 打勾，截图放 `images/`（英文小写+横线命名）。
- 改过的配置文件（`/etc/nginx/conf.d/*.conf`、`keepalived.conf`、`prometheus.yml`、Jenkins groovy 等）记得 `scp` 拉回仓库 `configs/`；服务器上的代码/脚本变化要同步回 `scripts/`、`inspector/`。
- **文档与实际同步**：每完成一个 Phase，更新 `README.md`（根 + docs）、`07-环境与账号速查表.md`、`项目总结-Phase0到Phase5.md`，让状态、端口、账号、路径与线上真实一致。
- **密码、Webhook、Token、私钥绝不写进仓库**；`inspector/.env` 是本地文件，已被 `.gitignore` 忽略（07 速查表是唯一例外：实验环境密码集中记录，转 Public 前整体脱敏）。
- 提交节奏：`git status` → `git add .` → `git commit -m "说明"` → `git push origin main`（GitHub）+ `git push ci main`（app02 镜像，Jenkins 构建源）。
