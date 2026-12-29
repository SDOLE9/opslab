# Phase 0 复盘：环境规划与基线

> 完成时间：2026-12-20
> 结果：7 台 Rocky Linux 9 虚拟机（lb01/lb02/app01/app02/db01/db02/mon01）+ 1 台模板机 template，全部互通、免密、时间同步、时区正确。

---

## 1. 做了什么（成果清单）

- VMware Workstation + VMnet8 NAT 网段 `192.168.100.0/24`，网关 `.2`
- 模板机 template（`.10`）一次配置，克隆出 7 台
- 基线脚本 `scripts/init-node.sh`：主机名、`/etc/hosts`、时区、chrony、ops 账号、SSH 加固、firewalld
- 验证通过：7 台互 ping、SSH 免密、`chronyc` 同步、`Asia/Shanghai`
- 快照：每台 `v0.1-baseline`

## 2. 学到的知识点

### 2.1 虚拟化与网络
- VMware 的 NAT 模式：虚拟机通过宿主机上网，不直接暴露到局域网；VMnet8 是宿主机上的虚拟网卡
- 子网 / 网关 / DNS 三个概念在虚拟机里怎么落：子网 `192.168.100.0/24`、网关 `.2`、DNS `223.5.5.5`
- 静态 IP 由 NetworkManager 管理，命令是 `nmcli`（不是改 `/etc/sysconfig/network-scripts`，RHEL 9 已弃用 ifcfg）
- 网卡名由 VMware 虚拟硬件决定，本次是 `ens160`

### 2.2 Linux 系统基线
| 操作 | 命令 | 要点 |
| --- | --- | --- |
| 主机名 | `hostnamectl set-hostname` | 立即生效，同时写 `/etc/hostname` |
| 本地解析 | `/etc/hosts` | 7 台互相写进去，不依赖 DNS |
| 时区 | `timedatectl set-timezone Asia/Shanghai` | 用 `timedatectl` 看同步状态 |
| 时间同步 | chrony + `ntp.aliyun.com` | `chronyc tracking` 看 `Leap status`，`chronyc sources` 看源是否带 `^*` |
| 用户与 sudo | `useradd`、`usermod -aG wheel`、`/etc/sudoers.d/ops` | 免密 sudo 写在 `sudoers.d` 里，不要改 `/etc/sudoers` 主文件 |
| SSH 密钥 | `ssh-keygen -t ed25519`、`authorized_keys` | `.ssh` 700、`authorized_keys` 600，权限宽了 sshd 会拒绝 |
| SSH 加固 | `sshd_config.d/99-opslab.conf` | `PermitRootLogin no`、`PasswordAuthentication no`、`AllowUsers ops`、`sshd -t` 校验后再 reload |
| 防火墙 | `firewall-cmd --permanent` + `--reload` | 不加 `--permanent` 重启就丢 |
| SELinux | `getenforce` | 保持 Enforcing，不关闭 |

### 2.3 克隆与模板
- **模板机思路**：配置一次、验证一次，克隆出来全部一致，避免每台手敲
- **克隆后必须做的三件事**：
  1. 重置 `machine-id`：`rm -f /etc/machine-id && systemd-machine-id-setup`
  2. 重置 SSH host key：`rm -f /etc/ssh/ssh_host_* && ssh-keygen -A`
  3. 改 IP 和主机名
- **为什么要重置**：systemd 用 machine-id 标识主机，克隆后相同会导致日志、DHCP、监控识别混乱；SSH host key 相同则客户端会误判"同一台机器"，出现 host key 警告
- **快照**：每个阶段结束拍一个，命名 `v<阶段>-<简称>`，做坏了能回滚

## 3. 踩过的坑（排障记录）

