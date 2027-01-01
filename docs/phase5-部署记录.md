# Phase 5 部署记录（安全加固 + Jenkins CI/CD）

> 时间：2027-01-02 凌晨
> 前置：Phase 4 快照 `v0.5-p4-ops` 已拍。

## P5-A 巡检平台双节点生产部署

| 步骤 | 结果 |
| --- | --- |
| app01/app02 创建 `opslab` 服务用户 + ed25519 密钥 | ✅ 公钥分发 6 台业务节点 ops 用户 |
| venv + 依赖（清华 PyPI 镜像） | ✅ Flask 3.1.3 / Gunicorn 23.0.0 / paramiko 3.5.1 / APScheduler 3.11.4 / PyMySQL 1.2.4 |
| 首次发布 v1.0（tar → releases/v1.0 → current 软链） | ✅ 两台 `/login` 200 |
| systemd（Gunicorn 2 worker，0.0.0.0:5000，EnvironmentFile） | ✅ active，文件锁保证调度器单实例（app01 有调度器，app02 不启用） |
| lb01/lb02 Nginx 8081 反代 + firewalld + SELinux | ✅ VIP `http://192.168.100.100:8081/login` 200，两台轮询 |
| 平台功能验证（登录 admin → 仪表盘） | ✅ POST /login 302 → GET / 200 |

**踩坑**：Python 3.9 不支持 `str|None` 注解（加 `from __future__ import annotations`）；
8081 被 SELinux 占为 `transproxy_port_t`（`semanage port -m` 改为 http_port_t）；
Gunicorn 绑 127.0.0.1 导致 502（改 0.0.0.0:5000 + 防火墙限内网）；
SSH 公钥分发变量展开 bug（改文件传输 + heredoc）。

## P5-B 安全加固（Ansible 7 台幂等）

| 项目 | 状态 |
| --- | --- |
| `PermitRootLogin no` / `LoginGraceTime 30` / `MaxAuthTries` | ✅ sshd -T 验证生效 |
| fail2ban sshd jail（5 次/10 分钟 → 封 10 分钟，systemd backend） | ✅ 7 台运行 |
| MySQL opslab 账号网段白名单 + 单库权限 | ✅（此前已配置，核对通过） |
| deploy.yml 幂等复查 | ✅ 7 台 changed=0 |

## P5-C Jenkins CI/CD（app02:8082）

| 步骤 | 结果 |
| --- | --- |
| jenkins.war 2.580.3（TUNA）+ JRE 21 + fontconfig | ✅ active，`/login` 200 |
| init.groovy.d 自动初始化（admin 用户 + opslab-deploy 作业 + 关匿名） | ✅ 日志确认「已创建作业/用户」 |
| `/srv/git/opslab.git` bare 镜像（Windows `git push ci main`） | ✅ |
| jenkins 用户 SSH 密钥 → ops@21/22 | ✅ |
| 构建 #4 正常发布 | ✅ clone→检查→分发→切换→健康检查 200，SUCCESS |
| 构建 #5 回滚演练 | ✅ 坏版本部署 → 健康检查 000 → 自动回滚 releases/4 → 两台恢复 200 |

**踩坑**：Jenkins 2.580 需 Java 21（装 java-21-openjdk-headless，单元用绝对路径不影响 Tomcat）；
Fontconfig 崩溃（装 fontconfig/dejavu）；safe.directory；crumb 需配 session cookie；
新文件忘提交导致构建失败；scp 本机源/目标同名冲突。

**归档截图**：

| 截图 | 内容 |
| --- | --- |
| `p5-jenkins-dashboard.png` | 作业总览：Last Success #4 / Last Failure #5（回滚演练）同框 |
| `p5-jenkins-build-success.png` | 构建 #4 Console Output：clone 7fdc871 → 语法检查 → 分发两台 → 切 releases/4 → 两台 200 → Finished: SUCCESS |
| `p5-platform-vip.png` | 走 VIP 8081 的平台仪表盘：6 台在线 100%、今日定时巡检 14 次（生产调度器运行证据）、活跃告警 0 |

**待补**：`p5-jenkins-rollback.png`（构建 #5 Console Output 的回滚段，可选，不阻塞进 Phase 6）。

**快照**：`v0.6-p5-cicd`（7 台在线）——已拍 ✅（2027-01-02 01:55）。

## 结论

平台从「Windows 本机 Flask」升级为「双节点 Gunicorn 生产部署 + CI/CD 自动发布/回滚」，
安全基线由 Ansible 统一管理。待拍快照 `v0.6-p5-cicd` 后进入 Phase 6（故障演练合集 / README 展示 / 简历 / 脱敏转 Public）。
