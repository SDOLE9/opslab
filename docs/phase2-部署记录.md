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

## P2-B. Keepalived VIP 高可用

（待执行后补充：`p2-keepalived-vip.png`、VIP 漂移前后 `ip -br a` 输出、`curl http://192.168.100.100` 状态码。）

## P2-C / P2-D

（待执行后补充）
