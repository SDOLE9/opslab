# Phase 4：日志集中 + 备份 + Ansible 自动化

> 目标：让运维从"手工敲命令"升级为"可观测 + 可恢复 + 可自动化"。
> 本阶段全部在真实集群上执行并验证（2027-01-02）。

| 子阶段 | 内容 | 状态 |
| --- | --- | --- |
| P4-A | mon01 部署 Loki + 7 台节点 Promtail 采集日志，Grafana 接入 Loki 数据源 | ✅ |
| P4-B | db01 MySQL 自动备份（mysqldump + systemd timer）→ 同步 db02 + 保留 7 天 + 恢复演练 | ✅ |
| P4-C | mon01 安装 Ansible，编写 Role/Playbook 下发 Promtail/Nginx 配置并做全节点检查 | ✅ |

---

# P4-A：日志集中（Loki + Promtail）

## 架构

```text
7 台节点（lb01/lb02/app01/app02/db01/db02/mon01）
  └─ Promtail :9080（采集 /var/log/messages、Nginx、Tomcat、MySQL 日志）
        │ push（HTTP 3100）
        ▼
mon01  Loki :3100（存储 /var/lib/loki）
        ▲ 查询
mon01  Grafana :3000（数据源 Loki，Explore 里用 LogQL 查日志）
```

## 1. 安装 Loki 与 Promtail

**软件来源**：EPEL 里没有 loki/promtail；Grafana 官方仓库 `https://rpm.grafana.com/Packages/` 提供 RPM（选 **2.9.17** 稳定版，与 Grafana 10.2 兼容）。从虚拟机直连该源只有 ~15KB/s，所以先在 Windows 下载再 scp：

```powershell
# Windows 下载（约 2.5MB/s）
curl.exe -k -L -o loki-2.9.17.x86_64.rpm     https://rpm.grafana.com/Packages/loki-2.9.17.x86_64.rpm
curl.exe -k -L -o promtail-2.9.17.x86_64.rpm https://rpm.grafana.com/Packages/promtail-2.9.17.x86_64.rpm
# 上传到 mon01（其余 6 台只装 promtail）
scp loki-2.9.17.x86_64.rpm promtail-2.9.17.x86_64.rpm ops@192.168.100.41:/tmp/
```

```bash
# mon01
sudo dnf install -y /tmp/loki-2.9.17.x86_64.rpm /tmp/promtail-2.9.17.x86_64.rpm
# 其余 6 台（lb01/lb02/app01/app02/db01/db02）
sudo dnf install -y /tmp/promtail-2.9.17.x86_64.rpm
```

RPM 自带：`/etc/loki/config.yml`、`/etc/promtail/config.yml`、`/etc/systemd/system/loki.service`、`/etc/systemd/system/promtail.service`，服务默认已 enable/start。

## 2. 配置 Loki（mon01）

仓库文件：[`configs/loki/config.yml`](../configs/loki/config.yml)。关键点：

- `path_prefix: /var/lib/loki`（RPM 默认 `/tmp/loki`，重启可能丢数据）；
- `analytics.reporting_enabled: false`（关闭匿名统计上报）；
- `auth_enabled: false`、单机 `filesystem` 存储、`boltdb-shipper` 索引（单机实验环境足够）。

```bash
sudo mkdir -p /var/lib/loki && sudo chown -R loki:loki /var/lib/loki
sudo cp /tmp/loki-config.yml /etc/loki/config.yml
sudo restorecon /etc/loki/config.yml
sudo systemctl restart loki
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3100/ready   # 刚启动约 10~15 秒后返回 200
```

防火墙只允许内网网段访问 3100：

```bash
sudo firewall-cmd --permanent --add-rich-rule='rule family="ipv4" source address="192.168.100.0/24" port port="3100" protocol="tcp" accept'
sudo firewall-cmd --reload
```

## 3. 配置 Promtail（7 台节点）

