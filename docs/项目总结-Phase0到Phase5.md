# OpsLab 项目总结（Phase 0 ~ Phase 5）—— 复习手册 & 面试速记

> 用途：你可能隔几天忘了细节，看这一份就能把整个项目捡起来。
> 覆盖时间：2026-12-20 ~ 2027-01-02（Phase 0 ~ 5 已完成；Phase 6 收尾展示待做）。
> 想看每一步的原始操作：`docs/README.md` 里有全部文档导航。

---

## 一、一页看懂：这个项目到底在做什么？

**一句话**：我们模拟了一家公司的生产网站系统，并自己写了一套"物业巡检队"去管它。

它由**两条线**组成，不要混：

| 线 | 是什么 | 谁做的 | 现在状态 |
| --- | --- | --- | --- |
| **业务环境线**（模拟真实公司网站） | 6 台 Linux 组成高可用 Web 集群：Nginx 入口（VIP）→ 双 Tomcat 后端 → MySQL 主从数据库 | 部署现成的开源软件并运维 | ✅ 高可用已完成 |
| **自研平台线**（简历上的"自研系统"） | **OpsLab Inspector 巡检平台**：Flask 写的 Web 后台，登录、主机资产、巡检任务、SSH 采集 7 类指标、巡检记录、告警中心、钉钉通知、定时巡检、ECharts 仪表盘 | 你自己维护的 Python 代码 | ✅ v1.0 完成 |
| **监控线**（Phase 3 新增） | Prometheus + Grafana + Alertmanager + node_exporter 监控 7 台机器；Loki + Promtail 集中日志 | 部署开源监控 | ✅ 监控 + 日志完成 |
| **自动化线**（Phase 4 新增） | Ansible 批量下发配置/健康检查；MySQL 自动备份（mysqldump + timer）→ db02 | 自己写 Playbook / 脚本 | ✅ 完成 |
| **CI/CD 线**（Phase 5 新增） | Jenkins（app02:8082）：推代码 → 语法检查 → 双机发布 → 健康检查 → 失败自动回滚；平台 Gunicorn 双节点生产部署 | 自己写发布/回滚脚本 + Jenkins 作业 | ✅ 完成（含回滚演练） |

**三个"看"与"管"的分工（面试常问）**：
- **Grafana/Prometheus**：解决"**看**"——持续采集指标、画大盘曲线、趋势和容量分析；
- **自研巡检平台**：解决"**管**"——资产台账、按任务做业务语义巡检（端口、进程、HTTP、磁盘阈值）、留巡检记录、**告警生成/合并/自动恢复 + 钉钉加签通知 + 定时巡检 + 仪表盘图表**；
- **Loki/Promtail（Phase 4）**：解决"**查日志**"——7 台节点日志集中到 mon01，Grafana Explore 用 LogQL 检索；
- 两者互补，不重复造轮子。

### 节点表（7 台虚拟机，VMware NAT 网络 `192.168.100.0/24`，网关 `.2`）

| 主机 | IP | 角色 | 装了什么 |
| --- | --- | --- | --- |
| template | 192.168.100.10 | 克隆母机（**保持关机，别动**） | 基线模板 |
| lb01 | 192.168.100.11 | 主入口 | Nginx + Keepalived（MASTER，优先级 100） |
| lb02 | 192.168.100.12 | 备入口 | Nginx + Keepalived（BACKUP，优先级 90） |
| app01 | 192.168.100.21 | 应用节点 1 | Tomcat 10.1.63（8080）+ **Gunicorn 巡检平台（5000，有调度器）** |
| app02 | 192.168.100.22 | 应用节点 2 | Tomcat 10.1.63（8080）+ **Gunicorn 巡检平台（5000）** + **Jenkins(8082)** + 本地 Git 镜像 /srv/git/opslab.git |
| db01 | 192.168.100.31 | MySQL 主库 | MySQL 8.0.46（3306，可写，binlog） |
| db02 | 192.168.100.32 | MySQL 从库 | MySQL 8.0.46（3306，只读，super_read_only） |
| mon01 | 192.168.100.41 | 监控/日志/自动化控制节点 | Prometheus(9090) + Grafana(3000) + Alertmanager(9093) + **Loki(3100)** + node_exporter(9100) + Promtail(9080) + **Ansible 控制节点** |
| **VIP** | **192.168.100.100** | 虚拟 IP（Keepalived 管理） | 平时在 lb01，lb01 挂了自动漂 lb02 |

- 7 台机器都装了 `node_exporter`（9100），被 mon01 的 Prometheus 抓取；也都装了 **Promtail**，把系统/Nginx/Tomcat/MySQL 日志推到 mon01 的 Loki。
- db01 每天 02:00 由 systemd timer 触发 `mysqldump` 备份，自动 scp 到 db02 并保留 7 天。
- 所有机器：Rocky Linux 9、时区 Asia/Shanghai、chrony 时间同步、SELinux Enforcing、firewalld 开启、ops 用户（wheel + sudo 免密 + SSH 密钥登录，root 禁止 SSH 登录）。
- 实验环境统一密码/密钥不写进本总结；MySQL/平台连接信息在 `inspector/.env`（本地文件，已 gitignore）。

### 五条核心链路（背下来就能讲项目）

```text
① 用户访问业务链路（高可用）
浏览器 → http://192.168.100.100（VIP，平时在 lb01）
       → lb01 Nginx :80（upstream 轮询 app01/app02）
       → app01:8080 或 app02:8080 的 Tomcat
   故障：停 app01 → Nginx 自动把请求转给 app02（仍 200）；两台都停才 502；
         停 lb01 的 Keepalived → VIP 漂到 lb02，访问不中断；lb01 恢复 → VIP 自动回切。

② 自研巡检平台链路（v1.0，Gunicorn 双节点生产部署）
浏览器 → http://192.168.100.100:8081（VIP → lb01/lb02 Nginx :8081 轮询）
   → app01:5000 / app02:5000 的 Gunicorn（systemd 托管，2 worker；本地开发才用 python app.py 跑 127.0.0.1:5000）
   → 登录 admin → 巡检任务「立即执行」（或定时任务按 cron 自动触发，flock 文件锁 + 主备开关保证全集群只有一个调度器）
   → collector.py 用 paramiko + 私钥 ~/.ssh/id_ed25519 SSH 到目标主机（ops 用户）
   → 在目标机执行只读命令：top / free / df / ss / pgrep / curl
   → 解析判定（正常/异常）→ 写入 inspect_runs + inspect_results（db01 的 MySQL）
   → alerting.py 处理告警：异常→新建/合并 FIRING 告警并发钉钉；恢复→置 RESOLVED 并发恢复卡片
   → db01 通过 binlog 实时复制到 db02 → 页面展示巡检记录 / 告警中心 / 仪表盘图表。

③ 监控链路（P3-A）
7 台 node_exporter(:9100) ← 每 15 秒被 mon01 的 Prometheus(:9090) 拉取
   → 加载告警规则 opslab-rules.yml（NodeDown / CPU / 内存 / 磁盘）
   → 告警送 Alertmanager(:9093)（分组去重；钉钉通知由平台 v1.0 负责）
   → Grafana(:3000) 用 Prometheus 做数据源，展示 Node Exporter Full 大盘。

④ 日志链路（P4-A）
7 台节点 Promtail(:9080，root 运行) 采集 /var/log/messages、Nginx、Tomcat、MySQL 日志
   → HTTP push 到 mon01 的 Loki(:3100，数据存 /var/lib/loki)
   → Grafana Explore 选 Loki 数据源，用 LogQL 查：{job="nginx"} / {job="tomcat",host="app01"} 等。

⑤ CI/CD 发布链路（P5-C）
开发机 git push ci main → app02 本地 Git 镜像 /srv/git/opslab.git
   → Jenkins(app02:8082) 作业 opslab-deploy 自动构建：
     clone → venv Python 3.9 ast.parse 语法检查 → deploy-inspector.sh 打包（排除 .env）
     → scp 分发 app01/app02 解压到 /opt/opslab/releases/<构建号>/inspector
     → 切 current 软链 → systemctl restart opslab-inspector
     → 两台 GET /login 必须 200；任一失败自动切回上一版本（回滚），构建标 FAILURE
   实测：构建 #4 正常发布 SUCCESS；构建 #5 坏版本自动回滚 releases/4 演练通过。
```

---

## 二、时间线：每个阶段完成了什么（含产出物）

