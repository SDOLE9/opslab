# 06 - 安全加固与 Jenkins CI/CD（Phase 5）

> 本阶段两个目标：
> 1. **P5-A/P5-B**：把自研巡检平台从「本机 Flask 开发模式」升级为「Gunicorn + systemd 双节点生产部署」，并做安全基线加固；
> 2. **P5-C**：在 app02 上跑 Jenkins，实现「推代码 → 自动构建 → 双机发布 → 健康检查 → 失败自动回滚」的完整 CI/CD。

---

## 一、P5-A 平台双节点部署

### 架构

```text
浏览器 http://192.168.100.100:8081/login
   → lb01/lb02 Nginx :8081（upstream 轮询，max_fails=2 fail_timeout=10s）
   → app01:5000 / app02:5000（Gunicorn，2 worker，systemd 管理）
   → db01 MySQL（主库写）

定时巡检调度器：只允许一个进程运行
  - 进程内：/tmp/opslab-scheduler.lock 文件锁（flock，防 app01 上 2 个 worker 重复）
  - 跨节点：OPSLAB_START_SCHEDULER 环境变量（app01=1、app02=0，主备式；
            生产环境可升级为 MySQL GET_LOCK / Redis 锁做自动接管）
```

### 落地步骤（手动首次发布 v1.0，之后全部走 Jenkins）

1. **服务用户与密钥**：app01/app02 创建 `opslab` 系统用户（`/sbin/nologin`），生成 ed25519 密钥，
   公钥分发到 6 台业务节点的 `ops` 用户 `authorized_keys`（collector.py 用它 SSH 采集）。
2. **依赖**：`dnf install -y git python3-pip`；`python3 -m venv /opt/opslab/venv`；
   `pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`（Flask 3.1 / Gunicorn 23 / paramiko / APScheduler / PyMySQL）。
3. **发布目录结构**（app01/app02 相同）：
   ```text
   /opt/opslab/
   ├── venv/                     # 运行虚拟环境（不动）
   ├── inspector.env             # 环境变量（600，root:root）——SECRET_KEY/DATABASE_URL/钉钉/OPSLAB_START_SCHEDULER
   ├── releases/v1.0/inspector/  # 版本源码
   ├── releases/3/  releases/4/ ...   # Jenkins 构建版本
   └── current -> releases/4     # systemd 指向的软链（发布即切软链）
   ```
4. **systemd**：`configs/systemd/opslab-inspector.service`
   `ExecStart=/opt/opslab/venv/bin/gunicorn -w 2 -b 0.0.0.0:5000 ...`（EnvironmentFile=inspector.env）。
5. **Nginx 入口**：`configs/nginx/inspector.conf.j2` 渲染到 lb01/lb02 的 `/etc/nginx/conf.d/inspector.conf`（listen 8081）。
6. **防火墙**：app01/app02 放行内网 5000；lb01/lb02 放行内网 8081。

### 踩坑记录（P5-A）

| # | 现象 | 原因 | 解决 |
| --- | --- | --- | --- |
| 1 | Gunicorn worker 起不来：`TypeError: unsupported operand type(s) for \|` | 服务器 Python 3.9 不支持 `str \| None` 注解（3.10+），注解在 import 时被求值 | auth.py 加 `from __future__ import annotations`（注解变字符串延迟求值） |
| 2 | lb01/lb02 nginx 起不来：`bind() 0.0.0.0:8081 failed (13: Permission denied)` | SELinux 里 8081 已被分配为 `transproxy_port_t`（squid 透明代理），httpd_t 不能绑定 | `semanage port -m -t http_port_t -p tcp 8081`（**-m 修改**而非 -a 新增） |
| 3 | lb 反代 502 | Gunicorn 绑了 `127.0.0.1:5000`，跨机请求进不来 | 改绑 `0.0.0.0:5000`，防火墙限制只放行 192.168.100.0/24 |
| 4 | 公钥分发「假成功」 | 双引号 SSH 命令里 `$key` 被外层展开，`grep -qF ""` 恒为真 | 公钥先写文件 scp 过去，heredoc（<<'EOS'）里逐行 grep 追加 |

### 验证

- `curl http://192.168.100.100:8081/login` → 200（走 VIP）；连续请求 lb 日志确认两台轮询。
- `POST /login`（admin）→ 302 → `GET /` → 200。
- app01 journal 出现「调度器文件锁被其他进程/节点持有」×1（另一个 worker 未抢到锁）→ 调度器单实例成立。

---

## 二、P5-B 安全加固（Ansible 统一下发，7 台幂等）

`ansible/roles/common/tasks/main.yml` 新增任务块，跑 `deploy.yml` 全部生效：

| 项目 | 配置 | 说明 |
| --- | --- | --- |
| SSH 禁 root 登录 | `PermitRootLogin no` | 统一走 ops 用户 + 密钥；`sshd -t -f` 校验后再 restart |
| SSH 认证尝试限制 | `MaxAuthTries 4`、`LoginGraceTime 30` | 减缓爆破（sshd_config.d include 优先级更高，实际生效 3，更严格） |
| fail2ban 防爆破 | `/etc/fail2ban/jail.d/sshd.local`：10 分钟内失败 5 次 → 封 10 分钟 | `backend=systemd`（Rocky 9 无 auth.log，读 journal） |
| MySQL 应用账号最小化 | `opslab@192.168.100.%` 仅 `opslab` 库 ALL | `USAGE ON *.*`（无全局权限），网段白名单 |
| 敏感文件权限 | `inspector.env` 600、备份文件 600、私钥 600 | 此前各阶段已做，本阶段核对 |
| 管理界面默认凭据 | Grafana/Jenkins admin 均 `OpsLab@2026`（非出厂弱口令） | Jenkins 由 init.groovy 自动创建，匿名只读已关闭 |