仓库模板：[`configs/promtail/promtail.yml.j2`](../configs/promtail/promtail.yml.j2)（`{{ inventory_hostname }}` 作为 `host` 标签，由 Ansible 渲染；手工部署时替换成主机名即可）。

采集四类日志：

| job | 路径 | 说明 |
| --- | --- | --- |
| system | `/var/log/messages` | 所有节点系统日志 |
| nginx | `/var/log/nginx/access.log`、`error.log` | lb01/lb02 |
| tomcat | `/opt/tomcat/logs/catalina.*.log`、`localhost_access_log.*.txt` | app01/app02（**注意不是 catalina.out**，systemd 用 `catalina.sh run` 时日志按日期写文件） |
| mysql | `/var/log/mysql/mysqld.log` | db01/db02 |

**为什么 Promtail 用 root 运行**：`/var/log/messages` 是 `600 root:root`，`/var/log/nginx/` 与 `/opt/tomcat/logs/` 是 `750`，普通 `promtail` 用户读不到（日志会报 `open /var/log/messages: permission denied`）。实验环境用 systemd drop-in 覆盖为 root（[`configs/promtail/promtail.service.override.conf`](../configs/promtail/promtail.service.override.conf)）：

```bash
sudo mkdir -p /etc/systemd/system/promtail.service.d
sudo cp /tmp/promtail-override.conf /etc/systemd/system/promtail.service.d/override.conf
sudo restorecon /etc/systemd/system/promtail.service.d/override.conf
sudo cp /tmp/promtail-config.yml /etc/promtail/config.yml
sudo restorecon /etc/promtail/config.yml
sudo systemctl daemon-reload && sudo systemctl restart promtail
```

> 生产环境建议用 ACL/日志组权限（`setfacl`、把 promtail 加入 nginx/tomcat 组）并保持 promtail 低权限用户。

## 4. Grafana 接入 Loki（含 SELinux 坑）

Grafana API 添加 Loki 数据源（uid `loki`，URL `http://127.0.0.1:3100`，access=proxy）。添加后查询报 **502**，Grafana 日志：

```text
Proxy request failed err="dial tcp 127.0.0.1:3100: connect: permission denied"
```

**原因**：SELinux 的 `grafana_t` 域只允许连接 `http_port_t` 类型的端口（`sesearch -A -s grafana_t -c tcp_socket -p name_connect` 可验证），3100 未分配端口类型；且没有 `grafana_can_tcp_connect_loki_port` 布尔值（只有 prometheus/ldap/mysql/postgresql/elasticsearch 的）。

**解决**（把 3100 标记为 `http_port_t`，与 80/443 同类型）：

```bash
sudo semanage port -a -t http_port_t -p tcp 3100
sudo systemctl restart loki
```

验证：通过 Grafana 代理 `GET /api/datasources/proxy/uid/loki/loki/api/v1/labels` 返回 `["filename","host","job","log_type"]`。

> 这和 Phase 3 的 `grafana_can_tcp_connect_prometheus_port`、Nginx 的 `httpd_can_network_connect` 是同一类 SELinux 网络访问控制问题——**现象都是 permission denied，解法要查策略/布尔值/端口类型**。

## 5. LogQL 常用查询（Grafana → Explore → 数据源 Loki）

```logql
{job="nginx"}                          # Nginx 访问/错误日志
{job="nginx"} |= "502"                 # 只看 502 报错
{job="tomcat", host="app01"}           # app01 的 Tomcat catalina 日志
{job="tomcat", log_type="access"}      # Tomcat 访问日志
{job="mysql"}                          # MySQL 错误日志
{job="system", host="db01"}            # db01 系统日志
```

**验证结果**：
- Loki `/loki/api/v1/label/host/values`：7 台节点全部出现；
- `/loki/api/v1/label/job/values`：`mysql`、`nginx`、`system`、`tomcat` 四类；
- `{job="nginx"}` 查到 lb01 的访问日志；`{job="tomcat"}` 查到 app01/app02 的 catalina 与 access 日志。

