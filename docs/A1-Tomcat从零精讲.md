# A1 Tomcat 从零精讲（为什么装、每一步干什么、每条命令每个参数是什么意思）

> 适用对象：第一次完整部署 Java Web 服务、对 Linux 目录/权限/服务管理还不熟的同学。
> 本文里的命令输出，都是 **2026-12-24 在你自己的 app01（192.168.100.21）上真实查到的结果**。

---

## 一、先搞明白：我们在搭一个什么东西？

一句话：**我们在模拟一家公司的真实网站系统，再自己写一套“巡检平台”去管这些公司里的机器和服务。**

这里有两个东西，别混为一谈：

| 名词 | 是什么 | 谁写的 | 类比 |
| --- | --- | --- | --- |
| 业务环境（Nginx + Tomcat + MySQL） | 模拟公司里的真实业务网站 | 现成的开源软件，我们负责部署维护 | 公司里的“商场 + 后厨 + 仓库” |
| 巡检平台（Flask + Gunicorn，代码在 `inspector/`） | 自动检查这堆机器/服务有没有病、病了发告警 | **你自己写**（我们提供代码，你读懂并维护） | 公司的“物业巡检队” |

**那 Tomcat 到底是干嘛的？**

你写过 Java，知道 Java 代码写好了要编译运行。那如果是一个 Java 网站（比如一个电商后台），用户通过浏览器访问它，谁来接住浏览器的请求、把网页返回给用户？

- Java 网站代码本身**不会自己监听端口**。
- **Tomcat 就是一个“运行 Java 网站的容器/服务器软件”**：你把它启动起来，它会监听一个端口（默认 **8080**），把网站的 `.war` 包放进它的 `webapps` 目录，它就能把网站跑起来对外提供服务。
- 类比 Python：你运行 `python app.py` 能访问 `127.0.0.1:5000`，是因为 Flask 自带了一个小服务器帮你监听 5000 端口。Tomcat 就类似于 **Java 世界里专门跑网站的“那个服务器进程”**，只不过它是行业标准、独立部署的。

**为什么现在只看到一个 Tomcat 默认欢迎页（那只猫），没有自己的网站？**
- 对，**现在故意只放默认页面**。
- 运维部署服务分两步：第一步先把中间件本身跑通（进程活着、端口在监听、外部能访问）；第二步才往 `webapps` 里放真正的业务 war 包。
- 对你这个项目来说，Tomcat 还有两个用途：
  1. 它是 **Nginx 后面挂着的后端**，用来练“反向代理、负载均衡、挂掉一台自动切到另一台”（Phase 1~2 的核心）。
  2. 它是你**巡检平台的巡检对象**：以后巡检项 `PORT 8080`、`PROCESS tomcat/java` 查的就是它。把它停掉，平台就能抓到告警——这就是后面故障演练的素材。

**三个软件各管什么（一句话版）：**
- **Nginx（端口 80）**：大门/前台。用户只找它，它把请求分发给后面的 Tomcat。
- **Tomcat（端口 8080）**：真正干活的 Java 应用运行环境（跑在 app01、app02 上）。
- **MySQL（端口 3306）**：数据库，存数据的地方（跑在 db01、db02 上）。

---

## 二、7 台机器分别干什么？为什么只往 app01 装？

### 2.1 机器分工总表

| 机器 | IP | 角色定位 | 上面会装什么 | **现在（第一阶段）的状态** |
| --- | --- | --- | --- | --- |
| **lb01** | 192.168.100.11 | 主负载均衡（大门） | Nginx + Keepalived | **下一步 A3 要装 Nginx** |
| **lb02** | 192.168.100.12 | 备用大门（lb01 挂了它顶上） | Nginx + Keepalived | 先空着，**第二阶段（Phase 2）**再装 |
| **app01** | 192.168.100.21 | 主应用服务器 | Tomcat（已装）+ Gunicorn（后面装巡检平台用） | **A1 已完成**，Tomcat 运行中 |
| **app02** | 192.168.100.22 | 备用应用服务器 | Tomcat + Gunicorn | 先空着，**Phase 2** 照 app01 抄一份 |
| **db01** | 192.168.100.31 | 主数据库（负责写入） | MySQL 8 | **下一步 A2 要装 MySQL** |
| **db02** | 192.168.100.32 | 从数据库（同步主库数据、只读、备份） | MySQL 8 | 先空着，**Phase 2** 做 MySQL 主从复制 |
| **mon01** | 192.168.100.41 | 监控机 + 自动化控制机 | Prometheus、Grafana、Alertmanager、Loki、Ansible | **Phase 3 / Phase 4** 再装 |

另外还有一台 **`template`（192.168.100.10）**：那是你的**模板机**，当初用来克隆出这 7 台的母机。**平时把它关机，别动它、也别连它干活**，它是留作“后悔药”的。

### 2.2 为什么机器都是成对的（01 和 02）？为什么 02 现在不装？

这是运维里最重要的思想之一：**高可用（HA，High Availability）——任何一台机器坏了，业务不能停。**

- 只有 1 台 Tomcat（app01）：它一宕机，网站就全挂了。
- 有 app01 + app02 两台：Nginx 会把用户请求分给两台；app01 挂了，Nginx 自动只发给 app02，用户完全无感。
- 数据库同理：db01 是主库负责写，db02 是从库实时复制数据；db01 挂了，可以把 db02 提上来当主库。
- Nginx 同理：用 **Keepalived** 搞一个“虚拟 IP（VIP，`192.168.100.100`）”，lb01 活着 VIP 就在 lb01 上，lb01 挂了 VIP 自动漂移到 lb02。