| 阶段 | 时间 | 做了什么 | 产出/证据 |
| --- | --- | --- | --- |
| **Phase 0** 环境基线 | 12/20 ~ 12/23 | 装 VMware、VMnet8 网段规划；安装 Rocky 9 minimal 模板机；克隆 7 台；静态 IP（nmcli）、主机名、/etc/hosts、chrony 时间、ops 用户 + sudo 免密 + SSH 密钥加固、firewalld、SELinux 保持 Enforcing；写幂等初始化脚本 | `scripts/init-node.sh`、`docs/00-操作手册.md`、`docs/01-环境规划.md`、`docs/phase0-复盘.md`、快照 `v0.1-baseline` |
| **Phase 1** 单机部署 + 平台 v0.1 | 12/24 ~ 12/29 | app01 装 JDK17 + Tomcat 10.1.63（systemd 托管、`catalina.sh run`、JAVA_HOME 自动探测）；db01 装 MySQL 8.0.46（安全初始化、建 opslab 库/账号、3306 只放内网）；lb01 装 Nginx 反代（upstream 指向 app01:8080、SELinux 放行）；A4 演练 200→停 Tomcat→502→恢复；平台 v0.1（Flask + SQLite：登录 + 主机 CRUD） | 截图 `p1-tomcat-browser.png`、`p1-nginx-proxy-200.png`、`p1-nginx-502.png`、`p1-inspector-login.png`、`p1-inspector-hosts.png`；`docs/02-单机部署.md`、`docs/phase1-部署记录.md`、`docs/A1-Tomcat从零精讲.md`、`docs/PartB-Python与平台启动精讲.md` |
| **Phase 2** 高可用 + 平台 v0.5 | 12/29 ~ 1/1 | **P2-A** app02 装 Tomcat，lb01 upstream 加第二台，故障切换 4 个状态码全 200；**P2-B** lb02 装 Nginx，两台配 Keepalived，VIP 192.168.100.100 漂移+回切均 200；**P2-C** db01→db02 MySQL 主从（ROW binlog、repl 账号、从库 super_read_only），`SHOW REPLICA STATUS` 两个 Yes，同步测试通过；**P2-D** 平台 v0.5：paramiko SSH 采集 7 类巡检项、任务/记录页面、数据库切 db01 MySQL，6 主机 3 任务执行全绿 | 截图 `p2-*`（9 张）；`docs/03-高可用.md`、`docs/phase2-部署记录.md`；快照 `v0.3-p2-ha` |
| **Phase 3-A** 监控基础 | 1/1 | mon01 装 Prometheus 3.15.1 / Alertmanager 0.34.2 / Grafana 10.2.6 / node_exporter 1.13.1；6 台业务节点装 node_exporter；Prometheus 抓 7 节点 + 自身 **8/8 UP**；配 4 条告警规则；Grafana 加数据源、导入 Node Exporter Full 大盘；修 SELinux 导致 Grafana 连不上 Prometheus 的坑 | 截图 `p3-prometheus-targets.png`、`p3-grafana-overview.png`；`docs/04-监控告警.md`、`docs/phase3-部署记录.md` |
| **Phase 3-B** 平台 v1.0 | 1/1 ~ 1/2 | 建钉钉测试群 + 自定义机器人（加签），Webhook/密钥写 `.env`；新增 `alerting.py`（告警生成/合并/自动恢复/手动恢复）、`notifier.py`（HMAC-SHA256 加签 + 告警/恢复卡片）、`scheduler.py`（APScheduler 按 cron 定时巡检）、告警中心页、系统设置页（钉钉配置 + 测试发送 + 调度器状态）；仪表盘重写（ECharts 3 图 + 未恢复告警）；`alerts` 表加 `hit_count` 自动迁移；页面时间统一转北京时间 | 截图 `p3-alert-center.png`、`p3-dingtalk-alert.png`、`p3-dingtalk-recovery.png`、`p3-alert-resolved.png`、`p3-dashboard-overview.png`、`p3-settings.png`；`docs/04-监控告警.md` P3-B、`docs/phase3-部署记录.md` |
| **Phase 3-C** 故障演练 | 1/2 00:05~00:06 | 停 app02 Tomcat → 执行「Web 节点巡检」→ app02 `PORT 8080` WARN + `PROCESS java` CRIT 两条未恢复告警 → 钉钉 2 条告警卡片；启 Tomcat → 再执行 → 61 秒后自动恢复 → 钉钉 2 条恢复卡片（`notify_count=2`） | 截图 `p3-alert-center.png`、`p3-dingtalk-*.png`、`p3-alert-resolved.png`；快照 `v0.4-p3-monitor` |
| **Phase 4** 日志集中 + 备份 + Ansible | 1/2 | **P4-A** mon01 装 Loki 2.9.17 + 7 台 Promtail（RPM 来自 rpm.grafana.com，Windows 下载后 scp）；采集 system/nginx/tomcat/mysql；Grafana 加 Loki 数据源，修 SELinux 3100 端口类型；**P4-B** db01 `mysqldump` 备份脚本 + systemd timer 每天 02:00 + scp 到 db02 + 7 天保留 + 恢复演练（10 表/6 主机/3 任务/9 记录/3 告警）；**P4-C** mon01 装 Ansible + 7 台免密 + `roles/common`、`roles/nginx`、`deploy.yml`、`check.yml`，修复 python3-libselinux/libsemanage 依赖后实现幂等（`changed=0 failed=0`） | 手册 `docs/05-日志备份与Ansible.md`、`docs/phase4-部署记录.md`、`ansible/`、`configs/loki`、`configs/promtail`、`scripts/backup-mysql.sh`；截图 `p4-grafana-loki-logs.png`、`p4-ansible-playbook.png`（待补） |
| **Phase 5** 安全 + CI/CD | 1/2 凌晨 | **P5-A** 平台双节点生产部署：opslab 服务用户/venv/Gunicorn systemd（0.0.0.0:5000）/current 软链发布目录/文件锁单实例调度器；lb 8081 反代走 VIP，踩坑 Python3.9 注解、SELinux 8081 transproxy、502；**P5-B** Ansible 7 台下发 SSH 基线（PermitRootLogin no 等）+ fail2ban + MySQL 账号最小化核对，幂等 changed=0；**P5-C** app02 Jenkins war 2.580.3（JRE21+fontconfig）+ init.groovy 自动建 admin/作业 + /srv/git bare 镜像；构建 #4 正常发布 SUCCESS、构建 #5 坏版本自动回滚 releases/4 演练 | 手册 `docs/06-安全与CICD.md`、`docs/phase5-部署记录.md`；`scripts/deploy-inspector.sh`、`scripts/jenkins-ci-build.sh`、`configs/jenkins/`、`configs/systemd/jenkins.service`（截图待补 3 张） |
| **Phase 6** 收尾展示 | 待做 | 故障演练合集、README 展示、演示视频、简历、GitHub 转 Public（先脱敏） | — |

### 目前仓库里展示素材（`docs/images/`）

| 文件 | 内容 |
| --- | --- |
| `p1-tomcat-browser.png` | app01 的 Tomcat 页面（8080） |
| `p1-nginx-proxy-200.png` / `p1-nginx-502.png` | lb01 反代正常 200 / 停 Tomcat 后 502 |
| `p1-inspector-login.png` / `p1-inspector-hosts.png` | 平台 v0.1 登录页 / 主机列表 |
| `p2-app02-tomcat.png` | app02 的 Tomcat 页面 |
| `p2-failover-curl.png` | 双节点故障切换 4 次全 200 的终端记录 |
| `p2-keepalived-vip.png` | 浏览器访问 VIP 看到 Tomcat |
| `p2-vip-before-failover.png` / `p2-vip-failover.png` / `p2-vip-failback.png` | VIP 初始在 lb01 / 漂到 lb02 / 回切 lb01 三张证据 |
| `p2-mysql-replication.png` / `p2-mysql-master-config.png` / `p2-mysql-repl-user.png` | 主从两个 Yes / 主库配置 / repl 最小权限 |
| `p2-hosts-6.png` / `p2-tasks-list.png` / `p2-task-run.png` | 平台 v0.5 六台主机在线 / 3 个巡检任务 / 巡检记录全绿 |
| `p3-prometheus-targets.png` | Prometheus Targets 8/8 UP |
| `p3-grafana-overview.png` | Grafana Node Exporter Full 大盘 |
| `p3-dashboard-overview.png` | 平台仪表盘（ECharts 3 图 + 01-02 异常数据） |
| `p3-alert-center.png` / `p3-alert-resolved.png` | 告警中心 2 条未恢复 / 恢复后 3 条已恢复 |
| `p3-dingtalk-alert.png` / `p3-dingtalk-recovery.png` | 钉钉 2 条告警卡片 / 2 条恢复卡片 |
| `p3-settings.png` | 系统设置（钉钉已配置 + 调度器运行中） |
| `p4-grafana-loki-logs.png` | Grafana Explore（Code 模式）查 Loki：`{job="nginx"}` 看到 lb01/lb02 日志 |
| `p4-ansible-playbook.png` | `ansible-playbook check.yml` 输出，PLAY RECAP 7 台全 `ok=2 changed=0 failed=0` |

---

## 三、命令速查表（按类整理，忘了就翻这里）

> 阅读方法：每条 = **命令 → 大白话干什么 → 关键参数/注意点**。不用背，混个眼熟，用几次就记住了。

### 3.1 登录、网络、时间（PowerShell 与 Linux 通用习惯）

| 命令 | 干什么 / 关键参数 |
| --- | --- |
| `ssh ops@192.168.100.21` | 用 ops 账号密钥登录 app01。**必须用 IP**，`app01` 这个名字只写在虚拟机 /etc/hosts 里，Windows 不认识 |
| `ssh ops@IP "命令1; 命令2"` | 连上去按顺序执行多条命令并返回结果，然后自动断开；不用先登录再 `exit` |
| `ssh -t ops@IP "sudo ..."` | 需要输入密码或 TTY 时加 `-t` 强制分配终端（首次跑脚本时用到） |
| `hostname` / `hostname -I` | 看当前主机名 / IP——**敲命令前确认自己在哪台机器** |
| `ip -br a show ens160` | 简洁查看 ens160 网卡地址（VIP 漂移就看它） |
| `date` | 看系统时间；虚拟机久关后可能漂移，先看它 |
| `sudo chronyc makestep` | 立即把时间大步校正到 NTP 时间（配合 `systemctl restart chronyd`）；不校正日志时间会错乱 |
| `Test-NetConnection IP -Port 22`（PowerShell） | 测目标 22 端口通不通，返回 `TcpTestSucceeded : True` 即在线 |

