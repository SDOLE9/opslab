# OpsLab 项目总结（Phase 0 ~ Phase 3A）—— 复习手册 & 面试速记

> 用途：你可能隔几天忘了细节，看这一份就能把整个项目捡起来。
> 覆盖时间：2026-12-20 ~ 2027-01-01（Phase 0、Phase 1、Phase 2、Phase 3-A 已完成；Phase 3-B 起待继续）。
> 想看每一步的原始操作：`docs/README.md` 里有全部文档导航。

---

## 一、一页看懂：这个项目到底在做什么？

**一句话**：我们模拟了一家公司的生产网站系统，并自己写了一套"物业巡检队"去管它。

它由**两条线**组成，不要混：

| 线 | 是什么 | 谁做的 | 现在状态 |
| --- | --- | --- | --- |
| **业务环境线**（模拟真实公司网站） | 6 台 Linux 组成高可用 Web 集群：Nginx 入口（VIP）→ 双 Tomcat 后端 → MySQL 主从数据库 | 部署现成的开源软件并运维 | ✅ 高可用已完成 |
| **自研平台线**（简历上的"自研系统"） | **OpsLab Inspector 巡检平台**：Flask 写的 Web 后台，登录、主机资产、巡检任务、SSH 采集 7 类指标、巡检记录 | 你自己维护的 Python 代码 | ✅ v0.5 完成（v1.0 告警/钉钉待做） |
| **监控线**（Phase 3 新增） | Prometheus + Grafana + Alertmanager + node_exporter 监控 7 台机器 | 部署开源监控 | ✅ 监控基础（P3-A）完成 |

**三个"看"与"管"的分工（面试常问）**：
- **Grafana/Prometheus**：解决"**看**"——持续采集指标、画大盘曲线、趋势和容量分析；
- **自研巡检平台**：解决"**管**"——资产台账、按任务做业务语义巡检（端口、进程、HTTP、磁盘阈值）、留巡检记录、告警闭环（v1.0 做告警合并/恢复/钉钉通知）；
- 两者互补，不重复造轮子。

### 节点表（7 台虚拟机，VMware NAT 网络 `192.168.100.0/24`，网关 `.2`）

| 主机 | IP | 角色 | 装了什么 |
| --- | --- | --- | --- |
| template | 192.168.100.10 | 克隆母机（**保持关机，别动**） | 基线模板 |
| lb01 | 192.168.100.11 | 主入口 | Nginx + Keepalived（MASTER，优先级 100） |
| lb02 | 192.168.100.12 | 备入口 | Nginx + Keepalived（BACKUP，优先级 90） |
| app01 | 192.168.100.21 | 应用节点 1 | Tomcat 10.1.63（8080）；以后也跑 Gunicorn 巡检平台 |
| app02 | 192.168.100.22 | 应用节点 2 | Tomcat 10.1.63（8080） |
| db01 | 192.168.100.31 | MySQL 主库 | MySQL 8.0.46（3306，可写，binlog） |
| db02 | 192.168.100.32 | MySQL 从库 | MySQL 8.0.46（3306，只读，super_read_only） |
| mon01 | 192.168.100.41 | 监控机 | Prometheus(9090) + Grafana(3000) + Alertmanager(9093) + node_exporter(9100) |
| **VIP** | **192.168.100.100** | 虚拟 IP（Keepalived 管理） | 平时在 lb01，lb01 挂了自动漂 lb02 |

- 7 台机器都装了 `node_exporter`（9100），被 mon01 的 Prometheus 抓取。
- 所有机器：Rocky Linux 9、时区 Asia/Shanghai、chrony 时间同步、SELinux Enforcing、firewalld 开启、ops 用户（wheel + sudo 免密 + SSH 密钥登录，root 禁止 SSH 登录）。
- 实验环境统一密码/密钥不写进本总结；MySQL/平台连接信息在 `inspector/.env`（本地文件，已 gitignore）。

### 三条核心链路（背下来就能讲项目）

