# Phase 4 部署与验证记录（日志集中 + 备份 + Ansible）

> 记录 Phase 4 真实验证证据。教程步骤见 [`05-日志备份与Ansible.md`](./05-日志备份与Ansible.md)。

---

## P4-A. Loki + Promtail 日志集中（2027-01-02 完成）

**组件与版本**：

| 主机 | 组件 | 版本 | 端口 |
| --- | --- | --- | --- |
| mon01 | Loki | 2.9.17（rpm.grafana.com RPM） | 3100 |
| mon01 + 6 台业务节点 | Promtail | 2.9.17 | 9080（本地） |
| mon01 | Grafana 数据源 | Loki（uid `loki`，`http://127.0.0.1:3100`） | 3000 |

**配置**：
- Loki：`/etc/loki/config.yml`（仓库 `configs/loki/config.yml`），数据目录 `/var/lib/loki`，关闭 analytics；
- Promtail：`/etc/promtail/config.yml`（模板 `configs/promtail/promtail.yml.j2`），采集 `system`（/var/log/messages）、`nginx`（access/error）、`tomcat`（catalina.*.log + localhost_access_log.*.txt）、`mysql`（/var/log/mysql/mysqld.log）；以 root 运行（systemd drop-in，读取 600/750 日志）；
- mon01 firewalld rich rule：仅 `192.168.100.0/24` 可访问 3100。

**验证结果**：
- 7 台节点 Promtail 全部 `active`，且都能访问 `http://192.168.100.41:3100/ready`（200）；
- Loki 标签：`host` = 7 台节点全部出现；`job` = `mysql`、`nginx`、`system`、`tomcat`；
- 查询 `{job="nginx"}` 返回 lb01 访问日志（`GET / HTTP/1.1 200`）；
- 查询 `{job="tomcat"}` 返回 app01/app02 的 catalina 与 access 日志；
- 查询 `{job="mysql"}` 返回 db01 的 mysqld 日志；
- Grafana 通过 Loki 数据源代理查询 `labels` 成功，`query_range` 能查到 nginx 日志。

**踩坑记录**：
1. **EPEL 无 loki/promtail** → 用 Grafana 官方仓库 RPM；虚拟机直连该源仅 ~15KB/s，改在 Windows 下载后 scp 分发。
2. **Tomcat 没有 catalina.out** → systemd 用 `catalina.sh run` 时日志写 `catalina.YYYY-MM-DD.log` 与 `localhost_access_log.*.txt`，Promtail 路径要按日期通配。
3. **Promtail 读不到日志**（`open /var/log/messages: permission denied`）→ 日志文件 600 root / 目录 750，用 systemd drop-in 改为 root 运行。
4. **Grafana 查 Loki 502**：`dial tcp 127.0.0.1:3100: connect: permission denied` → SELinux 的 `grafana_t` 只允许连 `http_port_t` 类型端口；执行 `sudo semanage port -a -t http_port_t -p tcp 3100` 并重启 Loki 后恢复。

![Grafana Explore 查询 Loki 日志](images/p4-grafana-loki-logs.png)

**踩坑补充**：在 Grafana 10.2 Explore 里用 URL 带入查询时，界面默认是 Builder 模式，会把 `{job="nginx"}` 误解析成 `filename=/var/log/nginx/access.log` + `Line contains "{job=\"nginx\"}"`，导致查不到日志；切换到右上角 **Code** 模式后直接输入 `{job="nginx"}` 即正常（Loki 返回 lb01/lb02 两个流）。

---

## P4-B. MySQL 自动备份与恢复演练（2027-01-02 完成）

**部署**：
- 脚本：`/usr/local/bin/opslab-backup-mysql.sh`（仓库 `scripts/backup-mysql.sh`），root 运行，`umask 077`；
- 凭据：`/root/.opslab-backup.cnf`（600，`[client]` 段，避免密码进入命令行）；
- 定时：`opslab-backup.timer`（`OnCalendar=*-*-* 02:00:00`，`Persistent=true`）→ `opslab-backup.service`（oneshot）；
- 免密：db01 root 的 ed25519 公钥写入 db02 `/home/ops/.ssh/authorized_keys`；db02 `/data/backup/mysql` 归 ops 所有；
- 流程：`mysqldump --single-transaction --routines --triggers --events opslab | gzip -9` → `gzip -t` + `.sha256` → `scp` 到 db02 → 远端 `chmod 600` → 本地/远端清理 7 天前备份。