### 3.2 服务托管（systemd）

| 命令 | 干什么 / 参数 |
| --- | --- |
| `sudo systemctl daemon-reload` | 改了 `.service` 文件后让 systemd 重新读取配置（不改不生效） |
| `sudo systemctl enable --now tomcat` | `enable` 设开机自启（建软链接），`--now` 顺便立即启动 |
| `sudo systemctl start / stop / restart / reload X` | 启动 / 停止 / 重启 / **平滑重载**（Nginx 改配置用 reload，不中断连接） |
| `systemctl is-active X` | 只输出一个词：`active` / `inactive` / `failed` |
| `systemctl status X --no-pager -l` | 看详细状态；`--no-pager` 不分页直接打印（否则按 q 退出） |
| `sudo journalctl -u tomcat -n 50 --no-pager` | 看某个服务的最近 50 行日志——**服务起不来第一件事就是看它** |
| `sudo systemctl reset-failed tomcat` | 清空失败计数（连续重启失败 5 次后 systemd 会熔断拒绝再启动） |
| `sudo ss -lntp \| grep 8080` | 看谁在监听端口：`-l` 监听中、`-n` 数字端口、`-t` TCP、`-p` 显示进程（要 sudo） |

### 3.3 防火墙（firewalld）

| 命令 | 干什么 / 参数 |
| --- | --- |
| `sudo firewall-cmd --permanent --add-port=8080/tcp` | 永久放行 TCP 8080；**不加 `--permanent` 重启后失效，加了必须 reload 才立即生效** |
| `sudo firewall-cmd --reload` | 重新加载防火墙规则，让 `--permanent` 生效 |
| `sudo firewall-cmd --permanent --add-service=http` | 放行预定义服务（http 就是 80/tcp） |
| `sudo firewall-cmd --permanent --add-rich-rule='rule family="ipv4" source address="192.168.100.0/24" port port="3306" protocol="tcp" accept'` | 精细规则：只允许 `192.168.100.0/24` 网段访问 3306（比直接 `--add-port` 安全） |
| `sudo firewall-cmd --permanent --add-rich-rule='rule protocol value="vrrp" accept'` | 放行 VRRP 协议（IP 协议号 112），Keepalived 主备心跳用，不放会脑裂 |
| `sudo firewall-cmd --list-ports` / `--list-rich-rules` | 查看已放行端口 / 精细规则 |

### 3.4 SELinux（Rocky 默认 Enforcing，不关）

| 命令 | 干什么 / 参数 |
| --- | --- |
| `getenforce` | 看 SELinux 模式（Enforcing 强制 / Permissive 只记录） |
| `ls -Z 文件` | 看文件的安全上下文标签，如 `system_u:object_r:tomcat_unit_file_t:s0` |
| `sudo restorecon -v 文件` | 把文件标签恢复成该目录默认类型（`mv` 从 /tmp 带错标签时用） |
| `sudo setsebool -P httpd_can_network_connect 1` | 允许 Nginx(httpd) 主动连后端端口（不开 → 反代 502） |
| `sudo setsebool -P grafana_can_tcp_connect_prometheus_port 1` | 允许 Grafana 连 Prometheus 的 9090（不开 → 面板报 `connect: permission denied`） |
| `sudo ausearch -m avc -ts recent` | 查最近 SELinux 拒绝日志（AVC denial），排障用 |

> 记住：**SELinux 管"进程能干什么动作"，防火墙管"网络包能不能进来"**，两个都要过。

### 3.5 Java / Tomcat

| 命令 | 干什么 / 参数 |
| --- | --- |
| `sudo dnf install -y java-17-openjdk-headless` | 装 JDK 17（headless 无图形界面版，省资源）；`-y` 自动确认 |
| `curl -O https://.../apache-tomcat-10.1.63.tar.gz` | `-O`（大写 O）用远端文件名下载到当前目录；**不加 `-O` 会打印到屏幕** |
| `ls -lh *.tar.gz` | 看包大小（12M 是二进制包，8M 左右带 `-src` 是源码包，不能用） |
| `sudo useradd -r -m -s /sbin/nologin tomcat` | 建系统账号（`-r`）带家目录（`-m`）禁止登录 shell（`-s nologin`） |
| `sudo tar -xzf xxx.tar.gz -C /opt/tomcat --strip-components=1` | `x` 解包、`z` gzip、`f` 指定文件；`-C` 解压到目标目录；`--strip-components=1` 剥掉最外层版本目录 |
| `sudo chown -R tomcat:tomcat /opt/tomcat` | `-R` 递归改所有者，Tomcat 用户要能写 logs/temp/work |
| `JAVA_HOME=$(dirname $(dirname $(readlink -f $(which java))))` | 自动探测 JDK 根目录：`which java` → `readlink -f` 找真实路径 → 两次 `dirname` 去掉 `/bin/java` |
| `sudo tee /etc/systemd/system/tomcat.service <<EOF ... EOF` | 用 root 权限写文件；**`<<EOF` 不加引号会替换 `$JAVA_HOME`，加 `'EOF'` 则原样写入**（Nginx 配置里 `$host` 就需要加引号） |
| `ExecStart=/opt/tomcat/bin/catalina.sh run` | unit 里必须 `run` 前台运行，systemd 才能盯住进程；`startup.sh` 会后台退出导致服务状态异常 |
| `curl -sI http://127.0.0.1:8080 \| head -1` | `-I` 只看响应头、`-s` 安静、`head -1` 只看状态行（期望 `HTTP/1.1 200`） |

### 3.6 Nginx

| 命令 | 干什么 / 参数 |
| --- | --- |
| `sudo nginx -t` | 检查配置语法，`syntax is ok` + `test is successful` 才可重载 |
| `sudo systemctl reload nginx` | 平滑加载新配置（不丢当前连接） |
| `sudo tail -n 5 /var/log/nginx/error.log` | 看 Nginx 错误日志；502 时会有 `connect() failed (111: Connection refused) ... upstream` |
| `curl.exe -s -o NUL -w "%{http_code}\n" http://...`（PowerShell） | 只输出 HTTP 状态码；Windows 用 `curl.exe` 避免和 PowerShell 别名冲突；中文标签乱码用英文或先 `chcp 65001` |