```text
① 用户访问业务链路（高可用）
浏览器 → http://192.168.100.100（VIP，平时在 lb01）
       → lb01 Nginx :80（upstream 轮询 app01/app02）
       → app01:8080 或 app02:8080 的 Tomcat
   故障：停 app01 → Nginx 自动把请求转给 app02（仍 200）；两台都停才 502；
         停 lb01 的 Keepalived → VIP 漂到 lb02，访问不中断；lb01 恢复 → VIP 自动回切。

② 自研巡检平台链路（v0.5）
Windows 浏览器 → http://127.0.0.1:5000（Flask；上线后是 app01/app02 的 Gunicorn）
   → 登录 admin → 巡检任务「立即执行」
   → collector.py 用 paramiko + 私钥 ~/.ssh/id_ed25519 SSH 到目标主机（ops 用户）
   → 在目标机执行只读命令：top / free / df / ss / pgrep / curl
   → 解析判定（正常/异常）→ 写入 inspect_runs + inspect_results（db01 的 MySQL）
   → db01 通过 binlog 实时复制到 db02 → 页面展示巡检记录详情。

③ 监控链路（P3-A）
7 台 node_exporter(:9100) ← 每 15 秒被 mon01 的 Prometheus(:9090) 拉取
   → 加载告警规则 opslab-rules.yml（NodeDown / CPU / 内存 / 磁盘）
   → 告警送 Alertmanager(:9093)（分组去重；钉钉通知待 P3-B）
   → Grafana(:3000) 用 Prometheus 做数据源，展示 Node Exporter Full 大盘。
```

---

## 二、时间线：每个阶段完成了什么（含产出物）

| 阶段 | 时间 | 做了什么 | 产出/证据 |
| --- | --- | --- | --- |
| **Phase 0** 环境基线 | 12/20 ~ 12/23 | 装 VMware、VMnet8 网段规划；安装 Rocky 9 minimal 模板机；克隆 7 台；静态 IP（nmcli）、主机名、/etc/hosts、chrony 时间、ops 用户 + sudo 免密 + SSH 密钥加固、firewalld、SELinux 保持 Enforcing；写幂等初始化脚本 | `scripts/init-node.sh`、`docs/00-操作手册.md`、`docs/01-环境规划.md`、`docs/phase0-复盘.md`、快照 `v0.1-baseline` |
| **Phase 1** 单机部署 + 平台 v0.1 | 12/24 ~ 12/29 | app01 装 JDK17 + Tomcat 10.1.63（systemd 托管、`catalina.sh run`、JAVA_HOME 自动探测）；db01 装 MySQL 8.0.46（安全初始化、建 opslab 库/账号、3306 只放内网）；lb01 装 Nginx 反代（upstream 指向 app01:8080、SELinux 放行）；A4 演练 200→停 Tomcat→502→恢复；平台 v0.1（Flask + SQLite：登录 + 主机 CRUD） | 截图 `p1-tomcat-browser.png`、`p1-nginx-proxy-200.png`、`p1-nginx-502.png`、`p1-inspector-login.png`、`p1-inspector-hosts.png`；`docs/02-单机部署.md`、`docs/phase1-部署记录.md`、`docs/A1-Tomcat从零精讲.md`、`docs/PartB-Python与平台启动精讲.md` |
| **Phase 2** 高可用 + 平台 v0.5 | 12/29 ~ 1/1 | **P2-A** app02 装 Tomcat，lb01 upstream 加第二台，故障切换 4 个状态码全 200；**P2-B** lb02 装 Nginx，两台配 Keepalived，VIP 192.168.100.100 漂移+回切均 200；**P2-C** db01→db02 MySQL 主从（ROW binlog、repl 账号、从库 super_read_only），`SHOW REPLICA STATUS` 两个 Yes，同步测试通过；**P2-D** 平台 v0.5：paramiko SSH 采集 7 类巡检项、任务/记录页面、数据库切 db01 MySQL，6 主机 3 任务执行全绿 | 截图 `p2-*`（9 张）；`docs/03-高可用.md`、`docs/phase2-部署记录.md`；快照 `v0.3-p2-ha` |
| **Phase 3-A** 监控基础 | 1/1 | mon01 装 Prometheus 3.15.1 / Alertmanager 0.34.2 / Grafana 10.2.6 / node_exporter 1.13.1；6 台业务节点装 node_exporter；Prometheus 抓 7 节点 + 自身 **8/8 UP**；配 4 条告警规则；Grafana 加数据源、导入 Node Exporter Full 大盘；修 SELinux 导致 Grafana 连不上 Prometheus 的坑 | 截图 `p3-prometheus-targets.png`、`p3-grafana-overview.png`；`docs/04-监控告警.md`、`docs/phase3-部署记录.md` |
| **Phase 3-B** 平台 v1.0 | **待做（明天开始）** | 告警中心页面；巡检异常生成/合并/自动恢复告警；钉钉加签通知；APScheduler 定时巡检；仪表盘 ECharts 图表；系统设置页 | 计划产出：`p3-alert-center.png`、钉钉告警/恢复截图、`p3-dashboard-overview.png`、`p3-alert-close-loop.gif` |
| **Phase 3-C** 故障演练 | 待做 | 停服务/占磁盘触发告警→恢复自动消警，录 GIF | 快照 `v0.4-p3-monitor` |
| **Phase 4** 日志备份 + Ansible | 待做 | Loki/Promtail 日志（可选）、mysqldump 备份到云机、Ansible 下发配置 | — |
| **Phase 5** 安全 + CI/CD | 待做 | 安全基线、Jenkins 流水线、Gunicorn 部署平台到 app01/app02 + 文件锁 | — |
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
| `app.py` | 入口：`create_app()` 工厂函数（读配置、初始化 db/login、注册 5 个蓝图、`db.create_all()` 建表、`ensure_admin()` 建 admin/admin123）；`if __name__ == "__main__": app.run(...)`（被 Gunicorn import 时不会执行 `app.run`） |
| `config.py` | 读 `.env`：`SECRET_KEY`、`DATABASE_URL`（不配默认 SQLite `opslab.db`，配了就连 db01 MySQL） |
| `models.py` | 9 张表：`User`、`Host`、`InspectTask`、`InspectTaskHost`、`InspectItem`、`InspectRun`、`InspectResult`、`Alert`（v1.0 用）、`Setting`；密码用 `generate_password_hash`（scrypt 加盐哈希，不存明文） |
| `auth.py` | 登录 `/login`、退出 `/logout`；`_safe_next()` 防开放重定向；`login_user` 写 session |
| `collector.py`（v0.5 新增） | 采集器：paramiko 连目标机（每主机一次连接）、7 类巡检项命令构造/解析/判定、`execute_task()` 写 `inspect_runs`/`inspect_results` 并更新 host 状态 |
| `views/dashboard.py` | 仪表盘统计（主机数、今日巡检次数、活跃告警数） |
| `views/hosts.py` | 主机 CRUD + 搜索筛选（`@hosts_bp.route("")` + `@login_required` 装饰器） |
| `views/tasks.py`（v0.5 新增） | 巡检任务列表/新建/编辑/删除、`POST /tasks/<id>/run` 立即执行（表单动态增删巡检项 + 校验） |
| `views/records.py`（v0.5 新增） | 巡检记录列表 `/records`、详情 `/records/<run_id>`（按主机分组展示） |
| `templates/` | `base.html`（侧边栏+顶栏+flash）、`login.html`、`dashboard.html`、`hosts/*`、`tasks/*`、`records/*` |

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
# 明天 P3-B 会加：DINGTALK_WEBHOOK=... / DINGTALK_SECRET=...
```
> 密码里 `@` 在 URL 中必须编码成 `%40`，否则连接串解析错位。

### 3.11 Git / GitHub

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

---

## 五、现在完成了什么 / 后续还要做什么

### 已完成（截至 2027-01-01 01:10）
- ✅ **Phase 0**：7 台虚拟机基线环境 + 快照 + 初始化脚本 + 复盘
- ✅ **Phase 1**：Tomcat（app01）+ MySQL（db01）+ Nginx 反代（lb01）+ 200/502 演练 + 平台 v0.1（登录/主机管理）+ 首次 Git 提交
- ✅ **Phase 2**：双 Tomcat 负载均衡（app01/app02）→ Keepalived VIP 漂移/回切（lb01/lb02）→ MySQL 主从（db01/db02）→ 平台 v0.5（paramiko 7 类巡检、任务/记录、切 db01 MySQL）
- ✅ **Phase 3-A**：mon01 Prometheus + Grafana + Alertmanager + node_exporter；7 台 node_exporter；Targets 8/8 UP；4 条告警规则；Grafana 大盘
- ✅ GitHub 仓库已建并持续推送（Private）：`https://github.com/SDOLE9/opslab`，提交历史真实记录每天进度
- ✅ 展示截图：Phase 1~3A 共约 20 张，归档 `docs/images/`，已勾选 `docs/截图清单.md`