**那为什么现在只装 01 这一半？**
因为**第一阶段的目标是先打通一条最小链路**，一步一步来：

```
第一阶段（现在）：浏览器  →  lb01 的 Nginx  →  app01 的 Tomcat
                         你的巡检平台(本地)  →  db01 的 MySQL

第二阶段（Phase 2）：把 app01 的 Tomcat 装到 app02（搭一套一样的），
                    把 db01 的数据同步到 db02（主从复制），
                    给 lb01/lb02 配上 VIP。这时候挂任何一台，服务都不中断。
```

如果一上来 6 台一起装，出问题你根本不知道是哪台、哪一层出的错。**先把一条链路跑通，再复制出第二条做冗余**，这是真实的运维上线思路，面试也是这么讲的。

---

## 三、A1 完整步骤逐条精讲（app01 上已经做完了，这里是“复盘+讲透”）

整个安装其实就干 5 件事：

```
装 Java 环境 → 下载并解压 Tomcat → 建一个专用用户并授权 → 写一个 systemd 服务文件让系统托管它 → 放行防火墙端口
```

下面每条命令拆到参数级别讲。

### 第 1 步：安装 JDK 17（Java 的运行环境）

```bash
sudo dnf install -y java-17-openjdk-headless
java -version
```

**为什么 Tomcat 要先装 Java？**
Tomcat 本身就是用 Java 写的！它启动时要先启动一个 Java 虚拟机（JVM）来运行它自己。没有 Java，Tomcat 就是一堆跑不起来的 `.class`/jar 文件。就像你要运行 `.py` 脚本，电脑必须先装 Python 解释器一样。

**`sudo dnf install -y java-17-openjdk-headless` 拆解：**

| 部分 | 含义 |
| --- | --- |
| `sudo` | **以 root（超级管理员）权限执行后面这一条命令**。装软件要写 `/usr/lib` 等系统目录，普通用户 `ops` 没权限。（我们 Phase 0 给 ops 配了 `NOPASSWD`，所以不会提示输密码） |
| `dnf` | Rocky Linux / CentOS 系统的**包管理器**。相当于“Linux 的应用商店 + 自动装依赖工具”，你说要装什么，它自动从网上仓库下载并处理好依赖。（Ubuntu 系对应的是 `apt`） |
| `install` | dnf 的子命令：安装。 |
| `-y` | **yes 的简写**。安装过程中 dnf 会问“确定要安装这些包吗？(y/N)”，加 `-y` 表示全部自动回答“是”，不用人守着敲 y。写脚本时必须加。 |
| `java-17-openjdk-headless` | 软件包名字，拆开看：`java-17` 是 Java 17 版本；`openjdk` 是开源版 JDK；`headless` 意思是“无图形界面版”（服务器不需要窗口界面，少装一堆图形库，更省资源）。 |

**`java -version` 拆解：**
- 让系统执行 java 并打印版本号。作用是**验证 JDK 到底装没装成功**。
- 你在 app01 上现在的真实输出是：
  ```
  openjdk version "17.0.21.1" 2026-11-17 LTS
  ```
- 注意：装的是 JDK（Java Development Kit，包含 javac 编译器 + java 运行环境），运行 Tomcat 要求 JDK 或完整 JRE，Tomcat 10 要求 **Java 11 以上**，所以我们装 17。

**顺便补一个查证命令（这次报错的关键）：**
```bash
which java
```
输出 `/usr/bin/java`。但 `/usr/bin/java` 只是一个“快捷方式”（软链接），指向真正的 java 程序。查它真实指向哪：

```bash
readlink -f $(which java)
```
在你 app01 上的真实输出是：
```
/usr/lib/jvm/java-17-openjdk-17.0.21.1.2-2.2.el9.x86_64/bin/java
```
看到没有？**真正的 java 藏在 `/usr/lib/jvm/java-17-openjdk-17.0.21.1.2-2.2.el9.x86_64/` 下面，而不是我以为的 `/usr/lib/jvm/java-17-openjdk`**。这就是后面 JAVA_HOME 报错的根源。

---

### 第 2 步：下载 Tomcat 压缩包

```bash
cd /tmp
curl -O https://dlcdn.apache.org/tomcat/tomcat-10/v10.1.63/bin/apache-tomcat-10.1.63.tar.gz
ls -lh apache-tomcat-*.tar.gz
```

| 命令 | 拆解 |
| --- | --- |
| `cd /tmp` | 切换目录到 `/tmp`（系统的临时目录，大家都能往里写东西）。`/tmp` 就像 Linux 的“桌面/临时堆放区”，下载和解压先在这儿干，干完再搬走。 |
| `curl` | 命令行里的“浏览器/下载工具”，能下载网页也能下载文件。 |
| `-O`（**大写字母 O**） | 意思是“**用服务器上的原文件名保存到当前目录**”。**不加 `-O` 的话，`curl` 会把下载下来的压缩包内容直接打印到终端屏幕上**（满屏乱码），不会存成文件！这是新手最常犯的错。 |
| `ls -lh apache-tomcat-*.tar.gz` | 列出匹配的文件看大小。`-l` = 长格式（显示权限、大小、时间）；`-h` = human readable（把字节数换算成 `12M`、`8.7M` 方便人看）；`*` = 通配符，匹配任意字符。 |