**`/etc/nginx/conf.d/opslab.conf` 核心结构**：
```nginx
upstream app_upstream {               # 后端池（默认轮询 + 故障转移）
    server 192.168.100.21:8080;
    server 192.168.100.22:8080;
}
server {
    listen 80 default_server;         # 80 端口，并作为默认站点（按 IP 访问也进这里）
    server_name _;
    location / {
        proxy_pass http://app_upstream;              # 转发给后端池
        proxy_set_header Host $host;                 # 把原始 Host 传给后端
        proxy_set_header X-Real-IP $remote_addr;     # 把客户端真实 IP 传给后端
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

### 3.7 Keepalived（VIP 高可用）

| 命令 | 干什么 / 参数 |
| --- | --- |
| `sudo dnf install -y keepalived` | 装 Keepalived；配置在 `/etc/keepalived/keepalived.conf` |
| `sudo systemctl enable --now keepalived` | 启动并开机自启 |
| `ip -br a show ens160` | 看 VIP `192.168.100.100/24` 此刻在谁身上 |
| `sudo journalctl -u keepalived -n 15 --no-pager` | 看 `Entering MASTER/BACKUP STATE` 角色切换日志 |

**配置关键项**（lb01 / lb02 只有 3 处不同）：

| 配置 | lb01 | lb02 | 含义 |
| --- | --- | --- | --- |
| `router_id` | LB01 | LB02 | 本机在 Keepalived 里的名字 |
| `state` | MASTER | BACKUP | 初始角色（最终按优先级竞选） |
| `priority` | 100 | 90 | 数字大者当主；恢复后自动抢回（抢占模式） |
| `interface` | ens160 | ens160 | 心跳网卡 / VIP 挂载网卡 |
| `virtual_router_id` | 51 | 51 | 虚拟路由组编号，主备必须一致 |
| `advert_int` | 1 | 1 | 每秒发一次 VRRP 心跳 |
| `auth_type PASS` / `auth_pass` | OpsLab26 | OpsLab26 | 简单密码认证（PASS 最多 8 位） |
| `virtual_ipaddress` | 192.168.100.100/24 | 同左 | 漂移的虚拟 IP |

### 3.8 MySQL（安装、账号、主从）

| 命令 | 干什么 / 参数 |
| --- | --- |
| `sudo dnf install -y mysql-server perl perl-Term-ReadLine` | 装 MySQL 服务端 + 初始化脚本依赖的 perl（minimal 系统没预装 perl，漏了 `mysql_secure_installation` 跑不起来） |
| `sudo systemctl enable --now mysqld` | 启动 MySQL（服务名是 `mysqld` 不是 `mysql-server`） |
| `sudo mysql_secure_installation` | 交互式安全初始化：设 root 密码、删匿名用户、禁 root 远程、删 test 库、重载权限表 |
| `mysql -u root -p'密码' -e "SQL"` | 执行一条 SQL 后退出；`-p` 后直接跟密码会有 warning（不影响使用，生产建议 `-p` 回车后盲输） |
| `CREATE DATABASE opslab DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;` | 建业务库，utf8mb4 支持中文和 emoji |
| `CREATE USER 'opslab'@'192.168.100.%' IDENTIFIED BY '...';` | MySQL 账号 = 用户名 + 来源 IP（`%` 通配）；只允许内网网段登录 |
| `GRANT ALL PRIVILEGES ON opslab.* TO 'opslab'@'192.168.100.%';` | 只给 opslab 库权限（最小权限）；复制账号只给 `REPLICATION SLAVE` |
| `FLUSH PRIVILEGES;` | 重载权限表（GRANT 本身即时生效，习惯加上） |
| `SHOW MASTER STATUS\G` | 主库看当前 binlog 文件名和位置（`\G` 竖排显示） |
| `mysqldump -u root -p --single-transaction --databases opslab > /tmp/opslab-init.sql` | 导出一致性快照（不锁表），带 CREATE DATABASE 语句 |
| `CHANGE REPLICATION SOURCE TO SOURCE_HOST='...', SOURCE_USER='repl', SOURCE_PASSWORD='...', SOURCE_LOG_FILE='...', SOURCE_LOG_POS=..., GET_SOURCE_PUBLIC_KEY=1;` | 从库配置复制源；`GET_SOURCE_PUBLIC_KEY=1` 让 MySQL 8 的 caching_sha2_password 在非 SSL 下拿到 RSA 公钥（不加常报认证错） |
| `START REPLICA;` / `SHOW REPLICA STATUS\G` | 启动复制 / 查看状态；关键看 `Replica_IO_Running: Yes`、`Replica_SQL_Running: Yes`、`Seconds_Behind_Source: 0` |
| `SHOW VARIABLES LIKE 'server_id';` / `'log_bin'` / `'read_only'` | 查主从相关参数 |
| 配置 `/etc/my.cnf.d/99-replication.cnf` | 主：`server-id=1`、`log-bin=mysql-bin`、`binlog_format=ROW`；从：`server-id=2`、`relay-log=relay-bin`、`read_only=ON`、**`super_read_only=ON`** |
| `ERROR 1290 ... --super-read-only option` | 从库拒写的正常报错，说明只读保护生效 |

> **重点坑**：`read_only=ON` 只拦普通用户，**root 有 SUPER 权限照样能写从库**；要连 root 都拦住必须 `super_read_only=ON`。我们踩过：从库被写进一条脏数据导致主从数据不一致，删掉脏数据 + 加 super_read_only 后恢复。

### 3.9 Prometheus / Grafana / Alertmanager / node_exporter（Phase 3-A）

| 命令 | 干什么 / 参数 |
| --- | --- |
| `sudo dnf install -y epel-release` | 启用 EPEL 扩展源（Rocky 官方不带 Prometheus/Alertmanager/node-exporter，EPEL 有） |
| `sudo dnf install -y prometheus alertmanager grafana node-exporter` | 一次装齐监控四件套（grafana 来自 appstream 10.2.6） |
| `promtool check config /etc/prometheus/prometheus.yml` | 检查 Prometheus 主配置语法（改完先检查再重启） |
| `promtool check rules /etc/prometheus/opslab-rules.yml` | 检查告警规则语法（本次输出 `SUCCESS: 4 rules found`） |
| `sudo systemctl restart prometheus` | 重启生效 |
| `sudo grafana-cli admin reset-admin-password '新密码'` | 重置 Grafana admin 密码（首次默认 admin/admin） |
| 浏览器 `http://192.168.100.41:9090/targets` | 看所有抓取目标，绿色 UP 即正常（本次 8/8） |
| 浏览器 `http://192.168.100.41:3000` | Grafana，数据源 `http://127.0.0.1:9090`，导入大盘 ID 1860（Node Exporter Full） |
| 浏览器 `http://192.168.100.41:9093` | Alertmanager UI（告警分组/静默/状态） |

**`prometheus.yml` 关键概念**：
- `scrape_interval: 15s`：每 15 秒去各节点拉一次指标；
- `job_name: 'node'` + targets 列表（7 个 `:9100`）：被拉取的目标；
- `rule_files`：告警规则文件；`alerting.alertmanagers`：告警发给谁；
- **Prometheus 是"拉"模型**：它主动去目标的 `/metrics` 拿数据（node_exporter 只负责暴露指标）。

**告警规则 4 条（`opslab-rules.yml`）**：
| 告警名 | PromQL 表达式（意思） | for | 级别 |
| --- | --- | --- | --- |
| NodeDown | `up{job="node"} == 0`（抓不到节点） | 30s | critical |
| HighCpuUsage | `100 - avg by(instance)(rate(node_cpu_seconds_total{mode="idle"}[2m]))*100 > 80` | 1m | warning |
| HighMemoryUsage | `(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) * 100 > 85` | 1m | warning |
| DiskUsageHigh | `100 - node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"} * 100 > 85` | 1m | warning |

> `for: 1m` = 条件持续满足 1 分钟才告警（防指标抖动误报）。

**Alertmanager**：`group_by: [alertname, instance]` 同类告警合并发送；`group_wait: 10s` 等一会儿凑一批；`group_interval: 30s`；`repeat_interval: 2h` 未恢复才重复提醒。当前 receiver 为空（钉钉通知由平台 v1.0 实现）。

### 3.10 Python / 巡检平台

| 命令/代码 | 干什么 / 参数 |
| --- | --- |
| `where.exe python`（PowerShell） | 列出 PATH 里所有叫 python.exe 的程序（按优先级）；第一个就是敲 `python` 时真正用的 |
| `python -m venv .venv` | 用 `venv` 标准库模块建虚拟环境文件夹（独立 python + 独立第三方库目录） |
| `.\.venv\Scripts\Activate.ps1` | 激活：把 `.venv\Scripts` 插到**当前窗口** PATH 最前面，提示符出现 `(.venv)`；**新开窗口要重新激活** |
| `pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/` | 按清单装依赖（Flask、Flask-SQLAlchemy、Flask-Login、PyMySQL、cryptography、python-dotenv、paramiko）；`-i` 指定国内镜像 |
| `python app.py` | 启动 Flask 开发服务器，监听 `127.0.0.1:5000`（`debug=True` 自动重载+详细报错，不能暴露公网） |
| `python -c "import sys; print(sys.executable)"` | 一行确认"当前正在用哪个 python.exe" |
| `deactivate` | 退出虚拟环境 |
| `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` | PowerShell 允许运行本地脚本（激活 venv 时如报"禁止运行脚本"用） |

**平台代码文件（`inspector/`）**：
| 文件 | 作用 |
| --- | --- |
| `app.py` | 入口：`create_app()` 工厂函数（读配置、初始化 db/login、注册 7 个蓝图：auth/dashboard/hosts/tasks/records/alerts/settings、`db.create_all()` 建表、`ensure_schema()` 自动补 `alerts.hit_count` 列、`ensure_admin()` 建 admin/admin123）；`|dt` 过滤器把 UTC 转北京时间；`context_processor` 给侧边栏注入未恢复告警数；`__main__` 里按条件启动 APScheduler（debug reloader 只在子进程启动） |
| `config.py` | 读 `.env`：`SECRET_KEY`、`DATABASE_URL`（不配默认 SQLite，配了连 db01 MySQL）、`SCHEDULER_ENABLED` |
| `models.py` | 9 张表：`User`、`Host`、`InspectTask`、`InspectTaskHost`、`InspectItem`、`InspectRun`、`InspectResult`、`Alert`（含 `hit_count` 触发次数、`notify_count` 通知次数、`status` FIRING/RESOLVED）、`Setting`；密码 scrypt 加盐哈希 |
| `auth.py` | 登录 `/login`、退出 `/logout`；`_safe_next()` 防开放重定向 |
| `collector.py` | 采集器：paramiko 连目标机、7 类巡检项命令/解析/判定、`execute_task()` 写结果并更新主机状态；每台主机结果交给 `alerting.process_host_results()` 处理告警 |
| `alerting.py`（v1.0 新增） | 告警服务：异常→同「主机+巡检项+目标」无未恢复告警则新建 FIRING 并发钉钉，已有则合并（`hit_count+1` 不重复发）；恢复正常→置 RESOLVED + 发恢复卡片；`resolve_alert()` 手动恢复 |
| `notifier.py`（v1.0 新增） | 钉钉自定义机器人：加签（`HMAC-SHA256(secret, timestamp+"\n"+secret)` → Base64 → URL 编码）+ markdown 告警/恢复/测试卡片；配置优先级 settings 表 > `.env`；`python notifier.py --test` 可单测 |
| `scheduler.py`（v1.0 新增） | APScheduler `BackgroundScheduler` + `CronTrigger.from_crontab(task.cron_expr)`；每个启用任务一个 job（`task-<id>`），任务增删改调用 `sync_jobs()` 同步；`scheduler_status()` 给设置页展示下次执行时间（转 UTC naive 避免重复加 8h） |
| `views/dashboard.py` | 仪表盘：4 个统计卡片 + 最近 7 天巡检结果/告警趋势/主机状态分布数据 + 未恢复告警列表 |
| `views/hosts.py` | 主机 CRUD + 搜索筛选（`@hosts_bp.route("")` + `@login_required` 装饰器） |
| `views/tasks.py` | 巡检任务列表/新建/编辑/删除、`POST /tasks/<id>/run` 立即执行；cron 表达式校验；任务变更后 `sync_jobs()`；执行 flash 带告警统计 |
| `views/records.py` | 巡检记录列表 `/records`、详情 `/records/<run_id>`（按主机分组展示） |
| `views/alerts.py`（v1.0 新增） | 告警中心 `/alerts`：按状态（未恢复/已恢复/全部）、级别、主机筛选；`POST /alerts/<id>/resolve` 手动恢复 |
| `views/settings.py`（v1.0 新增） | 系统设置 `/settings`：钉钉 Webhook/密钥/通知开关（存 settings 表，Webhook 打码、密钥不回显）、发送测试消息、展示调度器状态与各任务下次执行时间 |
| `templates/` | `base.html`（侧边栏+告警角标+顶栏+flash）、`login.html`、`dashboard.html`（ECharts）、`hosts/*`、`tasks/*`、`records/*`、`alerts/list.html`、`settings/index.html` |