### 后续待做（按顺序）
1. **明天：P3-B 平台 v1.0（代码我来写）**
   - 先建钉钉群自定义机器人（安全设置选「加签」），把 Webhook 和加签密钥填进 `inspector/.env` 的 `DINGTALK_WEBHOOK` / `DINGTALK_SECRET`（只填本地，不提交）
   - 功能：告警中心页面；巡检异常自动生成告警 + 同主机同项同目标未恢复告警合并；下次正常自动恢复；钉钉加签通知（告警/恢复各一条）；APScheduler 按 `cron_expr` 定时巡检；仪表盘 ECharts 图表；系统设置页
2. **P3-C 故障演练**：停 app02 Tomcat 触发告警→钉钉响→恢复→自动消警+恢复通知（录 `p3-alert-close-loop.gif`）；停 node_exporter 看 Prometheus `NodeDown`；造磁盘大文件触发磁盘告警；拍快照 `v0.4-p3-monitor`
3. **Phase 4**：Loki + Promtail 日志（可选）；MySQL 定时备份（mysqldump + 传到云机）；Ansible 用 `ansible/inventory.ini` 写 Role 批量下发 node_exporter/Prometheus 配置/Nginx 配置（把手工部署变成自动化）
4. **Phase 5**：平台部署到 app01/app02（Gunicorn + systemd + Nginx 反代，APScheduler 加文件锁防双节点重复巡检）；安全基线加固；Jenkins CI/CD 流水线（拉代码→检查→分发→健康检查→回滚）
5. **Phase 6**：故障演练合集、重写最终 README（架构图 + 精选截图 + 演示视频）、简历包装、GitHub 转 Public（**先脱敏**：文档里有实验环境密码和本地 IP，公开前检查一遍）、软考报名关注（8 月报名 10 月考试）