| 现象 | 原因 | 解决 | 以后怎么避免 |
| --- | --- | --- | --- |
| 终端出现 `>` 且命令没执行 | 粘贴时把代码块的 ` ``` ` 也带进去了，被当成命令替换 | `Ctrl+C` 取消，一行行敲 | 只复制代码内容，不复制围栏行 |
| `sudo: a terminal is required` | `ssh ops@host "sudo ..."` 没分配终端，sudo 要交互输密码 | `ssh -t` | 远程执行 sudo 加 `-t` |
| `hostname`、`nmcli` 全都没输出 | 控制台会话的 stdout 被重定向了（stderr 还能显示） | `exec >/dev/tty` 或重新登录 | 粘贴命令注意别带 `>`；异常先 `echo hello` 验证 |
| 恢复快照时提示"需要图形功能" | 快照开了 3D 加速，当前主机提供不了 | 点「继续」即可（服务器无图形界面） | 虚拟机设置里关掉「加速 3D 图形」 |
| PowerShell 里跑 `for ... do ... done` 报一堆红字 | PowerShell 不是 bash | 先 `ssh` 进 Linux 再跑 | bash 语法只在 Linux 里执行 |
| VMware 控制台 Ctrl+V 没反应 | 控制台没有系统剪贴板，菜单「编辑 → 粘贴」是模拟键盘输入 | 用菜单粘贴，或直接 SSH 操作 | 网络通了就用 SSH |
| 克隆机 IP 冲突 | 多台克隆机同时开着、都还是 `.10` | 一次只开一台改 | 改好一台再开下一台 |
| Caps Lock 开着 | 键盘大写锁 | 关掉 | Linux 命令区分大小写 |

## 4. 红线（以后一直要注意）

1. **先配密钥再禁密码**：`init-node.sh` 已做检测（没有公钥时不禁用密码登录），手动改 sshd 配置前也要确认 `authorized_keys` 非空
2. **一次只开一台克隆机**（都还是 `.10` 时）
3. **不要把模板快照恢复到克隆机**：会变回 template / `.10`
4. **关机用 `shutdown -h now`**，不要直接关 VMware 窗口
5. **私钥不进 Git、不发人**；公钥可以随便贴
6. root 的 SSH 登录禁了，但**本地控制台仍能用 root 密码登录**（救援通道）
7. 快照会占磁盘，定期清理旧快照

## 5. 面试怎么讲（30 秒版本）

> "我用 VMware 搭了一套 7 节点的 Rocky Linux 9 实验环境：NAT 网段 192.168.100.0/24，先做一台模板机，用脚本统一初始化主机名、hosts、chrony、ops 账号、SSH 密钥登录并禁用 root 和密码登录、firewalld，再克隆 7 台并逐台重置 machine-id、SSH host key、静态 IP。中间踩过克隆机 machine-id 冲突、SELinux 和权限导致的坑。"

**可能被追问**：
- 为什么克隆后要重置 machine-id？→ systemd 用它标识主机，重复会导致日志/DHCP/监控混淆
- 为什么禁 root 登录？→ 减少暴力破解面，强制用可审计的 ops 账号
- `authorized_keys` 权限为什么必须 600？→ sshd 的 StrictModes 会检查，组/其他用户可写就拒绝登录
- `sshd -t` 干嘛的？→ 语法校验，避免改坏配置把自己锁在外面
- chrony 和 ntpd 区别？→ 收敛更快，适合虚拟化环境
- 快照和备份的区别？→ 快照是同一块磁盘的时间点，磁盘坏了快照也没了，不能当备份

## 6. 自测（能答上来就算过）

1. 克隆虚拟机后必须重置哪两样东西？为什么？
通常必须重置网络配置（IP/MAC）和系统唯一标识（Machine ID / SSH Host Key）：

IP 地址（及网卡 MAC 地址）

原因：克隆机若保留原静态 IP，会导致局域网 IP 冲突，网络时通时断；MAC 地址冲突也会导致交换机/ARP 表混乱（VMware/KVM 等虚拟化平台通常在克隆时自动生成新 MAC，但需确认）。

系统唯一标识：machine-id 和 SSH Host Key

原因：

/etc/machine-id 相同会导致 systemd、DHCP 客户端、日志系统等认为两台机器是同一台，引发服务异常或 DHCP 租约冲突。

/etc/ssh/ssh_host_* 相同会导致客户端连接新机器时触发中间人攻击告警（REMOTE HOST IDENTIFICATION HAS CHANGED），且存在安全风险。

重置方式：清空 /etc/machine-id 后执行 systemd-machine-id-setup（或 truncate -s 0 /etc/machine-id 并重启）；删除旧的 /etc/ssh/ssh_host_* 后重启 sshd 重新生成（或 ssh-keygen -A）。

2. `authorized_keys` 为什么是 600、`.ssh` 是 700？ 
权限原因：

.ssh 目录设为 700 (drwx------)：仅属主可读、写、进入。防止其他用户浏览、替换或删除里面的密钥文件。

authorized_keys 设为 600 (-rw-------)：仅属主可读写。虽然公钥本身不是秘密，但如果同组或其他用户可写，就能篡改该文件把自己的公钥加进去实现越权登录。

此外，OpenSSH 默认开启了 StrictModes yes，如果权限过宽（组或其他用户有写权限），sshd 会直接拒绝公钥认证。

machine-id：

位于 /etc/machine-id（以及 /var/lib/dbus/machine-id），是系统安装时生成的 32 位十六进制唯一标识，供 systemd、D-Bus、应用软件标识本机身份。

SSH host key：

位于 /etc/ssh/ssh_host_rsa_key、ssh_host_ed25519_key 等，是 SSH 服务端的私钥/公钥对，用于向客户端证明“我是这台服务器”，防止中间人劫持。克隆后必须重新生成，否则两台机器身份相同。

3. 把 sshd 配置放在 `/etc/ssh/sshd_config.d/` 比直接改 `sshd_config` 好在哪？
模块化与易维护：不同用途的配置（如安全加固、特定用户限制、云初始化 cloud-init 配置）可以拆分成独立 .conf 文件，清晰直观。

升级不冲突：系统包管理器更新 openssh-server 时，可能会覆盖或合并主配置文件 /etc/ssh/sshd_config；而 .d/ 目录下的自定义片段不会受包升级影响。

配置管理友好：Ansible/Puppet 等自动化工具只需下发独立文件，开启/关闭某项策略只需删除或重命名对应文件。

注意：主配置中的 Include /etc/ssh/sshd_config.d/*.conf 通常在文件开头；OpenSSH 遵循首次匹配生效（First-match wins）原则，所以 .d/ 里文件的命名顺序和优先级要设计好。

4. `firewall-cmd` 不加 `--permanent` 会怎样？
不加 --permanent 时，规则只写入运行时配置（runtime），立即生效，但重启 firewalld 服务或系统重启后会丢失。

加上 --permanent 时，规则写入永久配置文件，但不会立即生效，需要执行 firewall-cmd --reload 重载后生效（重载会断开现有连接状态）。

生产常用做法：同时执行加 --permanent 和不加 --permanent，或者加 --permanent 后 --reload。

5. `nmcli con mod` 和 `nmcli con up` 分别做什么？
nmcli con mod <连接名> ...（modify）：

修改 NetworkManager 连接配置文件（如修改 IP、网关、DNS、method 等），只写入磁盘配置，不会立即应用到当前活动网卡。

nmcli con up <连接名>（up）：

激活/重新应用该连接配置，使配置立即生效（在活动连接上重新拉起该 profile）。

典型组合：
nmcli con mod eth0 ipv4.addresses 192.168.1.10/24 ipv4.gateway 192.168.1.1
nmcli con up eth0

6. 快照和备份的区别？ 
快照（Snapshot）：

是同一块存储/磁盘（或同一存储池）在某个时间点的状态记录（多基于写时复制 CoW）。

用于快速回滚（如升级前、变更前、测试环境）。

不能当备份：如果原磁盘/存储阵列损坏、文件系统崩溃、勒索病毒加密或误删虚拟机，快照和原盘一起丢失；且快照通常依赖原卷，长期保留会拖慢性能并占用同一存储空间。

备份（Backup）：

是独立介质/异地保存的数据副本（如备份到另一台服务器、对象存储、磁带、离线硬盘）。

用于灾难恢复（磁盘损坏、机房故障、误删、勒索攻击）。

强调独立性和可恢复性，需要定期做恢复演练。

7. 为什么 ops 要加入 wheel 组，还要在 `sudoers.d` 里单独写一行？
加入 wheel 组：

在 RHEL/CentOS/Rocky 等发行版中，/etc/sudoers 默认有 %wheel ALL=(ALL) ALL，加入 wheel 表示该组用户具备使用 sudo 的资格。

还要在 /etc/sudoers.d/ 单独写一行：

用于精细化权限控制/覆盖默认策略：比如只允许 ops 组免密执行特定命令、限制可切换用户、限制来源主机，或定义更严格的审计策略。

不直接改 /etc/sudoers 主文件，而是放 /etc/sudoers.d/ops，可以避免主文件被包更新覆盖，也便于模块化管理（注意文件权限需为 0440，属主 root）。

若默认 wheel 规则被注释或要求最小权限，单独写一行能明确声明 ops 组的具体 sudo 权限。

8. SELinux 开着时 Nginx 反代连不上后端，第一步查什么？
第一步查 SELinux 审计日志/拒绝记录，确认是否是 SELinux 拦截了网络连接：

查 AVC 拒绝日志：

bash
ausearch -m avc -ts recent
# 或
grep denied /var/log/audit/audit.log | tail -n 20
# 或
journalctl -t audit | grep denied
查 Nginx 是否允许发起网络连接布尔值：

bash
getsebool -a | grep httpd_can_network_connect
默认通常是 off。SELinux 默认不允许 httpd_t 域主动向外发起 TCP 连接，导致 Nginx 反代报 Permission denied / 502 Bad Gateway。

解决（确认后）：

bash
setsebool -P httpd_can_network_connect on
（若后端是非标准端口，还需 semanage port 检查端口标签；但反代连不上后端最常见第一步就是查 httpd_can_network_connect 布尔值和 AVC 日志。）