**7 类巡检项与采集命令（`collector.py`）**：
| 类型 | 只读采集命令 | target | 判定 |
| --- | --- | --- | --- |
| CPU_USAGE | `LC_ALL=C top -bn1 \| awk -F',' '/Cpu\(s\)/ {print $4}'` → Python 算 `100 - idle` | 留空 | 使用率 ≥ 阈值（如 80）判异常 |
| MEM_USAGE | `free -m \| awk 'NR==2 {printf "%.1f", ($2-$7)*100/$2}'` | 留空 | 使用率 ≥ 阈值 |
| DISK_USAGE | `df -P / \| awk 'NR==2 {gsub(/%/,"",$5); print $5}'` | 挂载点 `/` | 使用率 ≥ 阈值 |
| LOAD | `awk '{print $1}' /proc/loadavg` | 留空 | 1 分钟负载 ≥ 阈值 |
| PORT | `ss -lnt` → Python 检查本地地址是否以 `:端口` 结尾 | 端口号如 `8080` | 期望 `LISTEN` |
| PROCESS | `pgrep -x -- java >/dev/null && echo RUNNING \|\| echo NOT_RUNNING` | 进程名 `java`/`mysqld`/`nginx` | 期望 `RUNNING` |
| HTTP | `curl -s -o /dev/null -m 5 -w '%{http_code}' -- http://...` | URL | 状态码 == 期望值（如 200） |

**当前 `.env`（本地、已 gitignore）关键项**：
```ini
SECRET_KEY=<随机 64 位>
DATABASE_URL=mysql+pymysql://opslab:<密码URL编码>@192.168.100.31:3306/opslab?charset=utf8mb4
DINGTALK_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=xxxx
DINGTALK_SECRET=SECxxxxxxxx
DINGTALK_ENABLED=1
```
> 密码里 `@` 在 URL 中必须编码成 `%40`，否则连接串解析错位。钉钉密钥只在本地 `.env`（或在系统设置页保存到 settings 表），不进 Git。

**告警与定时巡检规则（v1.0 面试重点）**：
- 告警匹配键 = `host_id + item_type + target`（同一个目标才合并；把任务 target 从 9999 改成 8080 算另一条告警）；
- 异常：没有 FIRING 告警 → 新建 + 发 1 条钉钉告警卡片（`notify_count=1`）；已有 FIRING → 只更新 `last_at/metric_value`、`hit_count+1`，**不重复发通知**（抑制告警风暴）；
- 恢复正常：把 FIRING 告警置 `RESOLVED`、记录 `resolved_at`、发 1 条钉钉恢复卡片（`notify_count=2`）；
- 定时：`python app.py` 时启动 APScheduler；debug 重载模式下只在 `WERKZEUG_RUN_MAIN=true` 子进程启动，避免重复执行；`max_instances=1`；双节点部署再加 `fcntl.flock` 文件锁（Phase 5）；
- 钉钉加签：`timestamp + "\n" + secret` 做 HMAC-SHA256 → Base64 → URL encode，拼到 Webhook 的 `&timestamp=...&sign=...`。

### 3.11 Loki / Promtail / MySQL 备份 / Ansible（Phase 4）

| 命令 | 干什么 / 参数 |
| --- | --- |
| `curl.exe -k -L -o loki-2.9.17.x86_64.rpm https://rpm.grafana.com/Packages/loki-2.9.17.x86_64.rpm` | Windows 下载 Loki RPM（Promtail 同理；虚拟机直连该源很慢，先下载再 scp） |
| `sudo dnf install -y /tmp/loki-2.9.17.x86_64.rpm /tmp/promtail-2.9.17.x86_64.rpm` | 安装本地 RPM（mon01 装两个；其余 6 台只装 promtail） |
| `curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3100/ready` | Loki 就绪检查（刚启动约 10~15 秒后返回 200） |
| `curl -s http://192.168.100.41:3100/loki/api/v1/labels` | 看 Loki 已有标签（`filename/host/job/log_type`） |
| `curl -sG http://192.168.100.41:3100/loki/api/v1/query_range --data-urlencode 'query={job="nginx"}' --data-urlencode 'limit=5'` | 用 API 查日志（Grafana Explore 里就是输同样的 LogQL） |
| `sudo semanage port -a -t http_port_t -p tcp 3100` | 把 3100 标记为 http_port_t，解决 SELinux 拦截 Grafana→Loki（`connect: permission denied`）；改完重启 loki |
| `sudo firewall-cmd --permanent --add-rich-rule='... port port="3100" ... accept'` | mon01 只允许内网网段访问 Loki |
| `sudo systemctl start opslab-backup.service` | 手动触发一次 MySQL 备份（oneshot 服务） |
| `sudo journalctl -u opslab-backup.service -n 10 --no-pager` | 看备份脚本输出（开始/同步/完成） |
| `systemctl list-timers opslab-backup.timer --no-pager` | 看定时器下次执行时间（每天 02:00） |
| `sudo ls -lh /data/backup/mysql/` | 看本地备份文件（`opslab-YYYYMMDD-HHMMSS.sql.gz` + `.sha256`，权限 600） |
| `ssh -o BatchMode=yes ops@192.168.100.32 "cd /data/backup/mysql && sha256sum -c \$(ls *.sha256 \| tail -1)"` | 校验 db02 上的备份完整性（输出 `OK`） |
| `sudo zcat 备份.sql.gz \| mysql -u root -p opslab_restore_test` | 恢复演练：把备份导入临时库验证（先 `CREATE DATABASE opslab_restore_test`） |
| `ansible all -m ping`（mon01 上） | 测试 Ansible 到 7 台节点的连通性（全部 `SUCCESS pong`） |
| `ansible-playbook check.yml` | 只读健康检查：按组 `systemctl is-active` 检查 nginx/keepalived/tomcat/mysqld/监控组件，输出 `PLAY RECAP` 全绿 |
| `ansible-playbook deploy.yml` | 主 Playbook：common 角色（时区/chronyd/firewalld/node_exporter/Promtail 配置）+ nginx 角色（模板下发反代配置 + restorecon + SELinux 布尔值 + reload） |
| `ansible-galaxy collection list` | 看已装集合（`ansible.posix`、`community.general` 来自 ansible 7.7 包） |

**Loki/Promtail 配置要点**：
- Loki `configs/loki/config.yml`：`path_prefix: /var/lib/loki`（RPM 默认 `/tmp/loki` 会被清理）、`analytics.reporting_enabled: false`；
- Promtail `configs/promtail/promtail.yml.j2`：`clients` 指向 `http://192.168.100.41:3100/loki/api/v1/push`；`positions` 在 `/var/lib/promtail/positions.yaml`；`host` 标签由 `{{ inventory_hostname }}` 渲染；
- 采集路径：`system`=/var/log/messages；`nginx`=/var/log/nginx/{access,error}.log；`tomcat`=/opt/tomcat/logs/catalina.*.log 与 localhost_access_log.*.txt（**没有 catalina.out**）；`mysql`=/var/log/mysql/mysqld.log；
- **Promtail 以 root 运行**：`/var/log/messages` 是 600 root，nginx/tomcat 日志目录 750；用 systemd drop-in `configs/promtail/promtail.service.override.conf` 覆盖 `User=root`（生产环境用 ACL/组权限）；
- 日志量查看（LogQL）：`{job="nginx"}`、`{job="nginx"} |= "502"`、`{job="tomcat", host="app01"}`、`{job="tomcat", log_type="access"}`、`{job="mysql"}`、`{job="system", host="db01"}`。

**备份脚本要点（`scripts/backup-mysql.sh`）**：
- `mysqldump --defaults-extra-file=/root/.opslab-backup.cnf --single-transaction --routines --triggers --events opslab | gzip -9`；
- `umask 077` + 远端 `chmod 600`；`gzip -t` 与 `sha256sum` 校验；`scp` 到 db02 `/data/backup/mysql`；本地+远端 `find -mtime +7 -delete`；
- 凭据文件 `/root/.opslab-backup.cnf`（600，`[client]` 段），密码不出现在命令行/history；db01 root 公钥加入 db02 ops 的 authorized_keys。