**二进制包 vs 源码包（你踩过的坑）：**
- 文件名带 **`-src`**（你之前下的 `apache-tomcat-10.1.63-src.tar.gz`，约 8.7M）：**src = source，源代码**。里面是程序员写的 Java 源码，**没有编译好的可执行脚本，解压出来连 `bin/catalina.sh` 都没有**，根本跑不起来。
- 路径带 **`/bin/`**、不带 `-src` 的（约 12M）：**bin = binary，编译好的二进制包**。拿来解压即用，运维日常下载软件**99% 都是下 binary 包，不下 src 包**（除非你专门要源码编译，那是另一种玩法）。

> 国内下载慢可以把域名换成清华/阿里云镜像，链接结构不变。用 `tar.gz` 是因为它是 Linux 最通用的压缩格式（`.tar` 负责把一堆文件打包成一个文件，`gzip` 负责压缩，合起来就是 `.tar.gz`，常简写成 `.tgz`）。

---

### 第 3 步：建专用用户、解压、改所有者

```bash
sudo dnf install -y tar
sudo useradd -r -m -s /sbin/nologin tomcat
sudo mkdir -p /opt/tomcat
sudo tar -xzf apache-tomcat-10.1.*.tar.gz -C /opt/tomcat --strip-components=1
sudo chown -R tomcat:tomcat /opt/tomcat
ls /opt/tomcat
```

**3.1 `sudo dnf install -y tar`**
Rocky Linux **minimal（最小化安装）** 为了精简，默认连 `tar` 都没预装。所以报 `sudo: tar: command not found`（找不到 tar 命令）时，别慌，装上就行。最小化安装缺什么补什么是常态。

**3.2 `sudo useradd -r -m -s /sbin/nologin tomcat` —— 为什么要专门建一个 tomcat 用户？**

先问一个问题：**为什么不用 root 直接跑 Tomcat，也不用你自己的 ops 跑？**
- 如果用 root 跑：万一 Tomcat 有个安全漏洞被黑客利用，黑客拿到的就是 **root 权限**，整台服务器任他摆布（删库、删系统）。
- 如果用 ops 跑：Tomcat 被攻破，黑客顺便拿到你的运维账号权限，也不安全。
- **最佳实践：每个服务配一个专属的“低权限服务账号”，谁的服务谁负责，出了事也只影响这一小块。**

参数拆解：
| 参数 | 含义 |
| --- | --- |
| `useradd` | 新建用户的命令（user add）。 |
| `tomcat`（最后这个） | 新用户的名字。 |
| `-r` | **系统用户（system user）**。Linux 里正常给人用的账号 UID 从 1000 开始（你的 `ops` 就是 1000），给后台服务跑的“系统用户” UID 小于 1000。你机器上查到的 `tomcat` 是 `uid=996`，一看就是服务账号。 |
| `-m` | 同时创建它的家目录（一般是 `/home/tomcat`）。不加可能不建家目录。 |
| `-s /sbin/nologin` | 指定这个账号的**登录 Shell 为 `/sbin/nologin`**。意思是：**这个账号不允许任何人用密码或 SSH 登录进来交互操作**，它唯一的用途就是给 Tomcat 进程当“身份”运行。安全性拉满。 |

**3.3 `sudo mkdir -p /opt/tomcat`**
- `mkdir` = make directory，创建文件夹。
- `-p` = parents，**父目录不存在就一起创建，而且目录已经存在也不报错**（幂等）。写脚本强烈建议加 `-p`。
- 为什么放 `/opt`？Linux 目录有个不成文的规矩：**`/opt`（optional）专门放你自己手动安装、不归系统包管理器（dnf）管的第三方软件**。用 `dnf install` 装的软件归 `/usr`，你自己下载 tar 包解压的软件放 `/opt`，整洁好管理，以后卸载直接删目录就行。

**3.4 `sudo tar -xzf apache-tomcat-10.1.*.tar.gz -C /opt/tomcat --strip-components=1`**（本段最复杂的一条，拆开看）
| 参数 | 含义 |
| --- | --- |
| `tar` | 打包/解包工具。 |
| `-x` | **eXtract，解包**（对应打包是 `-c`，create）。 |
| `-z` | **通过 gzip 解压**。因为后缀是 `.tar.gz`（外面还压了一层 gzip），必须加 `z` 告诉它用 gzip 解压。 |
| `-f` | **后面紧跟的是文件名（File）**。注意：`f` 一定要放在这一串短参数的最后（`-xzf` 对，`-fxz` 就错了，因为它会把紧跟的 `z` 当成文件名！） |
| `apache-tomcat-10.1.*.tar.gz` | 要解压的文件，`*` 代替具体小版本号，不用手打一长串。 |
| `-C /opt/tomcat` | **解压到哪里**（大写 `-C`，Change directory 的缩写）。不加的话会解压到你当前所在目录（比如 `/tmp`）。 |
| `--strip-components=1` | **去掉压缩包最外面那一层文件夹**。 |

**`--strip-components=1` 举个直观例子：**
压缩包里面原本的目录结构是这样的（最外层套了一个带版本号的文件夹）：
```
apache-tomcat-10.1.63/
├── bin/
├── conf/
├── lib/
└── webapps/
```
- **不加** `--strip-components=1`，解压到 `/opt/tomcat` 会变成：
  `/opt/tomcat/apache-tomcat-10.1.63/bin/catalina.sh`（多套了一层目录）
- **加了**，最外面那层壳被剥掉，直接变成：
  `/opt/tomcat/bin/catalina.sh`（`bin`、`conf` 直接就在 `/opt/tomcat` 下面）

这样我们 service 文件里写的 `/opt/tomcat/bin/catalina.sh` 才找得到！

