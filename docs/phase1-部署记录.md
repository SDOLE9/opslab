# Phase 1 部署与验证记录（真实实施档案）

> 这份文档记录 Phase 1 每一步实际部署后的**验证证据与配置要点**，和 `02-单机部署.md`（教程）区分开：教程是怎么做，这份是做完的凭证。
> 存放约定：浏览器界面截图放 `images/` 并用相对路径引用；命令输出贴纯文本代码块（清晰、可检索）。

---

## A1. app01 部署 Tomcat 10.1（2026-12-24 完成）

- **主机**：`app01`（`192.168.100.21`）
- **版本**：OpenJDK 17.0.21.1（headless） + Apache Tomcat **10.1.63**（二进制发行包）
- **安装目录**：`/opt/tomcat`（所有者 `tomcat:tomcat`，服务以 `tomcat` 系统用户运行，禁止登录 shell `/sbin/nologin`）
- **服务托管**：systemd unit `/etc/systemd/system/tomcat.service`（已 `enable` 开机自启，标签 `tomcat_unit_file_t`，`JAVA_HOME` 指向实际 JDK 目录，`catalina.sh run` 前台运行，JVM `-Xms256m -Xmx256m`）

**部署后 6 项核验结果：**
```text
$ hostname
app01
$ systemctl is-active tomcat
active
$ grep JAVA_HOME /etc/systemd/system/tomcat.service
Environment=JAVA_HOME=/usr/lib/jvm/java-17-openjdk-17.0.21.1.2-2.2.el9.x86_64
$ sudo ss -lntp | grep 8080
LISTEN 0      100                     *:8080            *:*    users:(("java",pid=3123,fd=43))
$ sudo firewall-cmd --list-ports
8080/tcp
$ curl -sI http://127.0.0.1:8080 | head -1
HTTP/1.1 200
$ ls -Z /etc/systemd/system/tomcat.service
unconfined_u:object_r:tomcat_unit_file_t:s0 /etc/systemd/system/tomcat.service
```

**外部浏览器访问验证**（Windows 浏览器打开 `http://192.168.100.21:8080`）：

![A1 Tomcat 部署成功](images/p1-tomcat-browser.png)

**踩坑复盘**：详细见 [`A1-Tomcat从零精讲.md`](./A1-Tomcat从零精讲.md) 第四节（SELinux `mv` 标签残留导致 unit 不识别、`JAVA_HOME` 路径写死不存在的目录导致 `failed` 与 `Start request repeated too quickly` 熔断）。

---

## A2. db01 部署 MySQL 8（2026-12-24 完成）

- **主机**：`db01`（`192.168.100.31`）
- **版本**：MySQL Community Server **8.0.46**（Rocky AppStream `mysql-server` 包，服务名 `mysqld`）
- **预检处理**：Rocky minimal 未预装 `perl`，安装时一并安装 `mysql-server perl perl-Term-ReadLine`（否则安全初始化脚本 `mysql_secure_installation` 无法执行）。

**1. 服务与监听状态**（监听 `*:3306` 所有网卡；另见的 `33060` 是 MySQL 8 默认 X Protocol 端口，防火墙未放行）：
```text
$ systemctl is-active mysqld
active
$ sudo ss -lntp | grep 3306
LISTEN 0      151                *:3306             *:*
```

**2. 安全初始化结果**（root 密码已设置，插件为 MySQL 8 默认的 `caching_sha2_password`；匿名用户已清理、root 禁止远程登录、test 库已移除）：
```text
$ mysql -u root -p -e "SELECT user, host, plugin FROM mysql.user; SHOW DATABASES;"
user             host             plugin
opslab           192.168.100.%    caching_sha2_password
mysql.infoschema localhost        caching_sha2_password
mysql.session    localhost        caching_sha2_password
mysql.sys        localhost        caching_sha2_password
opslab           localhost        caching_sha2_password
root             localhost        caching_sha2_password

Database
information_schema
mysql
opslab
performance_schema
sys
```
要点：`root` 只有 `localhost`（仅限本机登录），业务账号 `opslab` 区分了 `localhost` 与 `192.168.100.%`（仅允许内网网段来源）两条记录。

**3. 防火墙 rich rule**（只放行 `192.168.100.0/24` 内网网段访问 3306，不裸放 3306/tcp 给所有人）：
```text
$ sudo firewall-cmd --list-rich-rules
rule family="ipv4" source address="192.168.100.0/24" port port="3306" protocol="tcp" accept
```