**Ansible 要点**：
- 控制节点 mon01：`sudo dnf install -y ansible`；生成 `~/.ssh/id_ed25519` 并把公钥分发到 7 台节点 ops；
- `ansible/deploy.yml`：Play1 `hosts: all` → role `common`；Play2 `hosts: lb` → role `nginx`；`become: true`（ops 有 NOPASSWD sudo）；
- `roles/nginx/templates` 用的是 `configs/nginx/opslab.conf.j2`：`{% for h in groups['app'] %}` 从 inventory 动态取后端 IP，不写死；
- `ansible.posix.seboolean` 需要目标机有 `python3-libselinux` 和 `python3-libsemanage`（已加入角色）；
- **幂等**：第二次 `deploy.yml` 7 台全部 `changed=0 failed=0`；`check.yml` 全部 `ok=2 changed=0 failed=0`。

### 3.12 Git / GitHub

| 命令 | 干什么 |
| --- | --- |
| `git status -sb` | 看分支、改了什么、领先/落后远端几个提交（`[ahead 3]` = 3 个提交没推） |
| `git add .` | 把所有改动放进暂存区（`.gitignore` 里的文件自动排除） |
| `git commit -m "说明"` | 存成本地版本（只在 `.git` 里） |
| `git push` | 推送到 GitHub（已设 upstream 后只需三个字母）；首次要 `git push -u origin main` |
| `git log --oneline` | 看提交历史 |
| `git remote -v` | 看绑定的远程仓库地址（为空=还没绑 GitHub） |
| `git pull --rebase` | 远端有你本地没有的提交时先拉取变基（push 被 rejected 时用） |
| `git ls-files` / `git ls-files --eol 文件` | 看被跟踪的文件 / 文件换行符（确认 `.sh` 是 LF） |

- `.gitignore` 排除：`.env`、`*.pem`、`*.key`、`.venv/`、`__pycache__/`、`*.db`、`instance/`、`*.log`、`backups/` 等；
- `.gitattributes`：`*.sh`、`*.service`、`*.conf` 强制 LF（防 Windows CRLF 导致 Linux 脚本 `/bin/bash^M` 报错）；

### 3.13 平台部署 / Jenkins CI/CD / 安全核查（Phase 5）

| 命令 | 干什么 |
| --- | --- |
| `curl http://192.168.100.100:8081/login` | 平台入口健康检查（VIP → lb 8081 → app Gunicorn 5000），200 正常 |
| `systemctl is-active opslab-inspector` | app01/app02 平台服务状态（Gunicorn 2 worker） |
| `readlink -f /opt/opslab/current` | 看当前生效的发布版本软链（releases/N） |
| `sudo ln -sfn /opt/opslab/releases/<N> /opt/opslab/current && sudo systemctl restart opslab-inspector` | 手动发布/回滚兜底操作 |
| `git push ci main` | 推送到 app02 本地 Git 镜像（Jenkins 构建源）；`git push origin main` 推 GitHub |
| Jenkins Web `http://192.168.100.22:8082`（admin / OpsLab@2026） | 点 Build Now 触发 `opslab-deploy` 作业 |
| `sudo journalctl -u jenkins -f` | Jenkins 运行日志 |
| `sudo sshd -T \| grep -E 'permitrootlogin\|maxauthtries'` | SSH 加固生效核查 |
| `sudo fail2ban-client status sshd` | fail2ban SSH 防爆破状态（Currently banned） |
- 仓库地址：`https://github.com/SDOLE9/opslab`（当前 Private，最终展示前再改 Public + 脱敏检查）。

---

## 四、踩过的坑合集（每个都是面试素材）

