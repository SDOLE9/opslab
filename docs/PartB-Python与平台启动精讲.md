# Part B 精讲：刚才那些 Python 操作到底在干什么？（venv、pip、PATH、`python app.py`）

> 配套项目：`opslab/inspector/`（你的自研巡检平台 v0.1）
> 你这次的操作结果：用 Windows 上现有的微软商店版 Python 3.13.14 建好了虚拟环境、装好了依赖、启动了平台，浏览器能正常打开登录。本文把**你敲的每一句命令背后的原理**讲透。

---

## 〇、先给你一张“全局地图”：你刚才其实就干了两件事

把 Python 和 Java 对照起来，你马上就懂了（你刚装完 Tomcat，用这个类比最准）：

| 对比项 | Java 世界（Tomcat） | Python 世界（你的巡检平台） |
| --- | --- | --- |
| 代码本身是什么 | `.java` 编译成字节码，打成 `.war` 包 | 一堆 `.py` 源文件（`app.py`、`models.py` 等） |
| 谁来执行代码 | **Java 虚拟机（JVM）**，用 `java` 命令启动 | **Python 解释器**，就是 **`python.exe`**！用 `python` 命令启动 |
| 谁来监听端口、接浏览器请求 | Tomcat 监听 `8080` | **代码里启动的内置 Web 服务器**（`app.run`），监听 `5000`；以后上线换 **Gunicorn** |
| 程序依赖的外部库 | `lib/` 目录下的一堆 `.jar` 包 | 第三方 Python 包（Flask、PyMySQL 等），用 **`pip`** 下载安装 |
| 服务的配置目录/组织方式 | `/opt/tomcat/conf/server.xml` | 拆成 `config.py`（配置）、`models.py`（表结构）、`views/`（页面逻辑）等文件 |

一句话总结：**你敲的 `python app.py`，本质就是用 `python.exe` 这个“发动机”去运行 `app.py` 这个文件，而 `app.py` 里最后那句 `app.run(...)` 让 Flask 启动了一个监听 `127.0.0.1:5000` 的网站服务器进程。**

那为什么在 `python app.py` 前面，还要折腾什么 `venv` 和 `pip`？因为**直接拿电脑里现成的 `python.exe` 去运行 `app.py` 会报错**：`ModuleNotFoundError: No module named 'flask'`——Python 解释器只认识 Python 语言本身，它不认识 Flask（网站框架），Flask 是别人写好上传到网上的第三方包，得先把它下载到电脑里。而**怎么下载、下载到哪里、以后怎么不打架**，就是 `venv` 和 `pip` 要解决的问题。

---

## 一、`python` 命令到底是谁？—— 理解 `PATH` 就懂了一半

### 1.1 你在 PowerShell 里敲 `python`，Windows 是怎么找到程序的？

Windows（或 Linux）接到你敲的 `python` 时，并不会“通灵”知道它在哪。它会去翻一张叫 **`PATH`（环境变量）** 的“文件夹清单”，**从上往下按顺序**到这些文件夹里找名叫 `python.exe` 的文件，**找到第一个就停下来执行**。

在你电脑上执行 `where.exe python`，真实结果是这三行（从上到下就是查找顺序）：

```text
1. C:\Users\SDOLE9\.workbuddy-ai\binaries\python\versions\3.13.12\python.exe   ← WorkBuddy 软件自带的 Python（排第 1！）
2. C:\Users\SDOLE9\.workbuddy-ai\binaries\python\envs\default\Scripts\python.exe ← WorkBuddy 的默认环境
3. C:\Users\SDOLE9\AppData\Local\Microsoft\WindowsApps\python.exe              ← 你自己装的微软商店官方 Python（排第 3）
```

所以：
- **你的电脑确实装过 Python 3.13.14**（第 3 行那个，微软商店版），不用再下载安装任何新的 Python。
- 但你直接敲 `python`，Windows 先撞见第 1 行 WorkBuddy 的 Python，就用它了。
- **“激活虚拟环境”解决的就是这个问题——强行把虚拟环境的 `Scripts` 文件夹插到这张清单的第 1 位**，让 Windows 第一个找到的是项目自己的 `python.exe`。

