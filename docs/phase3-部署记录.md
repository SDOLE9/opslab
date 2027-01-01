# Phase 3 部署与验证记录（监控告警 + 平台 v1.0）

> 记录 Phase 3 每个子阶段实际部署后的验证证据。教程步骤见 [`04-监控告警.md`](./04-监控告警.md)。

---

## P3-A. 监控基础（Prometheus + Grafana + Alertmanager + node_exporter）（2027-01-01 完成）

**部署拓扑**：

```text
mon01 (192.168.100.41)
├── Prometheus    :9090   采集 7 台节点 + 自身，加载 4 条告警规则
├── Alertmanager  :9093   告警分组/去重/静默（receiver 暂空，钉钉由平台 v1.0 发）
├── Grafana       :3000   数据源 Prometheus(http://127.0.0.1:9090)，大盘 Node Exporter Full
└── node_exporter :9100   mon01 自身指标
6 台业务节点（lb01/lb02/app01/app02/db01/db02）均安装 node_exporter :9100
```

**安装组件与版本**（EPEL9 + Rocky appstream，全部 `dnf install`）：

| 主机 | 组件 | 版本 |
| --- | --- | --- |
| mon01 | prometheus | 3.15.1 |
| mon01 | alertmanager | 0.34.2 |
| mon01 | grafana | 10.2.6 |
| mon01 + 6 台业务节点 | node-exporter | 1.13.1 |

**配置要点**：
- Prometheus `/etc/prometheus/prometheus.yml`：`scrape_interval: 15s`，job `node` 抓取 7 个 `:9100` 目标，`alerting` 指向 `127.0.0.1:9093`，加载 `/etc/prometheus/opslab-rules.yml`；
- 告警规则 `opslab-rules.yml`：`NodeDown`（`up{job="node"} == 0`，for 30s，critical）、`HighCpuUsage`（CPU>80%，for 1m）、`HighMemoryUsage`（内存>85%，for 1m）、`DiskUsageHigh`（根分区>85%，for 1m）；`promtool check config/rules` 通过；
- Alertmanager `/etc/prometheus/alertmanager.yml`：`group_by: [alertname, instance]`、`group_wait: 10s`、`group_interval: 30s`、`repeat_interval: 2h`、receiver `default` 暂空；
- mon01 firewalld rich rule：仅 `192.168.100.0/24` 可访问 9090/9093/3000；业务节点放行 9100/tcp 供 Prometheus 抓取；
- 配置已备份入库：`configs/prometheus/prometheus.yml`、`configs/prometheus/opslab-rules.yml`、`configs/alertmanager/alertmanager.yml`。

**验证结果**：
- mon01 四个服务 `active`；端口 `9090/9093/3000/9100` 均监听；
- Prometheus Targets：**8/8 UP**（7 个 node + 1 个 prometheus），`up` 查询全部为 1：

![Prometheus Targets 全部 UP](images/p3-prometheus-targets.png)

- Grafana：管理员密码已重置为 `OpsLab@2026`；数据源 `Prometheus`（默认，`http://127.0.0.1:9090`）创建成功；导入官方 **Node Exporter Full** 大盘（ID 1860，uid `rYdddlPWk`，28 个面板）；面板数据正常：

![Grafana Node Exporter Full 大盘](images/p3-grafana-overview.png)

**踩坑记录：SELinux 拦截 Grafana 连接 Prometheus**

- **现象**：Grafana 大盘面板报错 `Status: 401. Message: Post "http://127.0.0.1:9090/api/v1/query": dial tcp 127.0.0.1:9090: connect: permission denied`（是 permission denied 而非 connection refused）。
- **原因**：Rocky 的 SELinux 策略中 `grafana_t` 默认禁止主动连接 Prometheus 端口，对应布尔值 `grafana_can_tcp_connect_prometheus_port` 为 `off`。
- **处理**：`sudo setsebool -P grafana_can_tcp_connect_prometheus_port 1`，无需重启 Grafana，刷新页面即恢复；与 Nginx 反向代理需要 `httpd_can_network_connect=1` 是同一类 SELinux 网络访问控制。
- **启示**：在 RHEL/Rocky 系上部署服务间调用（Nginx→Tomcat、Grafana→Prometheus），除了防火墙，还要检查 SELinux 布尔值与 AVC 日志。

---

## P3-B. 巡检平台 v1.0（告警中心 + 钉钉 + 定时巡检 + 仪表盘图表）（2027-01-01 完成）

**代码改动**（`inspector/`）：

| 文件 | 作用 |
| --- | --- |
| `alerting.py`（新增） | 告警生成 / 合并 / 自动恢复 / 手动恢复 + 调用钉钉通知 |
| `notifier.py`（新增） | 钉钉自定义机器人加签（HMAC-SHA256 → Base64 → URL 编码）+ markdown 告警/恢复/测试卡片 |
| `scheduler.py`（新增） | APScheduler 定时巡检（每个启用任务一个 cron job，任务增删改同步） |
| `views/alerts.py`、`templates/alerts/list.html`（新增） | 告警中心页面（状态/级别/主机筛选、触发次数、手动恢复） |
| `views/settings.py`、`templates/settings/index.html`（新增） | 钉钉配置（存 settings 表，Webhook 打码、密钥不回显）、测试发送、调度器状态 |
| `views/dashboard.py`、`templates/dashboard.html`（重写） | 统计卡片 + ECharts 图表（7 天巡检结果、7 天告警趋势、主机状态分布）+ 未恢复告警列表 |
| `models.py`、`app.py`（修改） | `alerts` 表新增 `hit_count`；`ensure_schema()` 启动时自动补列；注册告警/设置蓝图、时间转北京时间过滤器 |
| `collector.py`、`views/tasks.py`（修改） | 采集结果接入告警处理；cron 表达式校验；任务变更后同步调度作业；执行提示带告警统计 |