| # | 现象 | 真正原因 | 怎么解决 | 记住什么 |
| --- | --- | --- | --- | --- |
| 1 | 粘命令后终端出现 `>` 不动、后面全没执行 | 复制了 Markdown 的 ```` ```bash ```` 围栏，反引号触发命令替换/引号没闭合，Shell 等续行 | `Ctrl+C` 取消，只复制纯命令 | 提示符 `>` 表示 Shell 在等你补全，不是卡死 |
| 2 | `ssh ops@app01` 报 `Could not resolve hostname app01` | 主机名映射只写在虚拟机 `/etc/hosts`，Windows 不认识 | 用 IP `ssh ops@192.168.100.21` | 主机名解析是每台机器各自管的 |
| 3 | 在 app01 里敲 `scp ... C:\Users\...` 报 Permission denied | 在 Linux 虚拟机里执行了 Windows 命令 | 看提示符（`PS C:\>` vs `[ops@app01 ~]$`），回 PowerShell 执行 | 先确认自己在哪台机器 |
| 4 | Tomcat 解压后没有 `bin/catalina.sh` | 下成了 `-src.tar.gz` 源码包（8.7M） | 删掉重下 `/bin/` 下不带 `-src` 的包（约 12M） | 运维下软件认准 binary 包 |
| 5 | `sudo: tar: command not found` | Rocky minimal 没预装 tar | `sudo dnf install -y tar` | 最小化系统缺什么装什么 |
| 6 | `tomcat.service` 明明在 `/etc/systemd/system`，却报 `Unit file does not exist` | 从 `/tmp` `sudo mv` 过来保留了 SELinux 标签 `user_tmp_t`，systemd 不认 | `sudo restorecon -v /etc/systemd/system/tomcat.service`（或改用 `tee`/`cp`） | 文件有 SELinux 标签；`ls -Z` 能看 |
| 7 | Tomcat 启动后 `failed`，日志报 `JAVA_HOME not defined correctly` | unit 里写死 `/usr/lib/jvm/java-17-openjdk` 不存在（实际带小版本号）；且 `Restart=on-failure` 连败 5 次触发熔断 `Start request repeated too quickly` | 用 `dirname $(dirname $(readlink -f $(which java)))` 自动探测真实路径；`systemctl reset-failed tomcat` 清计数再重启 | **服务起不来先看 `journalctl -u`**，别瞎猜 |
| 8 | 在 app01 里 `cp` 到 `opslab/configs/...` 报 No such file | 仓库在 Windows 上，虚拟机没有；且 `cd` 进子目录后相对路径错位 | 跨机器用 `scp`；先 `pwd`/`hostname` 确认位置 | 相对路径以当前目录为基准 |
| 9 | `pip install` 报 `from versions: none` | 我的运行环境带了本地代理 `HTTP_PROXY=127.0.0.1:...`，微软商店版 Python 被 Windows 禁止连 127.0.0.1，连不上仓库货架 | 去掉代理变量 + 换阿里云镜像；**用户自己在 PowerShell 跑没这个问题** | `from versions: none` = 没连上仓库，不是没有这个包 |
| 10 | 新开 PowerShell 窗口 `python app.py` 报 `No module named 'flask'` | 新窗口没激活虚拟环境，用了全局 Python | 重新 `.\.venv\Scripts\Activate.ps1` | 看到 `ModuleNotFoundError` 先看提示符有没有 `(.venv)` |
| 11 | Python 小测错：以为 `not name` 在 name 为空时是 False；以为删缩进只是改逻辑 | 空字符串 `""` 在 Python 里是假，`not ""` 为真；Python 用缩进表示代码块 | 记住 `None/""/[]/0` 都是假；`if` 后没缩进直接 `IndentationError` | Python 缩进是语法不是排版 |
| 12 | 不知道 `@` 装饰器两个谁管什么 | `@hosts_bp.route("")` 注册网址 `/hosts`；`@login_required` 包一层登录检查（未登录 302 跳登录页）；装饰器从下往上包，route 要放最上面 | 记住 `route 在上、权限在下` | 装饰器=给函数套功能外壳 |
| 13 | 虚拟机关机几天后，Nginx 日志时间戳还是几天前 | 系统时钟随关机冻结，chronyd 没大步校正（样本偏移 -6816 分钟） | `systemctl restart chronyd && sudo chronyc -a makestep` | 排障先看 `date`；时间错会害死日志/定时任务/主从 |
| 14 | 从库用 root 执行 INSERT 居然成功（`read_only=ON` 没拦住） | root 有 SUPER 权限可绕过 `read_only`；这条数据只进了从库、主库没有，导致主从数据不一致 | 删掉从库脏数据 `should-fail`；从库配置加 `super_read_only=ON` 并重启；之后 root 写也报 `ERROR 1290 ... --super-read-only option` | 从库彻底只读要 `super_read_only=ON` |
| 15 | `nginx -t` 警告 `conflicting server name "_" on 0.0.0.0:80, ignored` | 系统默认 nginx.conf 的 server 也叫 `_`，重名被忽略；我们 `listen 80 default_server` 仍生效 | 无需处理（结果 200 证明） | warning ≠ error，但要能解释为什么 |
| 16 | PowerShell 里 `curl -w` 中文输出乱码 `涓ゆ彴...` | PowerShell 控制台按 GBK 解码，curl 输出 UTF-8 | 标签写英文或先 `chcp 65001` | 编码不一致，不是服务出错 |
| 17 | `curl.exe` 报 `(2) no URL specified` | 粘贴时命令换行把 URL 断开了 | 命令保持一行重敲 | 长命令粘贴注意换行 |
| 18 | Grafana 大盘报 `401 ... dial tcp 127.0.0.1:9090: connect: permission denied` | SELinux 布尔值 `grafana_can_tcp_connect_prometheus_port` 默认 off，Grafana 进程不能连 9090 | `sudo setsebool -P grafana_can_tcp_connect_prometheus_port 1` 后刷新即可 | 和 Nginx 的 `httpd_can_network_connect` 同类：**permission denied 先想 SELinux** |
| 19 | `git push` 第一次红字 `failed to push some refs`，第二次成功 | 网络抖动/连接超时 | 重试即可；仍不行看是否非快进（需 `git pull --rebase`） | push 前 `git status -sb` 看 ahead 几个 |
| 20 | 右侧预览面板看不到刚更新的 P2-D 步骤 | 预览缓存没刷新，文件内容没丢（在文档末尾 597 行起） | 重新打开文档/下拉到底部 | 别慌，`grep` 一下文件确认 |
| 21 | 系统设置页「下次执行」显示 08:30，实际应为 00:30 | APScheduler `next_run_time` 已带时区（00:30+08:00），模板 `\|dt` 过滤器又加了 8 小时 | `scheduler_status()` 先把 `next_run_time` 转成 UTC 无时区，再交给 `\|dt` 加 8 小时 | 时间处理先问：这个 datetime 带不带 tzinfo |
| 22 | 告警演练中把巡检项 target 从 9998 改成 8080，原告警没有自动恢复 | 告警匹配键是「主机 + 巡检项 + 目标」，target 变了就是另一条告警；原告警只能用「手动恢复」关闭 | 恢复验证要让**同一个 target** 从异常变正常；遗留告警用告警中心手动恢复 | 设计告警合并键要写清楚 |
| 23 | 钉钉通知测试报错/收不到 | 加签时间戳与密钥不匹配、Webhook 写错、通知开关关闭（页面设置优先于 .env） | 系统设置页点「发送测试消息」看具体 errcode；密钥只在 `.env` 或 settings 表 | 钉钉加签：`HMAC-SHA256(secret, timestamp+"\n"+secret)` → Base64 → URL encode |
| 24 | Loki 刚启动 `/ready` 返回 503 | Loki 需要约 10~15 秒初始化 ring/ingester 才 ready | 等十几秒再测；`journalctl -u loki` 看 `Loki started` | 503 不一定是挂，先看日志和等待时间 |
| 25 | Grafana 查 Loki 报 502，日志 `dial tcp 127.0.0.1:3100: connect: permission denied` | SELinux `grafana_t` 只允许连 `http_port_t` 类型端口，3100 未分配类型；没有 loki 专用布尔值 | `sudo semanage port -a -t http_port_t -p tcp 3100` 后重启 loki | 和 Prometheus 布尔值同类：SELinux 网络访问控制 |
| 26 | Promtail 日志报 `open /var/log/messages: permission denied` | `/var/log/messages` 600 root，nginx/tomcat 日志目录 750，promtail 用户读不到 | systemd drop-in 覆盖 `User=root`（实验环境）；生产用 ACL/组 | 采集 agent 的运行用户必须对日志文件有读权限 |
| 27 | 恢复演练 `zcat 备份` 报 Permission denied | 备份脚本 `umask 077`，文件 600 root，ops 读不了 | 用 `sudo zcat` 导入 | 安全权限和运维便利要平衡 |
| 28 | Ansible `seboolean` 报缺 `libselinux-python` / `libsemanage-python` | Rocky 9 minimal 没装 Python SELinux 绑定库 | 角色里加 `dnf: name=[python3-libselinux, python3-libsemanage]` | Ansible 模块报缺 Python 库，就在目标机装对应包 |
| 29 | `git push` 时本地已 commit 但远端没更新（`ahead 1`） | 第一次 push 超时/被网络打断，没有真正传到 GitHub | 重试 `git push`，用 `git status -sb` / `ls-remote` 核对远端 HEAD | push 后核对一下远端 SHA 最稳 |
| 30 | Gunicorn worker 起不来：`TypeError: unsupported operand for \|` | 服务器 Python 3.9 不支持 `str \| None` 注解（3.10+），import 时注解被求值 | auth.py 顶部加 `from __future__ import annotations`（注解字符串化延迟求值） | 开发机/服务器 Python 版本要一致或有兼容层 |
| 31 | lb01/lb02 nginx 起不来：`bind 8081 Permission denied` | SELinux 中 8081 已被占用为 `transproxy_port_t`（squid），httpd_t 不能绑 | `semanage port -m -t http_port_t -p tcp 8081`（**-m 修改**，-a 会报已存在） | 挑端口前先 `semanage port -l \| grep <端口>` 查占用 |
| 32 | lb 反代平台 502 | Gunicorn 绑 127.0.0.1:5000，跨机请求进不来 | 改绑 `0.0.0.0:5000` + firewalld 只放行内网网段 | 本机调试绑定和对外服务绑定的区别 |
| 33 | SSH 公钥分发「成功」但免密认证失败 | 双引号 SSH 命令里 `$key` 被本地展开，`grep -qF ""` 恒为真，公钥根本没写入 | 公钥写文件 scp 过去，heredoc(<<'EOS') 里逐行判断追加 | 远端变量要在单引号 heredoc 里执行 |
| 34 | Jenkins 启动循环退出：`older than minimum required (Java 21)` | Jenkins 2.580 只支持 Java 21/25，系统是 17 | 装 `java-21-openjdk-headless`，systemd 用 `/usr/lib/jvm/jre-21/bin/java` 绝对路径 | 系统默认 Java 和服务专用 Java 分离 |
| 35 | Jenkins Java 21 后仍崩：`Fontconfig head is null` | headless Java 缺字体配置 | `dnf install -y fontconfig dejavu-sans-fonts` | Linux 服务器跑 Java 图形相关代码要装字体 |
| 36 | Jenkins 构建 2 失败：`scripts/deploy-inspector.sh: No such file or directory` | Phase 5 新文件忘了 `git commit`，bare 镜像仓库里没有 | 补提交再构建 | CI 构建的是仓库内容，本地文件 ≠ 仓库文件 |
| 37 | 构建 3 scp 报 `dest open Permission denied` | Jenkins 在 app02，分发目标含本机，scp 源/目标同名且属主不同 | 发布脚本目标改 `.tgz` 后缀避开同名 | 发布目标包含构建机自身时注意路径冲突 |

---

## 五、现在完成了什么 / 后续还要做什么

### 已完成（截至 2027-01-02 02:30）
- ✅ **Phase 0**：7 台虚拟机基线环境 + 快照 + 初始化脚本 + 复盘
- ✅ **Phase 1**：Tomcat（app01）+ MySQL（db01）+ Nginx 反代（lb01）+ 200/502 演练 + 平台 v0.1（登录/主机管理）+ 首次 Git 提交
- ✅ **Phase 2**：双 Tomcat 负载均衡（app01/app02）→ Keepalived VIP 漂移/回切（lb01/lb02）→ MySQL 主从（db01/db02）→ 平台 v0.5（paramiko 7 类巡检、任务/记录、切 db01 MySQL）
- ✅ **Phase 3-A**：mon01 Prometheus + Grafana + Alertmanager + node_exporter；7 台 node_exporter；Targets 8/8 UP；4 条告警规则；Grafana 大盘
- ✅ **Phase 3-B**：平台 v1.0 —— 告警中心、告警生成/合并/自动恢复、钉钉加签通知（告警/恢复卡片）、APScheduler 定时巡检、ECharts 仪表盘、系统设置页；`alerts.hit_count` 自动迁移；时间统一北京时间
- ✅ **Phase 3-C**：故障闭环演练（停 app02 Tomcat → 2 条未恢复告警 + 钉钉 2 条告警 → 恢复 → 61 秒后自动已恢复 + 钉钉 2 条恢复），截图归档
- ✅ **Phase 4**：Loki 2.9.17 + 7 台 Promtail 日志集中（Grafana Loki 数据源，SELinux 3100 端口类型）；db01 MySQL 自动备份（systemd timer 每天 02:00 + scp db02 + 7 天保留 + 恢复演练通过）；Ansible 7 台免密 + `roles/common`、`roles/nginx`、`deploy.yml`、`check.yml`，幂等 `changed=0 failed=0`
- ✅ **Phase 5**：平台 Gunicorn 双节点生产部署（VIP:8081 入口、current 软链发布、文件锁单实例调度器）；安全基线 Ansible 7 台下发（SSH 禁 root/fail2ban/权限最小化，幂等）；Jenkins 2.580.3（app02:8082）+ init.groovy 自动化 + 本地 Git 镜像；构建 #4 正常发布 SUCCESS、构建 #5 坏版本自动回滚演练通过
- ✅ GitHub 仓库已建并持续推送（Private）：`https://github.com/SDOLE9/opslab`，提交历史真实记录每天进度
- ✅ 展示截图：Phase 1~4 共 27 张已归档；Phase 5 待补 3 张 `docs/images/`（含 Loki 日志查询、Ansible PLAY RECAP）

