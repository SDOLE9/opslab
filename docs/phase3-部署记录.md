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

## P3-B. 巡检平台 v1.0（告警中心 + 钉钉 + 定时巡检 + 仪表盘图表）

（待执行后补充：告警中心截图、钉钉告警/恢复截图、仪表盘图表截图、定时巡检验证）

## P3-C. 故障演练

（待执行后补充）