---

## 二、虚拟环境（`.venv`）与 `python -m venv .venv`

### 2.1 为什么非要搞一个“虚拟环境”？直接用全局 Python 装 Flask 不行吗？

**技术上能装，但真实工作中一定会把自己绕进去（俗称“依赖地狱”）：**
- 假设你这个项目用了 Flask 3，改天你又下载了另一个开源项目 A，它要求必须用老的 Flask 2。如果你把 Flask 都装进**同一个全局 Python**里，装 A 的时候就会把你的 Flask 3 覆盖掉，你这个项目当场挂掉。
- 再举个例子（运维天天遇到）：同一台 Linux 服务器上跑着 3 个不同的 Python 运维脚本，各自需要不同版本的 `requests` 库——**全靠虚拟环境把它们隔开**。

**虚拟环境是什么？**
就在你的项目目录 `inspector/` 里面新建一个名叫 `.venv` 的普通文件夹，在**这个文件夹内部**放一套独立的 `python.exe`、独立的 `pip.exe` 和独立的第三方包目录（`site-packages`）。以后在这个环境里装什么包、卸什么包，都只发生在 `.venv` 里面，**碰不到系统全局的 Python 一根汗毛**。

### 2.2 这条命令逐段拆解

```powershell
& "C:\Users\SDOLE9\AppData\Local\Microsoft\WindowsApps\python.exe" -m venv .venv
```

| 片段 | 含义 |
| --- | --- |
| `&` | PowerShell 的**“调用运算符”（call operator）**。因为后面的程序路径是带引号的字符串（`"C:\...\python.exe"`），PowerShell 直接看到引号会把它当成一段文字而不是命令，所以在最前面加一个 `&` 告诉它：“把引号里的路径当成程序去执行！”（Linux bash 里没这个符号，bash 直接执行引号里的路径） |
| `"C:\Users\...\WindowsApps\python.exe"` | **明确指定**用你微软商店版的那个 `python.exe`（故意不写 `python`，就是为了绕开排在第 1 位的 WorkBuddy 内置 Python）。 |
| `-m venv` | `-m` 是 **module（模块）** 的意思：**`venv` 是 Python 官方内置的一个模块（Python 3.3 以后自带，不用另外下载）**，`-m venv` 意思是“请运行 Python 自带的 venv 建环境模块”。 |
| `.venv` | 参数：指定新建的虚拟环境放在**当前目录下、命名为 `.venv`** 的文件夹里（名字随便起，`venv`、`env` 都行，行业默认习惯叫 `.venv`）。 |

**运行完之后，你的项目文件夹里多出来的是什么？**（真实目录结构）