### 后续待做（按顺序）
1. **Phase 5 收尾**：补 3 张截图（`p5-jenkins-build-success.png` 构建 #4 日志、`p5-jenkins-rollback.png` 构建 #5 回滚日志、`p5-platform-vip.png` 浏览器访问 8081 平台页面）→ 7 台拍快照 `v0.6-p5-cicd`
2. **Phase 6 收尾展示**：故障演练合集、重写最终 README（架构图 + 精选截图 + 演示视频）、简历包装、GitHub 转 Public（**先脱敏**：文档/配置里的实验密码、公网 IP、钉钉 token 检查一遍）、软考报名关注（8 月报名 10 月考试）

---

## 六、面试速记

### 1 分钟项目介绍（背这个）
> 我搭了一个 6 节点的 Linux 高可用 Web 集群：入口是 Keepalived 虚拟 IP + 双 Nginx，后端双 Tomcat 做负载均衡，数据库是 MySQL 一主一从用 ROW 格式 binlog 同步；另外自己用 Flask + paramiko 写了一个运维巡检平台，可以录入资产、创建巡检任务，通过 SSH 到各节点采集 CPU、内存、磁盘、负载、端口、进程、HTTP 七类指标，结果落 MySQL，异常自动生成/合并告警并通过钉钉加签机器人通知、恢复后自动消警，还支持 APScheduler 定时巡检和 ECharts 仪表盘。监控侧用 Prometheus + node_exporter + Grafana + Alertmanager 采集 7 台机器指标并配了告警规则；日志侧用 Loki + Promtail 把 7 台节点的系统/Nginx/Tomcat/MySQL 日志集中到 Grafana 查询；自动化侧用 Ansible Role 幂等下发配置和做健康检查，MySQL 用 mysqldump + systemd timer 每天备份到 db02 并做过恢复演练；巡检平台本身用 Gunicorn + systemd 部署成双节点生产服务（VIP 统一入口），并用 Jenkins 做了 CI/CD：推代码到 Git 镜像自动触发构建，语法检查后打包发布到两台节点、健康检查不过自动回滚到上一版本（做过回滚演练）。项目里实际踩过 SELinux、MySQL 主从只读、Keepalived 漂移、Nginx 502、Python 3.9 注解兼容等排障。

### 高频追问要点
- **Nginx 为什么 502？** 网关拿到请求但连不上后端（`connect() failed 111 Connection refused`）；查后端进程、端口监听、SELinux `httpd_can_network_connect`；上游全挂才 502，一台挂自动切另一台。
- **Keepalived 原理？** VRRP 组播心跳（IP 协议 112），同 `virtual_router_id`、`priority` 大者 MASTER 持有 VIP；MASTER 挂了 BACKUP 在 `advert_int` 超时后接管 VIP；恢复后抢占回切。防火墙要放行 vrrp 协议。
- **MySQL 主从怎么配？** 主库 `server-id=1` + `log-bin` + `binlog_format=ROW`，建 `repl` 账号只授 `REPLICATION SLAVE`；导出快照（`--single-transaction`）导入从库；从库 `server-id=2`、`relay-log`、`read_only` + `super_read_only`；`CHANGE REPLICATION SOURCE TO ...` + `GET_SOURCE_PUBLIC_KEY=1`（MySQL 8 caching_sha2_password 需要）+ `START REPLICA`；看两个 `Running: Yes` 和 `Seconds_Behind_Source`。
- **为什么从库 root 还能写？** `read_only` 不限制有 SUPER 权限的账号，必须 `super_read_only=ON`。
- **SELinux 踩过什么？** ① 从 `/tmp` mv unit 文件标签变 `user_tmp_t`，systemd 不认，`restorecon` 修复；② Nginx 反代要 `httpd_can_network_connect=1`；③ Grafana 连 Prometheus 要 `grafana_can_tcp_connect_prometheus_port=1`。
- **Prometheus 和你的巡检平台有什么区别？** Prometheus 是时序监控（拉模型、持续采集指标、画趋势、告警规则），平台是运维管理（资产台账、业务语义巡检、巡检记录、告警处置闭环、钉钉通知）；一个解决"看"，一个解决"管"。
- **Flask 项目结构？** 应用工厂 `create_app()` + 蓝图（auth/dashboard/hosts/tasks/records）；`@route` 注册路由、`@login_required` 包登录检查；`db.create_all()` 建表；SQLAlchemy 9 张表；密码 scrypt 加盐哈希。
- **paramiko 采集怎么做的？** 读本机 `~/.ssh/id_ed25519` 私钥连接目标机 `ops` 用户，每台主机复用一次连接执行多个只读命令；单项异常不影响其他项；结果落 `inspect_results`，主机状态 online/offline 更新。
- **告警合并/恢复怎么设计？** 告警键 = `host_id + item_type + target`；异常时已有未恢复告警就合并（`hit_count+1`、刷新最近时间，不重复发通知，抑制告警风暴）；下次巡检恢复正常自动置 RESOLVED 并记录 `resolved_at`；手动恢复用于任务改动后的遗留告警。
- **钉钉加签怎么做？** 自定义机器人安全设置选「加签」：`timestamp + "\n" + secret` 做 HMAC-SHA256 → Base64 → URL encode，和 `timestamp` 一起拼到 Webhook 查询参数；Webhook/密钥只放本地 `.env` 或 settings 表（页面打码/不回显）。
- **定时巡检怎么防重复执行？** 单进程内 APScheduler `max_instances=1` + debug 模式只在 reloader 子进程启动；部署到 app01/app02 双节点时用 `fcntl.flock` 文件锁（或数据库锁）保证同一时刻只有一个节点执行。
- **SELinux 踩过什么（更新版）？** ① 从 `/tmp` mv unit 文件标签变 `user_tmp_t`，systemd 不认，`restorecon` 修复；② Nginx 反代要 `httpd_can_network_connect=1`；③ Grafana 连 Prometheus 要 `grafana_can_tcp_connect_prometheus_port=1`；④ Grafana 连 Loki 3100 被拒，用 `semanage port -a -t http_port_t -p tcp 3100` 把端口标记成 http 类型。
- **Loki 和 Promtail 分别是什么？** Promtail 是节点上的采集 agent（读日志文件、打 `host/job/log_type` 标签、push 到 Loki）；Loki 是集中存储与查询引擎（只索引标签不全文索引，成本低），Grafana 用 LogQL 查，如 `{job="nginx"} |= "502"`。
- **备份怎么保证可恢复？** `mysqldump --single-transaction --routines --triggers --events` 一致性导出 → `gzip -t` + `sha256` 校验 → scp 到 db02 → 权限 600 → 保留 7 天；systemd timer 每天 02:00（`Persistent=true` 关机漏跑会补跑）；定期做恢复演练（导入临时库核对表/数据条数）。
- **Ansible 幂等是什么？** 同一 Playbook 跑多次结果一致：第二次运行 `changed=0 failed=0`；我们实测 `deploy.yml` 第二次 7 台全部 `changed=0`，`check.yml` 只读检查全 `ok`。模板里的 Nginx 后端 IP 从 inventory 的 `app` 组动态渲染，换机器只改 inventory。
- **你的 CI/CD 流水线做了什么？** Jenkins freestyle 作业：从本地 Git 镜像 clone → venv Python 3.9 对全部 .py 做 ast.parse 语法检查 → 打包 tar（排除 .env）scp 到 app01/app02 解压到 releases/<构建号> → 切 current 软链 → 重启 systemd → 两台 GET /login 必须 200，任一失败自动切回上一版本并重启（回滚）。实测构建 #4 发布 SUCCESS、#5 坏版本自动回滚。
- **回滚怎么实现的？** 发布前先记录每个节点的 `readlink /opt/opslab/current`（上一版本），健康检查失败就 `ln -sfn` 切回旧版本并重启服务。版本目录保留（release 3/4/5 都在），所以回滚是秒级切软链，不是重新构建。
- **双节点定时巡检怎么防重复？** 两层：进程内 APScheduler `max_instances=1` + `/tmp/opslab-scheduler.lock` flock 文件锁（防一台机器 2 个 worker 重复）；跨节点用环境变量主备式（app01 启用调度器、app02 不启用），生产可升级 MySQL GET_LOCK。
- **Python 3.9 跑 3.10 代码报什么错？** `TypeError: unsupported operand type(s) for |`——`str | None` 注解在 import 时被求值，3.9 没有 PEP 604。解法：模块顶部加 `from __future__ import annotations` 让注解延迟为字符串；根治是统一 Python 版本。
- **安全基线做了什么？** SSH：PermitRootLogin no、MaxAuthTries、LoginGraceTime；fail2ban（10 分钟失败 5 次封 10 分钟，systemd journal 后端）；MySQL 应用账号只授单库权限 + 来源网段白名单；.env/备份/私钥 600；Grafana/Jenkins 改出厂凭据 + 关匿名。全部用 Ansible 下发，幂等可重复执行。

---

## 七、文档导航 & 学习资源

- 文档索引见 [`docs/README.md`](./README.md)（主线手册 00~06、精讲补课、过程档案、截图清单）。
- Python 补课视频（已看完）：B 站 **林粒粒呀**《3小时超快速入门 Python》BV1Jgf6YvE8e（看精选 17 集）+ **码农高天** 装饰器 BV1Gu411Q7JV。
- 下一步继续：补 Phase 5 三张截图（Jenkins 构建成功/回滚日志/平台 8081 页面）并拍 `v0.6-p5-cicd` 快照；然后进 **Phase 6 收尾展示**（README 重写、简历、脱敏转 Public）。