**截图**：`docs/images/p4-grafana-loki-logs.png`（Grafana Explore 里 Loki 查到 Nginx/Tomcat 日志）。

---

# P4-B：MySQL 自动备份与恢复演练

## 设计

- **备份脚本**：[`scripts/backup-mysql.sh`](../scripts/backup-mysql.sh)（部署到 db01 `/usr/local/bin/opslab-backup-mysql.sh`）
  1. `mysqldump --single-transaction --routines --triggers --events opslab` 导出 → `gzip -9`；
  2. `gzip -t` 校验压缩包完整 + 生成 `.sha256`；
  3. `scp` 同步到 **db02** 的 `/data/backup/mysql/`（本地 + 另一台数据库节点双份）；
  4. 清理本地与远端 7 天前备份（`find -mtime +7 -delete`）；
  5. `umask 077` + 远端 `chmod 600`：备份含业务数据，权限 600。
- **定时**：[`configs/systemd/opslab-backup.service`](../configs/systemd/opslab-backup.service)（oneshot）+ [`opslab-backup.timer`](../configs/systemd/opslab-backup.timer)（每天 02:00，`Persistent=true` 关机漏跑会补跑）。
- **免密**：db01 的 root 生成 ed25519 密钥，公钥加入 db02 的 `/home/ops/.ssh/authorized_keys`；备份凭据放 `/root/.opslab-backup.cnf`（600，避免密码出现在命令行/history）。

## 部署命令（db01）

```bash
# 凭据文件
sudo tee /root/.opslab-backup.cnf > /dev/null <<'EOF'
[client]
user=root
password=OpsLab@2026
EOF
sudo chmod 600 /root/.opslab-backup.cnf

# 安装脚本与 timer
sudo cp /tmp/opslab-backup-mysql.sh /usr/local/bin/opslab-backup-mysql.sh
sudo chmod 750 /usr/local/bin/opslab-backup-mysql.sh
sudo restorecon /usr/local/bin/opslab-backup-mysql.sh
sudo cp /tmp/opslab-backup.service /tmp/opslab-backup.timer /etc/systemd/system/
sudo restorecon /etc/systemd/system/opslab-backup.service /etc/systemd/system/opslab-backup.timer
sudo systemctl daemon-reload
sudo systemctl enable --now opslab-backup.timer

# 手动触发一次
sudo systemctl start opslab-backup.service
sudo journalctl -u opslab-backup.service -n 10 --no-pager
```

## 验证结果（2027-01-02 00:26~00:28）

- `systemctl list-timers opslab-backup.timer`：下次执行 `Sat 2027-01-02 02:00:00 CST`；
- db01 生成 `opslab-20270102-002711.sql.gz`（4.8K，权限 `600 root`）+ `.sha256`；
- db02 同步收到同名文件（权限 `600 ops`），`sha256sum -c` 结果 **OK**；
- **恢复演练**（db01 导入临时库 `opslab_restore_test`，`sudo zcat 备份 | mysql opslab_restore_test`）：

| 校验项 | 结果 |
| --- | --- |
| 表数量 | 10（9 张业务表 + Phase 2 的 repl_test） |
| 主机数 | 6（lb01/lb02/app01/app02/db01/db02） |
| 巡检任务数 | 3 |
| 巡检记录数 | 9 |
| 告警数 | 3 |

恢复校验完成后已 `DROP DATABASE opslab_restore_test`。

## 踩坑

- **ops 用户读不了 600 的备份文件**：`zcat: Permission denied`，恢复时用 `sudo zcat`（或 `sudo cat`）。
- 备份脚本由 root 运行，db01 的 **ops** 用户没有 db02 host key，手工用 ops 检查 `ssh db02` 会 `Host key verification failed`；脚本里 root 用 `StrictHostKeyChecking=no` 已正常同步（验证请从 Windows 或 root 执行）。