**3.5 `sudo chown -R tomcat:tomcat /opt/tomcat`**
- `chown` = **change owner**，修改文件/目录的“主人”。
- `-R` = **Recursive，递归**。`/opt/tomcat` 下面有几百个子文件和子目录，加 `-R` 才会**全部一起改**，不加只改最外层文件夹。
- `tomcat:tomcat`：冒号**前面是用户名**，冒号**后面是用户组名**。意思：把这些文件的所有者改成 `tomcat` 用户、所属组改成 `tomcat` 组。
- **为什么必须改？** 因为刚才解压用的是 `sudo`（root 身份），解压出来的文件主人全是 **root**。而第 4 步我们指定 Tomcat 用 `tomcat` 用户运行——**tomcat 用户对自己的 logs（日志）、temp（临时文件）、work（编译缓存）目录没有写权限的话，Tomcat 一启动写日志就会报权限错误直接挂掉！** 改完所有者，tomcat 用户对自己的家当就有完全控制权了。
- 验证命令（你可以自己敲）：
  `ls -ld /opt/tomcat` → 会看到 `drwxr-x---. 9 tomcat tomcat ... /opt/tomcat`，主人和组都是 `tomcat`。

---

### 第 4 步：写 systemd 服务文件（核心，让系统帮你管 Tomcat）

#### 4.1 为什么不能直接用 `startup.sh` 启动？什么是 systemd？

Tomcat 自带一个 `/opt/tomcat/bin/startup.sh`，敲一下确实能启动。但运维生产环境**不用它裸跑**，而是交给 **systemd** 管。为什么？

- `startup.sh` 启动后，它就不管了。进程崩了没人知道、不会自动拉起；服务器重启后服务也不会自己启动；你也不知道它到底是死是活。
- **systemd 是 Linux 的“总管家 / 进程保姆”**。你给它写一份“说明书”（叫 **unit 文件**，后缀 `.service`），告诉它：
  1. 用什么身份启动（`tomcat` 用户）；
  2. 执行哪条命令启动（`ExecStart`）；
  3. 崩了之后怎么办（自动重启 `Restart=on-failure`）；
  4. 开机要不要自动启动（`enable`）。
  之后你只需要敲 `systemctl start/stop/restart/status tomcat` 这几个统一命令就能控制它。**面试问“你们线上 Tomcat 怎么部署/怎么托管的”，标准答案就是 systemd 托管。**

#### 4.2 先搞懂 JAVA_HOME

Tomcat 启动脚本（`catalina.sh`）是个 shell 脚本，它要启动 Java 虚拟机。它怎么找到 java 在哪？它会去读一个叫 **`JAVA_HOME`** 的**环境变量**，拼出 `$JAVA_HOME/bin/java` 去执行。

- 环境变量：可以理解成**整个系统/进程共享的“全局配置小纸条”**，程序启动时去上面查自己要的信息。
- `JAVA_HOME` 这张小纸条上应该写 **JDK 的安装根目录**（注意：**不是** java 命令的 bin 目录，而是 bin 的上一层目录）：
  - ✅ 正确：`/usr/lib/jvm/java-17-openjdk-17.0.21.1.2-2.2.el9.x86_64`（它下面有 `bin/java`）
  - ❌ 错误：`.../bin`（再拼 `/bin/java` 就变成 `bin/bin/java`，找不到）

#### 4.3 在 app01 上执行的生成脚本（新版，已修掉 JAVA_HOME 写死的坑）

```bash
JAVA_HOME=$(dirname $(dirname $(readlink -f $(which java))))
echo "检测到 JAVA_HOME = $JAVA_HOME"

sudo tee /etc/systemd/system/tomcat.service > /dev/null <<EOF
[Unit]
Description=Apache Tomcat 10
After=network.target

[Service]
Type=simple
User=tomcat
Group=tomcat
Environment=JAVA_HOME=$JAVA_HOME
Environment=CATALINA_HOME=/opt/tomcat
Environment=CATALINA_BASE=/opt/tomcat
Environment="CATALINA_OPTS=-Xms256m -Xmx256m"
ExecStart=/opt/tomcat/bin/catalina.sh run
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
```

#### 4.4 第一行 `JAVA_HOME=$(dirname $(dirname $(readlink -f $(which java))))` 逐层剥洋葱

这句看着吓人，其实**从最里面的括号开始，一层一层往外算**就行：

| 层 | 执行部分 | 得到的结果 | 这一步在干嘛 |
| --- | --- | --- | --- |
| 第1层 | `which java` | `/usr/bin/java` | 找出 `java` 命令在 PATH 里的位置（是个软链接） |
| 第2层 | `readlink -f ...` | `/usr/lib/jvm/java-17-.../bin/java` | `readlink -f` = 顺着软链接找到**最终的真实文件路径** |
| 第3层 | `dirname <上面那串>` | `/usr/lib/jvm/java-17-.../bin` | `dirname` = 砍掉路径最后一段（文件名），只留下**目录部分**（去掉了 `java`） |
| 第4层 | `dirname <上面那串>` | `/usr/lib/jvm/java-17-...` | 再来一次 `dirname`，砍掉末尾的 `bin`，得到 JDK 根目录 |
| 第5层 | `JAVA_HOME=$( ... )` | 变量 `JAVA_HOME` 被赋值 | `$(命令)` = **命令替换**，把括号里命令的输出结果当成值塞进变量 |

后面 `echo "... $JAVA_HOME"` 就是把结果打印出来让你眼睛确认一下。

#### 4.5 `sudo tee ... <<EOF ... EOF` 是什么原理？（重要知识点）

