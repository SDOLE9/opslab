# Phase 2 部署与验证记录（高可用）

> 记录 Phase 2 每个子阶段实际部署后的验证证据。教程步骤见 [`03-高可用.md`](./03-高可用.md)。

---

## P2-A. 双应用节点 + Nginx 负载均衡（2026-12-29 完成）

- **app02（192.168.100.22）**：安装 OpenJDK 17（headless）+ Tomcat **10.1.63**，目录 `/opt/tomcat`，服务名 `tomcat`（systemd 托管，`JAVA_HOME` 自动探测写入，`catalina.sh run` 前台运行，`-Xms256m -Xmx256m`），防火墙放行 `8080/tcp`。
- **lb01（192.168.100.11）**：`/etc/nginx/conf.d/opslab.conf` 的 `upstream app_upstream` 改为双后端：

```nginx
upstream app_upstream {
    server 192.168.100.21:8080;
    server 192.168.100.22:8080;
}
```

配置已同步回仓库 `configs/nginx/opslab.conf`；`nginx -t` 通过后 `systemctl reload nginx` 平滑生效。

**app02 直接访问验证**：

![app02 Tomcat](images/p2-app02-tomcat.png)

**故障切换演练结果**（Windows PowerShell `curl.exe`，4 个状态码全部 200）：

| 操作 | 访问 `http://192.168.100.11` 返回 |
| --- | --- |
| app01、app02 都在线 | 200 |
| 停 app01（`systemctl stop tomcat`） | 200（请求被 Nginx 转到 app02） |
| 恢复 app01，停 app02 | 200（请求转回 app01） |
| 两台都恢复 | 200 |

![故障切换 curl 输出](images/p2-failover-curl.png)

**远程复核**（2026-12-29 17:36）：lb01 `nginx active`；app01、app02 `tomcat active`；经 `192.168.100.11` 返回 200。

**备注**：
- `nginx -t` 出现 `conflicting server name "_" on 0.0.0.0:80, ignored` 警告：系统默认 nginx.conf 中 server 也使用 `server_name _`，无害；`listen 80 default_server` 保证按 IP 访问仍进入我们的反代配置。
- PowerShell 下 `curl.exe -w` 中文字符乱码是 GBK/UTF-8 编码差异，状态码正确；可改英文标签或 `chcp 65001`。

---

## P2-B. Keepalived VIP 高可用（2026-12-29 完成）

- **lb02（192.168.100.12）**：安装 Nginx（与 lb01 相同 `opslab.conf` 双后端配置）、`httpd_can_network_connect=1`、放行 http；安装 Keepalived（`state BACKUP`、`priority 90`、`router_id LB02`、`interface ens160`、`virtual_router_id 51`、`auth_pass OpsLab26`、VIP `192.168.100.100/24`）。
- **lb01（192.168.100.11）**：安装 Keepalived（`state MASTER`、`priority 100`、`router_id LB01`，其余同上）；两台均放行 VRRP rich rule。

**验证结果**：

| 阶段 | lb01 `ip -br a show ens160` | lb02 `ip -br a show ens160` | `http://192.168.100.100` |
| --- | --- | --- | --- |
| 初始（主备正常） | `192.168.100.11/24` + **`192.168.100.100/24`** | `192.168.100.12/24` | 200 |
| 停 lb01 keepalived 3 秒后 | `192.168.100.11/24` | `192.168.100.12/24` + **`192.168.100.100/24`** | 200 |
| 恢复 lb01 keepalived 3 秒后 | `192.168.100.11/24` + **`192.168.100.100/24`** | `192.168.100.12/24` | 200 |

![VIP 访问成功](images/p2-keepalived-vip.png)
![VIP 漂移前](images/p2-vip-before-failover.png)
![VIP 漂移后（VIP 已在 lb02 上，仍返回 200）](images/p2-vip-failover.png)
![VIP 回切后（lb01 恢复 keepalived，VIP 抢占回 lb01，仍返回 200）](images/p2-vip-failback.png)

**说明**：停 lb01 的 Keepalived 后 VIP 自动漂移到 lb02；恢复后因 lb01 优先级 100 > 90 自动抢占回切。演示完成后已恢复 lb01 keepalived 运行状态。

## P2-C. MySQL 主从复制（db01 主 → db02 从）（2026-12-31 完成）

- **db01（主，192.168.100.31）**：`/etc/my.cnf.d/99-replication.cnf` 配置 `server-id=1`、`log-bin=mysql-bin`、`binlog_format=ROW`；创建复制账号 `repl@192.168.100.%`（仅授予 `REPLICATION SLAVE` 权限）。
- **db02（从，192.168.100.32）**：安装 MySQL 8.0.46 并 `mysql_secure_installation`；配置 `server-id=2`、`relay-log=relay-bin`、`read_only=ON`、**`super_read_only=ON`**；导入 `opslab` 初始 dump 后配置 `CHANGE REPLICATION SOURCE TO`（`SOURCE_HOST=192.168.100.31`、`SOURCE_USER=repl`、`GET_SOURCE_PUBLIC_KEY=1`）并 `START REPLICA`。

**复制状态验证**（db02 `SHOW REPLICA STATUS\G`）：

![MySQL 主从状态](images/p2-mysql-replication.png)

关键值：`Replica_IO_Running: Yes`、`Replica_SQL_Running: Yes`、`Seconds_Behind_Source: 0`、`Last_IO_Errno: 0`、`Last_SQL_Errno: 0`、`Source_Log_File: mysql-bin.000001`、`Read_Source_Log_Pos: 1798`、`Exec_Source_Log_Pos: 1798`。

**主库配置与复制账号**：

![主库复制配置](images/p2-mysql-master-config.png)
![复制账号最小权限](images/p2-mysql-repl-user.png)

**主从同步验证**：

| 操作 | db01（主） | db02（从） |
| --- | --- | --- |
| db01 写入 `hello-from-db01` | 有（id=1） | 自动同步有（id=1） |
| db01 写入 `sync-check-2` | 有（id=2） | 自动同步有（id=2） |
| db02 以 root 尝试 `INSERT` | — | 报 `ERROR 1290 ... --super-read-only option`，拒绝写入 |

**踩坑记录：`read_only` 拦不住 root**：初次只配 `read_only=ON` 时，用 root 在 db02 本地执行 `INSERT ... 'should-fail'` 成功写入，导致从库多出一条主库没有的脏数据。原因：root 拥有 SUPER 权限可绕过 `read_only`。修复：从库配置增加 `super_read_only=ON` 并重启；删除从库脏数据 `should-fail`；复查主从两边数据一致（均为 id=1、2），复制状态保持两个 Yes。

---

## P2-D. 巡检平台 v0.5

（待执行后补充）