---

# P4-C：Ansible 自动化

## 1. 控制节点准备（mon01）

```bash
sudo dnf install -y ansible        # EPEL: ansible 7.7.0 / ansible-core 2.14.18
ansible --version
# 生成控制节点密钥并分发到 7 台节点的 ops authorized_keys（含 mon01 自己）
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
```

仓库里的 [`ansible/inventory.ini`](../ansible/inventory.ini) 已有 4 组（lb/app/db/mon）与 `ansible_user=ops`、`ansible_ssh_private_key_file=~/.ssh/id_ed25519`。把 `ansible/` 和 `configs/` 传到 mon01：

```powershell
scp -r ansible configs ops@192.168.100.41:~/opslab/
```

## 2. 目录与职责

```text
ansible/
├── ansible.cfg
├── inventory.ini
├── deploy.yml                  # 主 Playbook：common(全节点) + nginx(lb)
├── check.yml                   # 只读健康检查：按组检查关键服务 systemctl is-active
└── roles/
    ├── common/
    │   ├── tasks/main.yml      # 时区、chronyd、firewalld、node_exporter、Promtail 模板+drop-in
    │   └── handlers/main.yml   # restart promtail（daemon_reload）
    └── nginx/
        ├── tasks/main.yml      # 安装 nginx、模板下发 opslab.conf、restorecon、seboolean、启动
        └── handlers/main.yml   # reload nginx
configs/nginx/opslab.conf.j2    # 后端 IP 从 inventory 的 app 组动态渲染
configs/promtail/promtail.yml.j2
configs/promtail/promtail.service.override.conf
```

**模板示例**（`opslab.conf.j2`，后端地址来自 inventory，不再写死）：

```nginx
upstream app_upstream {
{% for h in groups['app'] %}
    server {{ hostvars[h].ansible_host }}:8080;
{% endfor %}
}
```

## 3. 执行与结果

```bash
cd ~/opslab/ansible
ansible all -m ping                 # 7 台全部 SUCCESS pong
ansible-playbook check.yml          # 只读检查：7 台 ok=2 changed=0 failed=0
ansible-playbook deploy.yml         # 下发基线 + Nginx 配置
```

**真实执行过程**：
1. 第一次 `deploy.yml`：Promtail 配置 7 台 changed、Nginx 配置 lb01/lb02 changed；执行 `ansible.posix.seboolean` 失败——目标机缺少 `python3-libselinux`；
2. 在 `roles/nginx/tasks/main.yml` 加入 `python3-libselinux` 后，又提示缺 `python3-libsemanage`；
3. 把两个包一起加入角色任务后，`deploy.yml` 成功（lb01/lb02 `failed=0`，其余节点 `changed=0`）；
4. 再跑一次 `deploy.yml`：**7 台全部 `changed=0 failed=0`**，证明 Playbook 幂等；
5. `ansible lb -b -m service -a "name=nginx state=reloaded"` 重载后，`http://192.168.100.11`、`.12`、VIP `.100` 均返回 200；`/etc/nginx/conf.d/opslab.conf` SELinux 上下文仍为 `httpd_config_t`；`check.yml` 再次全部 `ok`。

**截图**：`docs/images/p4-ansible-playbook.png`（终端运行 `ansible-playbook check.yml` 或 `deploy.yml` 的 PLAY RECAP 全绿）。

---

# Phase 4 验收与收尾

- 截图打卡：`p4-grafana-loki-logs.png`、`p4-ansible-playbook.png`（可选补备份目录截图）；
- 更新 `docs/phase4-部署记录.md`、`docs/截图清单.md`、`README.md`；
- 7 台节点拍快照 **`v0.5-p4-ops`**；
- 下一阶段 Phase 5：安全加固（SSH/firewalld/审计）+ CI/CD（Jenkins 部署巡检平台到 app01/app02）。