```text
opslab/inspector/
├── .venv/                       ← 新建的“小厨房”（虚拟环境文件夹，几百 MB 以内）
│   ├── Scripts/                 ← Windows 版叫 Scripts（在 Linux 里这个目录叫 bin/！）
│   │   ├── python.exe           ← 虚拟环境自己的 python 启动器
│   │   ├── pip.exe              ← 虚拟环境自己的 pip 工具
│   │   └── Activate.ps1         ← PowerShell 的“激活”脚本
│   └── Lib/
│       └── site-packages/       ← 以后用 pip 装的所有第三方库，全都装在这里面！
├── app.py
├── models.py
├── requirements.txt
└── ...
```
（补充一个以后会考到的差异：同一个 `.venv` 结构，**在 Windows 上可执行文件在 `.venv\Scripts\` 下；到了 Linux 服务器上，可执行文件在 `.venv/bin/` 下**，激活命令在 Linux 里对应是 `source .venv/bin/activate`。记住这个对应关系，到 Phase 2 去 Linux 上部署平台时就不会懵了。）

---

## 三、`Activate.ps1` 激活到底干了什么？（90% 新手理解错的地方）

你可能以为“激活”是启动了一个后台服务——**完全不是！虚拟环境没有任何后台服务在跑。**

激活脚本 `.\.venv\Scripts\Activate.ps1` 只做两件很小的事（而且**只对当前这一个 PowerShell 窗口有效**）：
1. 新增一个环境变量 `VIRTUAL_ENV=C:\...\opslab\inspector\.venv`。
2. **修改当前窗口的 `PATH`**：把 `C:\...\opslab\inspector\.venv\Scripts` **插到 PATH 的最最前面**（原来的路径全部往后挪一位）。

于是神奇的效果发生了——还是那句老话“PATH 从上往下找第一个同名文件”：
- 激活后你敲 `python` → Windows 第一个找到的是 **`.venv\Scripts\python.exe`**。
- 激活后你敲 `pip` → Windows 第一个找到的是 **`.venv\Scripts\pip.exe`**（它装包只会装进 `.venv\Lib\site-packages`）。
- PowerShell 提示符最前面出现 **`(.venv)`**：这不是魔法，就是激活脚本顺手改了提示符样式，专门提醒人“你现在的窗口在虚拟环境里”。

**由此推出 3 个你以后一定会用到的结论：**
1. **新开一个 PowerShell 窗口，必须重新激活！** 因为改 `PATH` 只改了旧窗口的内存，新开的窗口拿到的是系统原始 `PATH`。新手最常见报错 `No module named 'flask'`，八成就是新开窗口忘了 `.\.venv\Scripts\Activate.ps1`，直接敲了 `python app.py`，结果用了全局 Python！
2. **退出虚拟环境不用关窗口**：敲 `deactivate` 回车，它会把刚才塞进 PATH 的那一行撤掉，提示符上的 `(.venv)` 消失，恢复原状。
3. **为什么激活时报“禁止运行脚本”？**
   - `Activate.ps1` 后缀 `.ps1` 是 **PowerShell 脚本文件**（地位相当于 Linux 的 `.sh` 脚本）。
   - Windows 为了防止病毒网页下载一个 `.ps1` 病毒脚本让你双击运行，默认策略（`ExecutionPolicy`）禁止运行未签名脚本。
   - 我们执行的 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`：
     - `-Scope CurrentUser`：**只对当前 Windows 登录用户生效**（不需要去改整个机器所有用户的全局策略，不用管理员权限也能设）。
     - `RemoteSigned`：**你自己在本地写的脚本随便跑**（本地脚本无需签名）；只有从网上下载来的脚本才要求有正规数字签名。
     - 这是一次性设置，设完以后永久生效（除非手动改回去）。

---

## 四、`pip install` 与 `requirements.txt` —— Python 的“dnf 装包”

```powershell
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

| 部分 | 拆解 |
| --- | --- |
| `pip` | **Python 的包管理器**。地位和 Linux 的 `dnf`、手机的应用商店一模一样——负责从网上软件仓库下载包、**自动算出并安装这个包依赖的其他包**、并卸载/升级包。 |
| `install` | 安装。 |
| `-r requirements.txt` | `-r` 这里是“从文件读取”的意思（requirement file）：打开 `requirements.txt`，**按里面每一行写的包名和版本规则去安装**。 |
| `-i https://...` | `-i` = **index-url（索引地址，即去哪个仓库货架找包）**。Python 默认的官方仓库是国外的 `https://pypi.org/simple`（国内直连慢、容易超时），加 `-i` 临时改用国内镜像（清华、阿里云等）。 |

### 4.1 `requirements.txt` 里写了什么？为什么实际装了 16 个包？

打开你的 `requirements.txt`，其实只有 6 行：

```text
Flask>=3.0,<4            ← Flask 版本 >= 3.0 且 < 4.0（逗号=并且，锁在 3.x 大版本内，防止升到未来不兼容的 4.0）
Flask-SQLAlchemy>=3.1,<4 ← Flask 操作数据库的 ORM 插件（让你用 Python 类代替手写 SQL 语句）
Flask-Login>=0.6,<1      ← 登录状态管理插件（管 session、管“没登录不许看页面”）
PyMySQL>=1.1,<2          ← Python 连接 MySQL 用的驱动库（纯 Python 实现，不用装 C 驱动）
cryptography>=42         ← 密码学加密库（密码哈希、SSL/Token 等底层要用）
python-dotenv>=1.0       ← 自动读取项目里 `.env` 文件里的配置项
```