**验证结果**：

| 检查项 | 结果 |
| --- | --- |
| timer 下次执行 | `Sat 2027-01-02 02:00:00 CST`（`systemctl list-timers`） |
| 手动触发 `opslab-backup.service` | 成功，日志显示备份与同步完成 |
| db01 本地文件 | `opslab-20270102-002711.sql.gz` 4.8K，权限 `600 root` + `.sha256` |
| db02 远端文件 | 同名文件 4.8K，权限 `600 ops`；`sha256sum -c` 结果 **OK** |
| 恢复演练 | `sudo zcat 最新备份 \| mysql opslab_restore_test` 成功：表 10、主机 6、巡检任务 3、巡检记录 9、告警 3；演练后已删除临时库 |

**踩坑记录**：
- ops 用户读 600 root 备份文件报 `Permission denied`，恢复时用 `sudo zcat`；
- db01 的 ops 用户没有 db02 host key，手工用 ops 检查会 `Host key verification failed`，备份脚本以 root 运行并带 `StrictHostKeyChecking=no` 正常同步。

---

## P4-C. Ansible 自动化（2027-01-02 完成）

**部署**：
- mon01 安装 `ansible`（EPEL 7.7.0，ansible-core 2.14.18）；
- mon01 ops 生成 ed25519 密钥，公钥分发到 7 台节点 `~/.ssh/authorized_keys`；
- `~/opslab/ansible` + `~/opslab/configs`（来自仓库），inventory 4 组：lb/lb/app/db/mon；
- `roles/common`：时区 Asia/Shanghai、chronyd、firewalld、node_exporter 安装/启动、Promtail 模板下发 + drop-in + 启动；
- `roles/nginx`：安装 nginx、模板下发 `opslab.conf`（后端 IP 由 `groups['app']` 动态渲染）、restorecon、SELinux `httpd_can_network_connect`、启动；
- `check.yml`：按组 `systemctl is-active` 检查关键服务（只读，`changed_when: false`）。

**验证结果**：

| 操作 | 结果 |
| --- | --- |
| `ansible all -m ping` | 7 台全部 SUCCESS `pong` |
| `ansible-playbook check.yml` | 7 台 `ok=2 changed=0 failed=0` |
| 第一次 `deploy.yml` | Promtail 7 台 changed、Nginx lb01/lb02 changed；seboolean 因缺 `python3-libselinux` 失败 |
| 补充依赖后 `deploy.yml` | 补 `python3-libselinux` 后又缺 `python3-libsemanage`，两个包加入角色后成功：lb01/lb02 `ok=18 changed=1 failed=0`，其余 `changed=0` |
| 幂等性验证（再跑一次 `deploy.yml`） | **7 台全部 `changed=0 failed=0`** |
| 下发后业务验证 | `http://192.168.100.11` / `.12` / VIP `.100` 均 200；`/etc/nginx/conf.d/opslab.conf` 上下文 `httpd_config_t`；`check.yml` 再跑全部 ok |

**踩坑记录**：
- `ansible.posix.seboolean` 依赖目标机 Python 库：Rocky 9 minimal 需安装 `python3-libselinux` 和 `python3-libsemanage`（已加入 nginx 角色任务，后续新节点自动安装）；
- 模板下发后用 `restorecon` 修正 SELinux 上下文，避免出现 Phase 1 那种 `user_tmp_t` 导致 Nginx 读不到配置的问题。

![Ansible check.yml PLAY RECAP 全绿](images/p4-ansible-playbook.png)

---

## Phase 4 结论

日志集中（Loki + Promtail + Grafana）、MySQL 自动备份与恢复演练、Ansible 配置管理与健康检查全部完成并验证，两张展示截图已归档；待拍 `v0.5-p4-ops` 快照后进入 Phase 5（安全加固 + Jenkins CI/CD）。