把多行配置写进 `/etc/systemd/system/tomcat.service`，为什么不直接用记事本？因为我们在远程命令行里。用的是**“heredoc（多行输入块）+ tee”**：

1. **`<<EOF ... EOF`**：
   - 意思：从下一行开始，一直到只写着 `EOF` 的那一行位置，**中间的所有文字原封不动地当作输入，喂给前面的命令**。
   - `EOF` 只是随便起的结束标记（英文 End Of File 的缩写），写 `ABC` 开头，结尾写 `ABC` 也行，只要前后一致、结尾那行顶格不加空格。
2. **为什么有的写 `<<'EOF'`，有的写 `<<EOF`？**
   - `<<'EOF'`（**带单引号**）：里面的 `$变量` **不替换，原样写 `$变量` 这几个字母**。
   - `<<EOF`（**不带引号**）：里面的 `$变量` **会先替换成变量的真实值再写入**。
   - 我们这里要写入的是 `Environment=JAVA_HOME=$JAVA_HOME`，希望 `$JAVA_HOME` 变成真实路径，所以**故意不加引号**！如果加了引号写进去的是字面量 `$JAVA_HOME`，systemd 里嵌套变量容易出问题。
3. **`sudo tee 文件路径`**：
   - `tee` 命令的作用像“三通水管”：**把它接收到的内容，一边写进你指定的文件，一边打印到屏幕上**。
   - **那为什么 `tee` 前面要加 `sudo`，而不是直接 `sudo cat > 文件`？**
     - 这里藏着一个 Linux 权限的大坑：**重定向符号 `>` 是 Shell（你当前的 ops 用户）负责打开的，不归 `sudo` 管！**
     - 如果你敲 `sudo echo "xxx" > /etc/systemd/system/test.conf`：echo 确实用了 root 权限，但 **`>` 打开文件的动作还是 ops 用户做的**，ops 对 `/etc/systemd/system` 没写权限 → 照样报 `Permission denied`！
     - 而写成 `sudo tee 文件 > /dev/null`：`tee` 这个程序本身是 root 权限运行的（因为前面有 `sudo tee`），它去打开文件就有权限了；后面的 `> /dev/null` 只是把 tee 往屏幕多打印的那一份内容丢进“黑洞”（`/dev/null` 是 Linux 的黑洞设备，丢进去的东西直接丢弃，不占空间），这样屏幕干净、文件也写进去了。
     - **面试加分点**：能讲清楚“为什么用 `sudo tee` 而不是 `sudo echo >`”，说明你真懂 shell 重定向和权限的作用对象。

#### 4.6 unit 文件每一行的含义（对照你 app01 上的真实文件）

文件位置：`/etc/systemd/system/tomcat.service`（规定放这个目录下，名字就是以后 `systemctl xxx 名字` 里的名字）。

**`[Unit]` 区（服务的元信息）：**
| 行 | 含义 |
| --- | --- |
| `Description=Apache Tomcat 10` | 服务的描述文字，敲 `systemctl status tomcat` 时显示在第一行给人看的。 |
| `After=network.target` | **启动顺序：等网络就绪之后再启动本服务**。Tomcat 要监听 8080 端口，如果网络还没起来就启动，可能绑定端口失败。 |

**`[Service]` 区（怎么跑起来）：**
| 行 | 含义 |
| --- | --- |
| `Type=simple` | 告诉 systemd 这个进程的类型：`simple` 表示 `ExecStart` 启动的这个进程**会一直在前台持续运行**（主进程就是它本身），systemd 直接盯着这个进程就行。 |
| `User=tomcat` / `Group=tomcat` | **用哪个用户/组的身份来跑这个进程**。这就是第 3 步建 tomcat 用户、chown 授权的原因，在这里串起来了！ |
| `Environment=JAVA_HOME=/usr/lib/jvm/...` | 给 Tomcat 进程设置环境变量 `JAVA_HOME`（就是 4.2 讲的那张“小纸条”）。 |
| `Environment=CATALINA_HOME=/opt/tomcat` | Tomcat **程序本身（安装目录）**在哪，告诉脚本去哪找 bin/lib。`catalina` 是 Tomcat 的内部代号。 |
| `Environment=CATALINA_BASE=/opt/tomcat` | Tomcat **配置和运行数据（conf/logs/webapps/work/temp）**在哪。这里 BASE 和 HOME 设成同一个目录，就是单机单实例最简单模式（进阶玩法是一个程序目录对应多个 BASE 跑多个实例，了解即可）。 |
| `Environment="CATALINA_OPTS=-Xms256m -Xmx256m"` | 传给 JVM（Java 虚拟机）的参数，外面加双引号是因为**里面有个空格，不加引号 systemd 解析可能出问题**。`-Xms256m` = Java 堆内存初始分配 256MB；`-Xmx256m` = 最大限制 256MB。为什么限这么小？你的虚拟机只有 1.5G 内存，不限制的话 Java 默认会按机器内存比例多拿，后面还要跑别的服务，容易把内存撑爆导致 OOM（Out Of Memory，内存溢出被杀进程）。 |
| `ExecStart=/opt/tomcat/bin/catalina.sh run` | **启动命令（最核心一行）**。`catalina.sh` 是 Tomcat 真正的启动脚本；参数 **`run` 意思是“在当前前台运行，不要转到后台去”**。为什么？因为 `Type=simple` 要求进程一直在前台让 systemd 盯着。如果用 `startup.sh`（它会启动完立刻退出，把 Java 丢到后台），systemd 就会以为“主进程退出了，服务结束了”，导致状态异常！**这是 Tomcat 用 systemd 托管必须写 `catalina.sh run` 的原因。** |
| `Restart=on-failure` | **异常退出时自动重启**。如果进程正常手动 stop 就不重启；如果是崩溃、报错退出（非 0 退出码），systemd 会等几秒后自动把它拉起来。这就是服务自愈能力的基础。 |