但装的时候日志里刷出了 16 个包，多出来的 10 个是什么？
是**依赖的依赖**！比如 Flask 自己运行需要网页模板引擎 `Jinja2`、底层 HTTP 工具 `Werkzeug`、命令行工具 `Click`；Jinja2 又依赖 `markupsafe`……pip 会自动顺着这些“包与包之间的关系网”**把所有需要的包一次性装齐**——这跟你刚才用 `dnf install mysql-server` 它自动给你装了 286 个包，是一模一样的机制！

**为什么网上下包要存 `.whl`（Wheel）？** 刚才日志里看到下载的都是 `flask-3.1.3-py3-none-any.whl`、`sqlalchemy-2.1.10-cp313-cp313-win_amd64.whl`：`.whl` 是 Python 的**编译好的安装包格式**（带版本号、适用平台标签），pip 下载下来直接解压到 `.venv\Lib\site-packages` 就完事，**不用在你电脑上现场编译 C 代码**，所以几秒钟就装完了。

### 4.2 你刚才遇到的 `from versions: none` 报错怎么理解？

报错原文：`ERROR: Could not find a version that satisfies the requirement Flask<4,>=3.0 (from versions: none)`

注意括号里的 **`from versions: none`**（可用版本列表为空）——意思是：**pip 根本没拿到货架上的商品目录**（`none` 表示“列表是空的，不是里面没有 Flask”）。原因是我们前面分析的：我运行命令的窗口带了 `HTTP_PROXY=127.0.0.1` 代理环境变量，而微软商店 Python 被 Windows 禁止连 `127.0.0.1`。**不是 Flask 不存在，也不是 Python 3.13 太新**，摘掉代理后 10 秒钟全部装好。

**运维经验速查表（以后 pip 报错对号入座）：**
| 报错关键字 | 真正含义 | 第一反应怎么做 |
| --- | --- | --- |
| `ModuleNotFoundError: No module named 'xxx'` | 当前这个 `python` 的环境里**没装** `xxx` 这个包 | 检查提示符有没有 `(.venv)`（是不是忘了激活）；激活后 `pip install xxx` |
| `from versions: none`（包名明明拼对了） | pip **连仓库都连不上**（代理错、DNS 错、网络被墙、镜像站故障） | 换镜像源 `-i https://mirrors.aliyun.com/pypi/simple/`，检查代理/VPN |
| `Read timed out` | 连上了但下载太慢超时 | 换国内镜像源 `-i`，或加 `--timeout 60` |
| `externally-managed-environment`（在 Linux 上常见） | Linux 系统说“别往系统 Python 里乱装 pip 包，请用虚拟环境” | 在 Linux 上建 `.venv` 并在里面装（**千万别用 `--break-system-packages` 硬装，会把系统自己的 Python 工具搞坏！**） |

---

## 五、为什么 `.venv/` 和 `opslab.db` 不能传到 GitHub？

打开你仓库里的 `.gitignore`（已经写好了）：
```gitignore
.env
.venv/
__pycache__/
*.db
instance/
```

`.gitignore` 是 Git 的“忽略名单”：**列在这里面的文件/目录，执行 `git add` 时 Git 会当它们不存在，不上传到 GitHub。**

为什么 `.venv` 这么重要，反而不传？
1. **太大**：里面装了完整的 Python 和一堆库，几十到几百 MB。GitHub 仓库是存代码的，传一堆二进制运行库会把仓库撑爆。
2. **不可跨平台、不可移植**：`.venv` 里的路径在你电脑上写死成了 `C:\Users\SDOLE9\...`，而且 `.exe` 是 **Windows 专用程序**——**把 Windows 的 `.venv` 原封不动拷到 Linux 服务器（app01）上是根本跑不起来的！**
3. **可以一键重建（关键思想）**：到了 Linux 服务器上，正确的做法是**把 `.venv` 删掉不管，在 Linux 上用 Linux 的 Python 重新建一个全新的 `.venv`，再根据 `requirements.txt` 重新 `pip install`**，就能得到一个一模一样的环境。