**4. 跨机器真实连接测试**（在 **lb01（`192.168.100.11`）** 上通过 TCP 连接 db01，验证网络、防火墙与网段授权同时生效）：
```text
$ mysql -h 192.168.100.31 -u opslab -p -e 'SELECT CURRENT_USER() AS 实际匹配的账号, DATABASE() AS 当前库, @@hostname AS 数据库主机;' opslab
实际匹配的账号            当前库    数据库主机
opslab@192.168.100.%     opslab    db01
```
同时从 Windows 宿主机（VMnet8 地址 `192.168.100.1`，属于 `192.168.100.0/24` 网段）TCP 探测 `192.168.100.31:3306` 连接成功，MySQL 正常返回 `8.0.46` 握手包。

---

## A3. lb01 部署 Nginx 反向代理（2026-12-24 完成）

- **主机**：`lb01`（`192.168.100.11`），软件 Nginx `1.20.1`
- **配置文件**：`/etc/nginx/conf.d/opslab.conf`（已备份到仓库 `configs/nginx/opslab.conf`）
- **SELinux**：保持 Enforcing，设置 `setsebool -P httpd_can_network_connect 1`（允许 Nginx 作为反向代理主动连接后端 Tomcat 的 8080 端口，否则后端访问被 SELinux 拦截返回 502）
- **防火墙**：放行 `http`（80/tcp）

**验证结果（从 Windows 直接请求 lb01 的 80 端口）：**
```text
lb01 $ systemctl is-active nginx
active
lb01 $ getsebool httpd_can_network_connect
httpd_can_network_connect --> on
lb01 $ curl -sI http://127.0.0.1 | head -3
HTTP/1.1 200
Server: nginx/1.20.1

Windows 访问 http://192.168.100.11：
HTTP状态码: 200
页面标题: <title>Apache Tomcat/10.1.63</title>   （证明请求由 Nginx 转发给了 app01 的 Tomcat，而非 Nginx 默认页）
```
（待补截图：`images/p1-nginx-proxy-200.png`）

---

## Part B. 巡检平台 v0.1 本地运行（2026-12-29 完成）

- **环境**：Windows 11 + 微软商店 Python **3.13.14**，虚拟环境 `inspector/.venv`
- **依赖**：Flask 3.1.3、Flask-SQLAlchemy 3.1.1、Flask-Login 0.6.3、PyMySQL 1.2.4、cryptography 51.0.1、python-dotenv（见 `inspector/requirements.txt`）
- **启动方式**：`.\.venv\Scripts\Activate.ps1` 后 `python app.py`（`debug=True`，仅监听 `127.0.0.1:5000`，不对外暴露）
- **数据库**：默认 SQLite 文件 `inspector/opslab.db`（首次启动由 `db.create_all()` 自动建 9 张表；`ensure_admin()` 创建 admin，密码以 scrypt 加盐哈希存储）
- **验收结果**：登录/未登录 302 拦截正常；主机管理已录入 3 条资产（lb01/app01/db01），搜索、编辑、仪表盘统计正常。
- **当前说明**：列表「状态」列为 `未知` 是预期行为——v0.1 仅资产管理，真实 SSH 巡检与状态更新在 v0.5 实现。

![平台登录页](images/p1-inspector-login.png)
![主机管理列表](images/p1-inspector-hosts.png)

---

## A4. Nginx 502 故障演练（2026-12-29 完成）

**演练步骤**：浏览器访问 `http://192.168.100.11` 正常返回 Tomcat 页面 → `sudo systemctl stop tomcat`（app01）→ 刷新返回 **502 Bad Gateway** → `sudo systemctl start tomcat` 恢复。

**正常态（200）**：
![Nginx 反代正常](images/p1-nginx-proxy-200.png)

**后端 Tomcat 停止后（502）**：
![Nginx 502](images/p1-nginx-502.png)

**error.log 证据**（lb01 `/var/log/nginx/error.log`）：
```text
connect() failed (111: Connection refused) while connecting to upstream,
client: 192.168.100.1, server: _, request: "GET / HTTP/1.1",
upstream: "http://192.168.100.21:8080/", host: "192.168.100.11"
```
**结论**：502 的含义是 Nginx 作为网关向后端 `192.168.100.21:8080` 发起连接时被拒绝（Connection refused），即后端服务不可用，而非 Nginx 本身故障。

### 演练中发现的额外问题：虚拟机时钟漂移（已修复）

- **现象**：本次 502 发生在 12 月 29 日，但 lb01 的 error.log 时间戳仍显示 **12 月 24 日**。
- **原因**：虚拟机关机约 5 天，恢复后系统时钟停留在关机时刻；chronyd 未立即大步校正，`chronyc sources` 显示样本偏移约 **-6816 分钟**。
- **处理**：对 lb01/app01/db01 执行 `sudo systemctl restart chronyd` 后 `sudo chronyc -a makestep`，三台机器时间均恢复为 **2026-12-29 14:41 CST**。
- **运维启示**：排障前先确认 `date` 正确；日志时间轴错误会严重干扰故障定位，后续定时巡检、MySQL 主从和备份调度都依赖准确时钟。