**钉钉配置**（密钥只写本地 `.env`，未入库）：
- 测试群「OpsLab 告警测试」→ 自定义机器人「OpsLab 告警」→ 安全设置「加签」；
- `inspector/.env` 写入 `DINGTALK_WEBHOOK`、`DINGTALK_SECRET`；
- `python notifier.py --test` 返回 `OK: 发送成功`，钉钉群收到测试卡片。

**后端真实链路验证**（MySQL + 真实 SSH + 真实钉钉发送）：

| 步骤 | 操作 | 结果 |
| --- | --- | --- |
| 1 | 临时任务巡检 app01 端口 9998（不存在） | `NOT_LISTENING` → 告警 #3 `FIRING`，hit=1，notify=1（钉钉收到告警卡片） |
| 2 | 再执行一次（仍异常） | 仍只有 1 条告警，hit=2，notify=1（**合并，不重复发通知**） |
| 3 | app01 临时监听 9998 后再执行 | `LISTENING` → 告警 #3 自动 `RESOLVED`，记录 resolved_at，notify=2（钉钉收到恢复卡片） |
| 4 | 执行 3 个真实业务任务 | Web 14 条 / 数据 12 条 / 入口 14 条，全部 0 异常；当前 `FIRING=0`，保留已恢复告警 #3 作为演示记录 |

**定时调度验证**：
- `start_scheduler()` 启动后作业数 1（`task-1`，下次执行 `2027-01-02 00:00:00+08:00`）；
- 直接触发作业：生成 `run` 记录，`trigger_type=SCHEDULE`、`operator=scheduler`、`status=SUCCESS`。

**待补页面验收截图**：
- `p3-dashboard-overview.png`（仪表盘 ECharts 图表）
- `p3-alert-center.png`（P3-C 故障演练时的未恢复告警）
- `p3-dingtalk-alert.png`（钉钉告警 + 恢复消息）
- `p3-alert-close-loop.gif`（故障 → 告警 → 恢复闭环，可选）

## P3-C. 故障演练（2027-01-02 00:05~00:06 完成）

**演练步骤与结果**（停 app02 Tomcat → 告警 → 恢复 → 自动消警）：

| 时间（北京时间） | 操作 | 结果 |
| --- | --- | --- |
| 00:05:30 | `ssh ops@192.168.100.22 "sudo systemctl stop tomcat"` 后对「Web 节点巡检」点「立即执行」 | run #16 执行成功；app02 出现 2 条异常：`PORT 8080`（WARN，NOT_LISTENING）、`PROCESS java`（CRIT，NOT_RUNNING） |
| 00:05:32 | 平台告警中心 / 钉钉 | 生成告警 #4（PORT 8080 WARN）与 #5（PROCESS java CRIT），状态 FIRING，各发 1 条钉钉告警卡片 |
| 00:06:32 | `ssh ops@192.168.100.22 "sudo systemctl start tomcat"` 后再次「立即执行」 | run #17 全部正常（2 台主机成功、0 异常） |
| 00:06:33 | 平台告警中心 / 钉钉 | 告警 #4、#5 自动变为 RESOLVED，各发 1 条钉钉恢复卡片；`notify_count=2`（告警 + 恢复） |

**数据库证据**（`opslab.alerts`）：

| id | host | item_type | target | level | status | hit_count | notify_count | first_at (UTC) | resolved_at (UTC) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | app02 | PORT | 8080 | WARN | RESOLVED | 1 | 2 | 2027-01-01 16:05:32 | 2027-01-01 16:06:33 |
| 5 | app02 | PROCESS | java | CRIT | RESOLVED | 1 | 2 | 2027-01-01 16:05:32 | 2027-01-01 16:06:33 |

**演练截图**：

![告警中心：2 条未恢复告警](images/p3-alert-center.png)
![钉钉：2 条告警通知](images/p3-dingtalk-alert.png)
![钉钉：2 条恢复通知](images/p3-dingtalk-recovery.png)
![告警中心：恢复后全部已恢复](images/p3-alert-resolved.png)
![仪表盘 ECharts 图表](images/p3-dashboard-overview.png)
![系统设置：钉钉配置与定时巡检调度](images/p3-settings.png)

**顺带修复**：系统设置页「下次执行时间」重复加 8 小时（APScheduler `next_run_time` 已带时区，模板 `|dt` 又加了 8h）→ `scheduler_status()` 转 UTC 无时区后再交给 `|dt`，验证显示 `2027-01-02 00:30:00`。

**Phase 3 结论**：Prometheus/Grafana/Alertmanager 监控基础 + 平台 v1.0（告警合并/恢复、钉钉加签、定时巡检、ECharts 仪表盘、系统设置）+ 故障闭环演练全部完成；待拍 `v0.4-p3-monitor` 快照后进入 Phase 4（日志备份 + Ansible）。