**这就是整个 IT 行业“环境交付”的核心逻辑：**
> 交付一个 Python 项目 = 交付 **源代码 + `requirements.txt`（依赖清单）+ `.env.example`（配置模板）**，而**不交付** `.venv` 和本机数据 `.db`。
> 以后面试官或同事 clone 你的仓库，只需要看 README 敲三行命令（建 venv → 装依赖 → 运行），就能在他自己电脑上跑起来——这就叫**可复现（Reproducible）**。

---

## 六、`python app.py` 启动时，代码里发生了什么？（对照你的真实 `app.py`）

> **【选读提示】**：如果你 **Python 零基础**，看到这里觉得像天书，**请立刻先停下这一节**，去按 [`docs/Python最小补课路线.md`](./Python最小补课路线.md) 花 1~2 天补完那 7 课（约 7~8 小时），再回来读第 6 节就会豁然开朗。前 5 节（PATH、venv、激活、pip、为什么不上传 `.venv`）你已经懂了，它们不受影响。

我们打开你项目里真实的 `app.py`，一段段对着讲：

### 6.1 启动入口与“工厂函数”

```python
app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
```

- **`create_app()`（应用工厂模式）**：它不干别的，专门负责把 Flask 应用这台“机器”的各个零件**组装**起来：
  1. `app.config.from_object(Config)`：去 `config.py` 里读配置。看 `config.py` 里的关键一行：
     ```python
     SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'opslab.db').as_posix()}")
     ```
     这句的意思是：**先去读环境变量（或 `.env` 文件）里有没有 `DATABASE_URL`；如果有，就用这个地址（比如 MySQL 地址）；如果没写（你现在就是没写），就用默认的本机文件数据库 `inspector/opslab.db`**。这就是“一套代码，改配置不换代码就能从 SQLite 切到 MySQL”的原理！
  2. `db.init_app(app)`、`login_manager.init_app(app)`：把数据库插件和登录插件挂到 app 上。
  3. `login_manager.login_view = "auth.login"`：告诉系统“**如果有人没登录就想看内部页面，把他踢回哪个地址去登录**”。（所以我测试时没登录访问 `/hosts` 返回 `302` 跳转，就是它干的！）
  4. `app.register_blueprint(...)` 三行注册三个**蓝图（Blueprint）**：
     - `auth_bp`（`auth.py`）：管登录/退出（`/login`、`/logout`）
     - `dashboard_bp`（`views/dashboard.py`）：管首页仪表盘统计
     - `hosts_bp`（`views/hosts.py`）：管主机管理增删改查（`/hosts`）
     - **为什么拆成蓝图？** 就像 Linux 不把全世界的配置都塞进一个文件，而是分门别类放不同目录一样：代码分了模块，你改“主机管理”只需要动 `views/hosts.py`，不会碰坏登录逻辑。以后 Phase 2 加“巡检任务”就再建一个 `views/tasks.py` 注册第四个蓝图即可。

- **`if __name__ == "__main__":`（Python 经典固定写法，必须懂）**
  - Python 里每个 `.py` 文件都有一个内置变量叫 `__name__`。
  - **当你直接敲 `python app.py` 运行时**，Python 把 `__name__` 的值设为字符串 `"__main__"`，所以 `if` 条件成立，执行里面的 `app.run(...)` 启动网站服务。
  - **当别人用 `import` 导入这个文件时**（比如后面我们用 Gunicorn 启动：`gunicorn "app:app"`，Gunicorn 是 `from app import app` 把里面那个 `app` 对象拿过来用），`__name__` 等于 `"app"`（模块名），**不等于 `"__main__"`**，所以**不会执行 `app.run`**，而是交给 Gunicorn 自己的服务器来跑 `app`！
  - 这就是为什么 `app.py` 里第 52 行要写一句独立的 `app = create_app()` 放在外面给 Gunicorn 用。**理解这一句，你到 Phase 2 部署 Gunicorn 时就不会困惑“为什么不用 python app.py 启动了”。**

### 6.2 数据库建表与初始账号（为什么你第一次运行就出现了数据库？）

