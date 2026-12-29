#!/usr/bin/env bash
# ============================================================
# OpsLab 节点基线初始化脚本（Phase 0）
# 适用: Rocky Linux 9 / RHEL 9 系
# 用法: sudo bash init-node.sh --host lb01
# 作用: 主机名、/etc/hosts、时区、chrony、ops 账号、SSH 加固、firewalld
# 说明: 可重复执行（幂等）；不修改 IP（IP 用 nmcli 单独配置）
# ============================================================
set -euo pipefail

HOST_NAME=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      HOST_NAME="${2:-}"
      shift 2
      ;;
    -h|--help)
      echo "用法: sudo bash init-node.sh --host <主机名>"
      echo "示例: sudo bash init-node.sh --host lb01"
      exit 0
      ;;
    *)
      echo "未知参数: $1"
      exit 1
      ;;
  esac
done

if [[ -z "$HOST_NAME" ]]; then
  echo "错误: 必须指定 --host，例如: sudo bash init-node.sh --host lb01"
  exit 1
fi

if [[ $EUID -ne 0 ]]; then
  echo "错误: 请用 root 或 sudo 执行"
  exit 1
fi

echo "==> [1/8] 设置主机名: $HOST_NAME"
hostnamectl set-hostname "$HOST_NAME"

echo "==> [2/8] 写入 /etc/hosts"
cat > /etc/hosts <<'EOF'
127.0.0.1   localhost localhost.localdomain localhost4 localhost4.localdomain4
::1         localhost localhost.localdomain localhost6 localhost6.localdomain6

192.168.100.11  lb01
192.168.100.12  lb02
192.168.100.21  app01
192.168.100.22  app02
192.168.100.31  db01
192.168.100.32  db02
192.168.100.41  mon01
EOF

echo "==> [3/8] 设置时区 Asia/Shanghai"
timedatectl set-timezone Asia/Shanghai

echo "==> [4/8] 安装并配置 chrony 时间同步"
dnf install -y chrony >/dev/null 2>&1 || true
cat > /etc/chrony.conf <<'EOF'
server ntp.aliyun.com iburst
server ntp1.aliyun.com iburst
driftfile /var/lib/chrony/drift
makestep 1.0 3
rtcsync
logdir /var/log/chrony
EOF
systemctl enable --now chronyd
systemctl restart chronyd

echo "==> [5/8] 创建运维账号 ops"
if ! id ops >/dev/null 2>&1; then
  useradd -m -s /bin/bash ops
  echo "    已创建 ops 用户（未设置密码，请用密钥登录）"
fi
usermod -aG wheel ops
echo 'ops ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/ops
chmod 440 /etc/sudoers.d/ops

echo "==> [6/8] 准备 ops 的 SSH 目录"
install -d -m 700 -o ops -g ops /home/ops/.ssh
if [[ ! -f /home/ops/.ssh/authorized_keys ]]; then
  install -m 600 -o ops -g ops /dev/null /home/ops/.ssh/authorized_keys
fi

echo "==> [7/8] SSH 加固"
if [[ -s /home/ops/.ssh/authorized_keys ]]; then
  cat > /etc/ssh/sshd_config.d/99-opslab.conf <<'EOF'
PermitRootLogin no
PasswordAuthentication no
PubkeyAuthentication yes
MaxAuthTries 3
AllowUsers ops
EOF
  echo "    已禁用 root 登录与密码登录（只允许 ops 密钥登录）"
else
  cat > /etc/ssh/sshd_config.d/99-opslab.conf <<'EOF'
PermitRootLogin no
PubkeyAuthentication yes
MaxAuthTries 3
EOF
  echo "    [注意] ops 还没有公钥，本次未禁用密码登录。"
  echo "    把公钥写入 /home/ops/.ssh/authorized_keys 后，重新执行本脚本即可完成加固。"
fi
sshd -t
systemctl enable --now sshd
systemctl reload sshd

echo "==> [8/8] 防火墙"
systemctl enable --now firewalld
firewall-cmd --permanent --add-service=ssh >/dev/null
firewall-cmd --reload >/dev/null

echo
echo "================ 初始化完成 ================"
echo "主机名: $(hostname)"
echo "IP 地址:"
ip -4 -o addr show scope global | awk '{print "  " $2 " " $4}'
echo "时间同步: $(timedatectl show -p NTPSynchronized --value 2>/dev/null || echo unknown)"
echo "SELinux: $(getenforce 2>/dev/null || echo unknown)"
echo "SSH 配置: /etc/ssh/sshd_config.d/99-opslab.conf"
echo "下一步: sudo dnf -y update && sudo reboot，然后打快照"