**验证**：`sudo sshd -T | grep -E 'permitrootlogin|maxauthtries|logingracetime'`；
`sudo fail2ban-client status sshd`；7 台 `ops` 连接正常；deploy.yml 复查 `changed=0`（幂等）。

---

## 三、P5-C Jenkins CI/CD（app02，war 方式）

### 组件

| 组件 | 位置 | 说明 |
| --- | --- | --- |
| jenkins.war 2.580.3 | `/opt/jenkins/jenkins.war` | TUNA 镜像下载 |
| Java | `/usr/lib/jvm/jre-21/bin/java` | Jenkins 2.580 要求 Java 21+；系统默认 Java 17 保留给 Tomcat |
| systemd | `configs/systemd/jenkins.service` | `runSetupWizard=false` 跳过向导；8082 端口 |
| 自动初始化 | `/opt/jenkins/init.groovy.d/{security,job}.groovy` | 自动建 admin 用户（关匿名）+ freestyle 作业 `opslab-deploy` |
| Git 镜像 | `/srv/git/opslab.git`（bare，main） | Windows `git push ci main` 推送，Jenkins 从它 clone（不依赖 GitHub 网络） |
| 构建脚本 | `/opt/jenkins/scripts/jenkins-ci-build.sh` | Stage1 clone → Stage2 ast.parse 语法检查 → Stage3 调 deploy-inspector.sh |

### 流水线（freestyle job `opslab-deploy`）

```text
git clone /srv/git/opslab.git（记录提交号）
  → venv Python 3.9 对 inspector/**/*.py 做 ast.parse 语法检查
  → deploy-inspector.sh <BUILD_NUMBER>：
       打包 tar（排除 .env/__pycache__）→ scp 到 app01/app02
       → 解压 /opt/opslab/releases/<N>/inspector
       → 切 current 软链 → systemctl restart opslab-inspector
       → 两台 GET /login 必须 200
       → 任一失败：自动切回上一个 release 并重启（回滚）
```

### 踩坑记录（P5-C）

| # | 现象 | 原因 | 解决 |
| --- | --- | --- | --- |
| 1 | Jenkins 反复重启：`older than the minimum required version (Java 21)` | 2.580 不支持 Java 17 | 装 `java-21-openjdk-headless`，单元里用 `/usr/lib/jvm/jre-21/bin/java` 绝对路径（不影响 Tomcat 的系统默认 Java） |
| 2 | `Fontconfig head is null` 启动崩溃 | Java 21 headless 缺字体 | `dnf install -y fontconfig dejavu-sans-fonts` |
| 3 | 构建 1 失败：`dubious ownership` | bare 仓库属主 ops，jenkins clone 被拒 | `sudo -u jenkins git config --global --add safe.directory /srv/git/opslab.git` |
| 4 | 构建触发 403 | 新版 Jenkins crumb 绑定会话 | 同一 cookie jar：先 GET /login 建 session，再取 crumb 并携带 POST |
| 5 | 构建 2 失败：找不到 `scripts/deploy-inspector.sh` | Phase 5 新文件**忘了 git commit**，bare 仓库里没有 | 提交 `8d9901f` 后构建成功——真实体验了「CI 构建的就是仓库内容」 |
| 6 | 构建 3 失败：scp `Permission denied` | Jenkins（app02）分发目标含本机，scp 源/目标同名且属主不同 | 目标改 `/tmp/opslab-inspector-<N>.tgz`（与本地 .tar.gz 区分） |

### 实测记录

- **构建 #4（正常发布）**：clone `7fdc871` → 语法检查通过 → 分发两台 → 切 releases/4 → 两台 /login 200 → **SUCCESS**（约 20 秒）。
- **构建 #5（回滚演练）**：故意提交坏版本（app.py import 不存在模块）→ 部署切换成功但两台健康检查 000 →
  自动回滚 releases/4 → 回滚后两台 200 → **FAILURE（预期行为）**；随后 revert 坏提交（fc34c48）。

---

## 四、常用命令

```bash
# Jenkins Web：浏览器打开 http://192.168.100.22:8082（admin / OpsLab@2026）
# 手动触发构建（Windows）
python -c "..." # 或直接在 Web 上点 Build Now
# ssh 到 app02 看 CLI
ssh ops@192.168.100.22
sudo journalctl -u jenkins -f                    # Jenkins 日志
sudo -u jenkins cat /opt/jenkins/jobs/opslab-deploy/builds/4/log  # 构建日志

# 平台双节点
for ip in 21 22; do ssh ops@192.168.100.$ip "systemctl is-active opslab-inspector"; done
curl -s -o /dev/null -w '%{http_code}\n' http://192.168.100.100:8081/login

# 发布/回滚（手动兜底）
ssh ops@192.168.100.22 "sudo ln -sfn /opt/opslab/releases/<N> /opt/opslab/current && sudo systemctl restart opslab-inspector"

# 安全基线核查
ssh ops@192.168.100.11 "sudo sshd -T | grep -E 'permitrootlogin|maxauthtries'; sudo fail2ban-client status sshd"
```

## 五、快照

Phase 5 完成后拍：**`v0.6-p5-cicd`**（7 台全部在线）。