```python
with app.app_context():
    db.create_all()
    ensure_admin()
```
- **`db.create_all()`**：它会去读 `models.py` 里定义的 9 个类（`User`、`Host`、`InspectTask` 等，每个类对应一张数据库表），到数据库里检查：**“哪张表还没有？没有我就按类的定义帮你建出来；已经有了就跳过。”**
  - 所以 `opslab.db` 这个文件**是你第一次运行 `python app.py` 时它自动生成的**，你并没有手动敲 SQL 建表。
  - 虽然 `v0.1` 只用 `users` 和 `hosts` 两张表，它把后面 v0.5、v1.0 要用的 7 张表也一并先建好了（我刚才查你的库，确认 9 张表全在）。
  - **重点：它不会清空已有数据！** 所以你关掉窗口明天再 `python app.py`，你昨天加的主机数据还在。

### 6.3 密码是怎么存的？（面试必考）

我刚直接查了你硬盘上的 `opslab.db` 文件，`users` 表里存的 `password_hash` 是：
```text
scrypt:32768:8:1$EYskp5a7...（后面还有一长串）
```
**它没有用明文存你的 `admin123`！** 看 `models.py` 里这三行：
```python
def set_password(self, raw: str) -> None:
    self.password_hash = generate_password_hash(raw)   # 注册/初始化：把明文变成哈希

def check_password(self, raw: str) -> bool:
    return check_password_hash(self.password_hash, raw) # 登录时：把你这次输入的密码算一遍去比对
```
- **存的是哈希，不是明文**：你输入 `admin123`，它用 **scrypt 算法**（前面那串 `32768:8:1` 是算法的强度参数，最后两段分别是**随机盐（salt）**和算出来的哈希值）算成一串固定长度的乱码存起来。
- **为什么要加盐（salt）？** 如果只是简单把 `admin123` 加密成哈希，所有用 `admin123` 的人算出来的乱码都一样，黑客拿一本“常见密码哈希字典”一扫就破。加了**每个用户随机生成的一小撮“盐”**混进去一起算，同样的密码存出来的哈希也完全不同，字典就失效了。
- **登录怎么验证？哈希是“单向不可逆”的（解不回原文）！** 它把你的 `admin123` 加上数据库里记着的那个盐**再算一遍哈希**，如果和存的那串乱码一模一样，说明密码对了。**它不存储密码原文，也就永远无法把哈希“解密”回密码。** 这就是面试被问“密码为什么不能存明文、为什么不能可逆加密”时的标准答案（数据库万一被人拖库了，黑客拿到的只是一堆不可逆的哈希，看不到用户真实密码）。

### 6.4 最后这句 `app.run(...)` 与运行窗口里的日志

```python
app.run(host="127.0.0.1", port=5000, debug=True)
```
三个参数讲清楚，全是干货：
- `host="127.0.0.1"`：**只允许这台电脑自己（本机浏览器）访问！**
  - 注意这和 Tomcat 默认监听 `*:8080` 不一样。如果你让同事或局域网另一台电脑访问你电脑的 `192.168.x.x:5000`，是**打不开**的——因为它只绑定在回环地址 `127.0.0.1` 上。
  - 为什么本地开发故意这样写？**安全！** 因为看下面 `debug=True` 的原因，本地开发服务器绝不能随便暴露给别人。
- `port=5000`：监听 5000 端口（Flask 惯例端口）。如果报 `Address already in use`（端口被占用），就是上次那个 `python app.py` 窗口还没关，还占着 5000 呢。
- `debug=True`：**开发调试模式**（两个效果，一好一险）：
  1. 好效果 ①：**改代码自动重启（热重载）**。你改一下 `views/hosts.py` 保存，终端会自动重启服务，不用手动关了再开。
  2. 好效果 ②：网页报错时，浏览器里直接显示**详细的报错代码行（堆栈信息）**，方便你改 bug。
  3. ⚠️ **安全红线**：`debug=True` 的报错页面里可能带交互式命令执行功能，**如果把它放到公网上且开着 debug，等于把服务器 Shell 直接送给黑客！** 所以正式部署上线时必须 `debug=False`，并且**不用 `app.run`**（它是 Flask 自带的简易开发服务器，处理并发能力差），而是换成 **`Gunicorn`**（生产级 WSGI 服务器，Phase 2 会讲）。