**`[Install]` 区（开机自启怎么挂）：**
| 行 | 含义 |
| --- | --- |
| `WantedBy=multi-user.target` | 声明“**在多用户命令行模式（也就是服务器正常开机的模式 `multi-user.target`）下，我需要被启动**”。当你执行 `systemctl enable tomcat` 时，systemd 就会根据这一行，在开机启动目录里创建一个指向这个 unit 文件的**软链接（快捷方式）**——你截图里看到的 `Created symlink /etc/systemd/system/multi-user.target.wants/tomcat.service → ...` 就是在建这个快捷方式，建了就代表开机自启生效了！ |

#### 4.7 让配置生效并启动的三条命令

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now tomcat
systemctl status tomcat --no-pager
```

| 命令 | 拆解与为什么要敲 |
| --- | --- |
| `systemctl daemon-reload` | **重新加载 systemd 的配置**。systemd 会把 unit 文件缓存在内存里，你刚新建或修改了 `.service` 文件，如果不敲这句，它还拿旧配置（或者根本没发现新文件）。**改了 unit 文件后第一件事永远是它。** |
| `systemctl enable --now tomcat` | 拆成两半：`enable` = **设置开机自启**（建上面说的那个软链接）；`--now` = **顺便现在立刻启动一次**。不加 `--now` 的话，只设置开机自启，但当前这次并不会启动，你还得再敲 `sudo systemctl start tomcat`。写成一句省事。 |
| `systemctl status tomcat --no-pager` | 查看服务状态（`status`）和最近几行日志。`--no-pager` 意思是“**不要用翻页器显示，直接全部吐到终端里**”。不加它时，如果内容超过一屏，会进入 `less` 翻页模式（屏幕左下角有个 `:` 或文件名），**新手会以为终端卡死了——这时候按键盘上的 `q`（quit）就能退出来**！ |

---

### 第 5 步：放行防火墙端口并验证

#### 5.1 一个反直觉的事：Tomcat 在跑了 ≠ 你浏览器能打开

你在 app01 里执行 `ss -lntp | grep 8080`，看到：
```
LISTEN 0      100                     *:8080            *:*    users:(("java",pid=3123,fd=43))
```
这行说明什么？
- `LISTEN`：端口处于**监听状态**（有程序守着这个端口等别人来连）。
- `*:8080`：监听在本机**所有网卡**的 8080 端口上（任何 IP 发来的请求都接）。
- `users:(("java",pid=3123,...))`：占用这个端口的进程是 **java**，进程号（PID）是 **3123**——正好就是 Tomcat 启动的那个 Java 虚拟机进程！

`ss` 这条命令本身也拆一下：
- `ss` = 查看 socket（网络连接/端口）情况的工具，比老的 `netstat` 快。
- `-l` = listening，只看“正在监听、等连接”的端口。
- `-n` = numeric，**直接显示数字端口号**（比如 `22`、`3306`、`8080`），不要翻译成 `ssh`、`mysql` 这种名字（既快又不会认错）。
- `-t` = tcp，只看 TCP 协议。
- `-p` = process，显示占用端口的进程信息（**不加 `sudo` 看不到别的用户的进程名**，所以要用 `sudo ss -lntp`）。
- `|`（竖线，叫**管道**）：**把左边命令的输出，当作右边命令的输入**。也就是把 `ss -lntp` 列出的几百行里，交给右边的 `grep` 去筛。
- `grep 8080`：只保留包含 `8080` 这几个字符的行。

**那为什么本机 `ss` 能看到监听，外部浏览器却打不开？**
中间隔着两道门：
1. **端口监听层**（`ss -lntp` 查）：Tomcat 有没有开门？刚才确认了，开着（`*:8080`）。
2. **防火墙层**（`firewall-cmd` 查）：Linux 系统的门卫 **firewalld** 同不同意外面的流量进来？默认情况下它只放行 ssh（22）等极少数端口，**8080 默认是拦着的**。

#### 5.2 放行防火墙的两条命令

```bash
sudo firewall-cmd --permanent --add-port=8080/tcp
sudo firewall-cmd --reload
sudo firewall-cmd --list-ports
```

| 参数 | 含义 |
| --- | --- |
| `firewall-cmd` | 管理 firewalld 防火墙的命令行工具。 |
| `--permanent` | **写入永久规则**。不加这个参数加的是“运行时规则”（内存里生效，机器一重启或防火墙一重载就没了）。生产环境都要加 `--permanent`，这样重启服务器规则还在。 |
| `--add-port=8080/tcp` | 放行 **TCP 协议的 8080 端口**。（网络分 TCP 和 UDP，网页浏览、SSH、数据库都用 TCP，所以写 `/tcp`） |
| `firewall-cmd --reload` | **重新加载防火墙规则**。重点坑：**只敲第一条加 `--permanent` 的规则，规则只是存进了配置文件，还没生效！** 必须 `reload` 一下，内存里的防火墙规则才会更新。 |
| `--list-ports` | 查看当前放行了哪些端口，用来验证（应该看到 `8080/tcp`）。 |

#### 5.3 验证的两层：虚拟机内测 vs Windows 测

```bash
curl -sI http://127.0.0.1:8080 | head -1
```
- `curl`：发 HTTP 请求的小工具。
- `-I`（**大写 i**）：发 **HEAD 请求**，**只要服务器返回的“响应头”（状态码等元信息），不要网页正文**。网页正文有几十 KB 刷一屏，我们只想知道通不通、状态码是几，用 `-I` 最干净。
- `-s`（小写）：silent，安静模式，不打印下载进度条。
- `| head -1`：管道交给 `head`（只看前几行的命令），`-1` 表示只看**第 1 行**（状态行）。输出就是 `HTTP/1.1 200`。
  - **`200`** = 请求成功（一切正常）。
  - **`502`** = Bad Gateway，网关错误（常见于 Nginx 找后端 Tomcat 时，Tomcat 挂了，Nginx 转发不过去——这就是 A4 我们要故意停掉 Tomcat 去测试的现象！）。
  - **`404`** = Not Found，服务器活着，但你访问的那个具体路径没有对应页面。

**`127.0.0.1` 和 `192.168.100.21` 的区别（必须懂）：**
- `127.0.0.1`（也叫 localhost / 回环地址）：**“我自己这台机器”**。在 app01 里 curl `127.0.0.1`，数据包根本没出网卡，直接在本机内部转了一圈——**所以它测不出防火墙有没有放行 8080**（本机内部通信默认不走外部入站拦截）！
- `192.168.100.21`：app01 **对外网卡的真实 IP**。从你的 **Windows 电脑**用浏览器打开 `http://192.168.100.21:8080`，数据包经过 VMnet8 虚拟网络 → 穿过 app01 的防火墙 → 到达 Tomcat。**只有这一步也通了（返回 200），才证明“进程 + 监听 + 防火墙”三件事全部做对。**