---

## 六、面试速记

### 1 分钟项目介绍（背这个）
> 我搭了一个 6 节点的 Linux 高可用 Web 集群：入口是 Keepalived 虚拟 IP + 双 Nginx，后端双 Tomcat 做负载均衡，数据库是 MySQL 一主一从用 ROW 格式 binlog 同步；另外自己用 Flask + paramiko 写了一个运维巡检平台，可以录入资产、创建巡检任务，通过 SSH 到各节点采集 CPU、内存、磁盘、负载、端口、进程、HTTP 七类指标，结果落 MySQL 并展示巡检记录；监控侧用 Prometheus + node_exporter + Grafana + Alertmanager 采集 7 台机器指标并配了告警规则。项目里实际踩过 SELinux、MySQL 主从只读、Keepalived 漂移、Nginx 502 等排障。

### 高频追问要点
- **Nginx 为什么 502？** 网关拿到请求但连不上后端（`connect() failed 111 Connection refused`）；查后端进程、端口监听、SELinux `httpd_can_network_connect`；上游全挂才 502，一台挂自动切另一台。
- **Keepalived 原理？** VRRP 组播心跳（IP 协议 112），同 `virtual_router_id`、`priority` 大者 MASTER 持有 VIP；MASTER 挂了 BACKUP 在 `advert_int` 超时后接管 VIP；恢复后抢占回切。防火墙要放行 vrrp 协议。
- **MySQL 主从怎么配？** 主库 `server-id=1` + `log-bin` + `binlog_format=ROW`，建 `repl` 账号只授 `REPLICATION SLAVE`；导出快照（`--single-transaction`）导入从库；从库 `server-id=2`、`relay-log`、`read_only` + `super_read_only`；`CHANGE REPLICATION SOURCE TO ...` + `GET_SOURCE_PUBLIC_KEY=1`（MySQL 8 caching_sha2_password 需要）+ `START REPLICA`；看两个 `Running: Yes` 和 `Seconds_Behind_Source`。
- **为什么从库 root 还能写？** `read_only` 不限制有 SUPER 权限的账号，必须 `super_read_only=ON`。
- **SELinux 踩过什么？** ① 从 `/tmp` mv unit 文件标签变 `user_tmp_t`，systemd 不认，`restorecon` 修复；② Nginx 反代要 `httpd_can_network_connect=1`；③ Grafana 连 Prometheus 要 `grafana_can_tcp_connect_prometheus_port=1`。
- **Prometheus 和你的巡检平台有什么区别？** Prometheus 是时序监控（拉模型、持续采集指标、画趋势、告警规则），平台是运维管理（资产台账、业务语义巡检、巡检记录、告警处置闭环、钉钉通知）；一个解决"看"，一个解决"管"。
- **Flask 项目结构？** 应用工厂 `create_app()` + 蓝图（auth/dashboard/hosts/tasks/records）；`@route` 注册路由、`@login_required` 包登录检查；`db.create_all()` 建表；SQLAlchemy 9 张表；密码 scrypt 加盐哈希。
- **paramiko 采集怎么做的？** 读本机 `~/.ssh/id_ed25519` 私钥连接目标机 `ops` 用户，每台主机复用一次连接执行多个只读命令；单项异常不影响其他项；结果落 `inspect_results`，主机状态 online/offline 更新。
- **定时巡检双节点重复执行怎么办？** 平台部署到 app01/app02 两台时用文件锁（`fcntl.flock`）或数据库锁保证同一时刻只有一个节点执行任务（P3-B/P5 实现）。

---

## 七、文档导航 & 学习资源

- 文档索引见 [`docs/README.md`](./README.md)（主线手册 00~04、精讲补课、过程档案、截图清单）。
- Python 补课视频（已看完）：B 站 **林粒粒呀**《3小时超快速入门 Python》BV1Jgf6YvE8e（看精选 17 集）+ **码农高天** 装饰器 BV1Gu411Q7JV。
- 下一步继续：明天先按 `docs/04-监控告警.md` 的 P3-B 计划 + 钉钉机器人创建步骤操作，然后让我写 v1.0 代码。