**以后你操作页面时，瞄一眼运行 `app.py` 的那个 PowerShell 窗口**，里面会不停刷这样的行：
```text
 * Running on http://127.0.0.1:5000
127.0.0.1 - - [24/Dec/2026 20:35:12] "GET /hosts HTTP/1.1" 200 -
127.0.0.1 - - [24/Dec/2026 20:35:15] "POST /hosts/create HTTP/1.1" 302 -
```
这就是 **HTTP 访问日志**，和你在 Nginx `/var/log/nginx/access.log` 里看到的一模一样：
- `"GET /hosts"` 或 `"POST /hosts/create"`：浏览器向哪个地址发了请求、用的什么方法（`GET` 一般是看页面/查询，`POST` 一般是提交表单/增删改数据）。
- 最后的 `200` 是状态码：正常返回页面；`302` 是“重定向跳转”（比如表单提交成功后跳回列表页，或者没登录被踢去登录页）；`404` 地址不存在；`500` 代码内部报错（**看到 500 立刻往上看终端里打出来的 Python 报错堆栈 Traceback，最后一行就是病因！**）。

> 小提示：用 `debug=True` 启动时，终端里有时会看到两行 `Running on http://127.0.0.1:5000`（一行带 `Restarting with stat`）。**这不是端口冲突，而是 Flask 自动重启器（reloader）启动了一个“监控文件变化的父进程”+ 一个“真正干活的子进程”，正常现象，别慌。**

---

## 七、SQLite（`opslab.db`）和 MySQL 到底有什么区别？（把 A2 串起来）

你在 `inspector/` 目录下能看到一个 `opslab.db` 文件，这就是你平台现在的“数据库”。

| 对比项 | **SQLite（现在的 `opslab.db`）** | **MySQL（你在 db01 上装的）** |
| --- | --- | --- |
| 它是怎么存在的 | **就是一个磁盘文件**，Python 直接打开读写这个文件 | **是一个独立的后台服务进程（`mysqld`）**，必须先用 `systemctl start mysqld` 启动它 |
| 有端口吗？ | **没有端口**，不走网络（不走 3306） | **监听 3306 端口**，客户端通过 TCP 网络连它 |
| 要建库建账号吗？ | 不用账号密码，能读文件就能读写它 | 要（所以你建了 `'opslab'@'192.168.100.%'` 账号和密码） |
| 并发与规模 | 适合**单机、单进程、轻量**场景（本地工具、测试、小软件） | 适合**多机器、多进程并发读写**的生产环境 |

**那既然 SQLite 这么省事，为什么后面还要切到 db01 的 MySQL？——这是一个真实的架构问题：**
到了 Phase 2，你的巡检平台要部署在 **app01 和 app02 两台服务器**上（为了高可用）：
- 如果 app01 用自己的 `opslab.db` 文件，app02 也用自己的 `opslab.db` 文件：
  - 运维人员在 app01 的网页上添加了一台新主机，数据写进了 **app01 本地的 `opslab.db`**。
  - 下一次刷新网页，负载均衡把请求转给了 **app02**，结果 app02 读的是它自己的空库——**你刚加的主机“凭空消失”了！**
- **解决办法**：让 app01 和 app02 上的平台都连接**同一个中央数据库**——就是你在 `db01`（`192.168.100.31:3306`）上建好的那个 `opslab` MySQL 库！
  - 只要两台机器都通过 `.env` 里的 `DATABASE_URL` 指向同一个 MySQL，**不管请求落到 app01 还是 app02，大家读写的是同一份数据**。

这一段逻辑如果能在面试里讲出来，就直接证明你理解“**为什么生产环境不用 SQLite、为什么要做数据库与应用分离（应用无状态、数据集中存储）**”——这恰恰是 Phase 1 → Phase 2 架构演进的核心考点！

---

## 八、自己动手做 4 个小实验，把上面原理变成肌肉记忆

下面 4 个实验都不会搞坏任何东西，强烈建议你做一遍，做完再补 Part B 的截图。

### 实验 1：亲眼看看“激活虚拟环境 = 改 PATH”

**新开一个** PowerShell 窗口（确认提示符前**没有** `(.venv)`，代表没激活）：

```powershell
where.exe python
python -m pip list
```