---

## 四、你这两天遇到的报错，全部串一遍（报错 → 真相 → 以后怎么避免）

按你遇到的顺序整理，**这些坑比安装本身更值钱，每个都可以写进复盘或讲给面试官听**：

| # | 你看到的报错/怪现象 | 真正原因（大白话） | 正确做法 | 学到的知识点 |
| --- | --- | --- | --- | --- |
| 1 | 粘贴带 ```` ```bash ```` 的命令后终端出现 `>` 不动，后面命令全没执行 | 你复制的是 Markdown 文档的代码块围栏，里面有三个反引号 `` ` ``。在 Linux Bash 里反引号代表“执行里面的命令”，奇数个反引号没配对，Shell 就以为命令还没写完，一直等你补闭合（所以出现 `>` 提示符） | 复制时**只选里面纯命令文字**，不带 ```` ```bash ```` 和 ```` ``` ````；已经出 `>` 就按 **`Ctrl+C`** 取消重来 | 看懂提示符：`$` 普通命令行；`#` root 命令行；`>` Shell 在等续行（引号/括号没闭合） |
| 2 | Windows 里 `ssh ops@app01` 报 `Could not resolve hostname app01` | “主机名翻译成 IP”这个动作，每台机器各自管。我们在虚拟机里写了 `/etc/hosts` 映射，**但 Windows 的 hosts 里没写**，Windows 不知道 `app01` 是谁 | 直接敲 IP：`ssh ops@192.168.100.21` | 域名/主机名解析顺序；Windows 的 hosts 文件位置 `C:\Windows\System32\drivers\etc\hosts` |
| 3 | 下载的压缩包解压后 `/opt/tomcat` 没有 `bin` | 下成了 `-src.tar.gz`（8.7M 源码包），给程序员编译用的，里面只有 Java 源码没有启动脚本 | 下 `/bin/` 路径下、不带 `-src` 的包（约 12M） | 软件发行包分 binary（二进制即用包）和 src（源码包） |
| 4 | `sudo: tar: command not found` | 系统装的是 Rocky **minimal 最小化版**，默认没带解压工具 `tar` | `sudo dnf install -y tar` 装上再用 | minimal 系统很精简，缺命令就 `dnf install`，报错 `command not found` 九成是没装这个软件或不在 PATH 里 |
| 5 | 在 app01 终端里敲 `scp ... C:\Users\...` 报 `Permission denied (publickey...)` | **在虚拟机里执行了本该在 Windows 执行的命令**。app01 里没有你的私钥文件，也不认识 `C:\Users` 这种 Windows 盘符路径 | **看提示符**：`[ops@app01 ~]$` 是虚拟机里；`PS C:\...>` 是 Windows 里。scp/ssh 从哪发起就在哪敲 | 分清“本机”和“远程机”；Linux 路径用 `/` 开头没有盘符，Windows 路径有 `C:\` |
| 6 | `tomcat.service` 明明 `mv` 进了 `/etc/systemd/system`，却报 `Unit file tomcat.service does not exist` | **SELinux 安全标签**问题。`mv` 移动文件是“原样搬过去”，文件还保留着 `/tmp` 目录的标签 `user_tmp_t`（临时用户文件类型）。systemd 只认系统服务文件类型（`systemd_unit_file_t` / `tomcat_unit_file_t`）的文件，一看标签不对，直接当没这个文件 | 1) 修标签：`sudo restorecon -v /etc/systemd/system/tomcat.service`（把标签恢复成系统默认该类型）<br>2) 或者干脆别用 `mv`，用 `sudo tee` 直接写、或 `sudo cp` 复制（新建的文件会自动继承目标目录的正确标签） | Linux 除了账号权限（rwx），还有一层 **MAC 强制访问控制（SELinux）标签**；`mv` 保留原标签，`cp` 新建继承新目录标签。标签查看命令 `ls -Z 文件名` |
| 7 | unit 找到了，但启动后 `is-active` 是 `failed`，journalctl 报 `JAVA_HOME ... not defined correctly`，随后报 `Start request repeated too quickly` | 两件事：① unit 里写的 `JAVA_HOME=/usr/lib/jvm/java-17-openjdk` 目录在你机器上**根本不存在**（我手册当时写死了简写路径，是我的锅），`catalina.sh` 一检查 `$JAVA_HOME/bin/java` 不存在就退出；② 因为 unit 里写了 `Restart=on-failure`，systemd **10 秒内连着重启失败了 5 次**，触发了 systemd 的“防崩溃熔断保护”，拒绝继续重启，直接标记 `failed` | 1) 用 `JAVA_HOME=$(dirname $(dirname $(readlink -f $(which java))))` 查出真实路径改掉；<br>2) 先 `sudo systemctl reset-failed tomcat` **重置失败计数器**，再 `sudo systemctl restart tomcat` | **服务起不来第一反应查日志** `journalctl -u 服务名 -n 50 --no-pager`；`catalina.sh run` 前台检查机制；systemd 的 `StartLimitBurst` 熔断机制与 `reset-failed` |
| 8 | 在 app01 里建 `opslab/configs/tomcat` 目录并 `cp` 过去，报 `No such file or directory` | 两个错误叠加：① 你的 Git 仓库 `opslab` 在 **Windows** 上，虚拟机 app01 里根本没有这个仓库；② 你 `cd opslab/configs/tomcat/` 已经进到子目录里了，再写相对路径 `opslab/configs/...`，系统会从这个子目录里再往下找一层 `opslab`，肯定找不到 | 想把这个文件从服务器拷回 Windows 仓库，要在 **PowerShell** 里敲 `scp ops@192.168.100.21:/etc/systemd/system/tomcat.service "C:\...\opslab\configs\tomcat\"` | **相对路径 vs 绝对路径**：不以 `/` 开头的路径（如 `opslab/...`）都是**相对于你当前所在目录**去找的；**跨机器拷文件用 `scp`，同一台机器内部移动/复制才用 `mv`/`cp`** |