你会看到 `where.exe python` 列出的第一行是 WorkBuddy 的 Python，而且 `pip list` 里**没有 Flask**（或者和下面完全不同）。

接着在同一个窗口里激活虚拟环境，再敲一遍：

```powershell
cd "C:\Users\SDOLE9\Desktop\新建文件夹 (2)\opslab\inspector"
.\.venv\Scripts\Activate.ps1
where.exe python
python -m pip list
```

你会发现：
- `where.exe python` 的**第 1 行**瞬间变成了 `...\opslab\inspector\.venv\Scripts\python.exe`！（PATH 插队成功）
- `python -m pip list` 里出现了 `Flask 3.1.3`、`Flask-SQLAlchemy`、`PyMySQL` 等包！
- 最后敲 `deactivate` 再敲 `where.exe python`，第一行又变回 WorkBuddy 了。

### 实验 2：验证“关掉了重开，数据还在不在”（数据持久化）

1. 如果平台现在开着，在运行它的 PowerShell 窗口里按 **`Ctrl+C`** 停掉。
2. 确认在这个窗口里激活了环境（提示符有 `(.venv)`），再运行 `python app.py`。
3. 打开浏览器 `http://127.0.0.1:5000` 刷新——**服务重启了，但数据依然完好保存在 `opslab.db` 文件里。**
   原因：网页上的数据不是存在内存里，而是写进了磁盘上的 `opslab.db` 文件；重启只是重新启动进程、重新打开同一个文件。

### 实验 3：验证“新开的窗口没激活环境会报什么错”（体验经典报错）

保持刚才那个跑得好好的窗口继续开着（别关它）。**另外新开一个** PowerShell 窗口，不激活环境，直接试一句只读的 import 命令：

```powershell
cd "C:\Users\SDOLE9\Desktop\新建文件夹 (2)\opslab\inspector"
python -c "import flask"
```

你会看到红色报错 **`ModuleNotFoundError: No module named 'flask'`**！
然后在这个新窗口里执行 `.\.venv\Scripts\Activate.ps1` 激活，再跑一次 `python -c "import flask"`——**报错消失了，什么输出都没有就是成功！**

亲手经历一次这个报错再亲手修好它，比看十遍教程记得都牢。以后再看到 `ModuleNotFoundError`，你脑子第一反应就会是：“哦，我没进虚拟环境 / 这个环境里没装这个包。”

### 实验 4：完成 Part B 的正式验收 + 拍两张打卡图

回到你正在运行 `python app.py` 的窗口（如果刚才停了，记得用激活状态重新 `python app.py`）：

1. 浏览器打开 `http://127.0.0.1:5000/login`（如果已登录，可以先点退出登录再看登录页），按 `Win+Shift+S` 截图保存到 `opslab\docs\images\` 下，命名为 **`p1-inspector-login.png`**。
2. 用 `admin` / `admin123` 登录，进入「主机管理」→ 点「新增主机」（表单里各栏含义如下），添加三台主机：
   - **名称**：填 `lb01`（实际就是主机名）
   - **IP**：填 `192.168.100.11`
   - **SSH 端口**：默认就是 `22`，不用改
   - **环境**：选 `prod`（生产环境）
   - **SSH 用户**：默认就是 `ops`，不用改（Phase 0 我们配的就是 ops 用户密钥登录）
   - **负责人 / 备注**：选填，比如负责人填 `运维组`（要传公开截图，别填自己的私人手机号之类隐私），备注可以写 `负载均衡`、`应用节点`、`主数据库`
   - 依次同样方法再加 `app01`（`192.168.100.21`，备注 `应用节点`）和 `db01`（`192.168.100.31`，备注 `主数据库`），每次点「保存」。
3. 确保列表里显示这 3 条数据（页面上方统计卡片如果显示“主机总数 3”更好），框选页面截图保存为 **`p1-inspector-hosts.png`**。
4. 顺便试一下搜索框输入 `app` 能不能筛出 `app01`、点「编辑」改一下备注保存——但**改完记得确认三条主机都在**，别留着空表截图。

做完这 4 步，你的 Part B（巡检平台 v0.1）才算真正闭环了。