---

## 五、以后你自己怎么排查？（一套固定套路，背下来）

以后再遇到“服务好像不行”，按这个**从下往上五层**顺序查，不要乱敲：

```bash
# 第 0 步：我在哪？（防止在错机器上操作）
hostname

# 第 1 步：systemd 管没管这个服务？活着没？（failed / inactive / active）
systemctl is-active tomcat
systemctl status tomcat --no-pager -l

# 第 2 步：日志怎么说？（90% 的原因日志第一行就告诉你了）
sudo journalctl -u tomcat -n 50 --no-pager
#   -u 指定哪个 unit；-n 50 看最后 50 行；--no-pager 不分页直接输出（省得按 q 退出）
#   如果 Tomcat 内部报错（比如 war 包部署失败），Java 日志在 /opt/tomcat/logs/catalina.out：
sudo tail -n 50 /opt/tomcat/logs/catalina.out

# 第 3 步：端口起来没有？监听在哪个地址上？
sudo ss -lntp | grep 8080

# 第 4 步：防火墙放行没有？
sudo firewall-cmd --list-ports

# 第 5 步：本机 curl 通不通？
curl -I http://127.0.0.1:8080
```

**这五步的逻辑链：**
- 第 1 步 failed → 一定是第 2 步日志里有直接原因（配置错、路径错、权限错）。
- 第 1 步 active，但第 3 步查不到 8080 → 进程起了但还没监听完（启动中）或者端口改成了别的。
- 第 3 步有监听，但 Windows 浏览器打不开 → 查第 4 步防火墙（或者虚拟机网段/网络不通）。
- 本机 `127.0.0.1` 通（第 5 步），外部 IP 不通 → **十有八九是防火墙没放行**。

---

## 六、现在轮到你亲手敲一遍（只读验证，不会改坏任何东西）

现在 app01 已经是好的了，你**不需要重装**。请你打开 **PowerShell**（确保提示符是 `PS C:\...`），把下面这块一次性复制粘贴进去执行：

```powershell
ssh ops@192.168.100.21 "hostname; echo '--- 1 服务状态 ---'; systemctl is-active tomcat; echo '--- 2 unit里的JAVA_HOME ---'; grep JAVA_HOME /etc/systemd/system/tomcat.service; echo '--- 3 端口监听 ---'; sudo ss -lntp | grep 8080; echo '--- 4 防火墙放行 ---'; sudo firewall-cmd --list-ports; echo '--- 5 本机HTTP测试 ---'; curl -sI http://127.0.0.1:8080 | head -1; echo '--- 6 SELinux标签 ---'; ls -Z /etc/systemd/system/tomcat.service"
```

你应该看到 6 项全部正常：主机名 `app01`、`active`、正确的 JAVA_HOME 真实路径、`java` 进程监听 `*:8080`、`8080/tcp`、`HTTP/1.1 200`、标签是 `system_u:object_r:tomcat_unit_file_t:s0`。

然后打开你的浏览器，访问 **http://192.168.100.21:8080**，亲眼看到那只猫——这就是你亲手搭起来的 A1 验收结果。

> 注意上面这种写法：`ssh ops@IP "命令1; 命令2; 命令3"` 的意思是“**连到远程机器上，一次性把引号里的多条命令依次执行完，把结果拿回来，然后自动断开 ssh 回到本地**”。分号 `;` 表示多条命令顺序执行（前面那条失败也不影响后面那条，另一条 `&&` 是前面成功才执行后面）。用这种方式，你在 Windows PowerShell 里就能一次性检查远程服务器的多项指标，不用来回 `ssh` 登录再 `exit` 退出。
