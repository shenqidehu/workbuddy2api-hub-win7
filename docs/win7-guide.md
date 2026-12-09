# WorkBuddy2API-Hub · Windows 7 完整使用手册

> 适用：Windows 7 SP1 x64 上的便携包（Release 资产 `wb-proxy-v2.1.3-win7.zip`）。
> 其他平台（Windows 10/11、macOS、Linux、Docker）看 [README](../README.md) 与 [user-guide.md](user-guide.md)。
> 只想尽快跑起来：跳到 [§4 首次启动](#4-首次启动)，五分钟内能到面板。

## 目录

1. [这个包是什么](#1-这个包是什么)
2. [系统要求与前置补丁](#2-系统要求与前置补丁)
3. [下载、校验与解压](#3-下载校验与解压)
4. [首次启动](#4-首次启动)
5. [账号接入](#5-账号接入)
6. [API Key 与权限](#6-api-key-与权限)
7. [客户端接入](#7-客户端接入)
8. [日常运维](#8-日常运维)
9. [数据、备份与迁移](#9-数据备份与迁移)
10. [升级与回滚](#10-升级与回滚)
11. [故障排查](#11-故障排查)
12. [安全建议](#12-安全建议)
13. [已知限制](#13-已知限制)
14. [附录](#14-附录)

---

## 1. 这个包是什么

WorkBuddy2API-Hub 是一个本地网关：把 WorkBuddy（国际版 `workbuddy.ai` / 国内版 `workbuddy.cn`）的多账号订阅，转成 OpenAI 兼容的本地 API，并带一个 Web 管理面板（账号池、请求日志、Token/积分透视、API Key 分发）。

Win7 包与上游 v2.1.3 的差别只有三处，业务代码完全一致：

| 差异 | 原因 |
|---|---|
| 运行时换成 **CPython 3.8.10 embeddable** | 3.9+ 在 Win7 上加载 `python3xx.dll` 即失败（缺 `api-ms-win-core-path-l1-1-0.dll`，Win8 组件） |
| 启动器固定 UTF-8 并支持 `cacert.pem` | 中文 Win7 控制台是 cp936，日志里非 ANSI 字符会 `UnicodeEncodeError`；Win7 根证书库停更于 2020 |
| **不含 `release-manifest.json`** | 自更新会按 manifest 把 `python/` 换成 3.12，换完在 Win7 上起不来 |

包内 75 个受管文件与上游 `release/portable.txt` 完全同源，所以功能清单与 [README](../README.md) 一致。

## 2. 系统要求与前置补丁

| 项 | 要求 | 不满足时 |
|---|---|---|
| 系统 | Windows 7 **SP1 x64**（32 位不支持） | `python38.dll` 位宽不匹配 |
| 运行库 | **KB2999226**（Universal C Runtime）或 vc_redist.x64 2015-2019 | `python38.dll` 加载失败、`import ssl` 报找不到模块 |
| 可选 | KB2533623（`AddDllDirectory`） | 官方 3.8 安装版布局下 `import ssl` 失败；本包是 embeddable 布局，通常不需要 |
| 可选 | KB4474419 / KB4490628（SHA-2 签名） | 现代安装包签名校验失败 |
| 可选 | KB931125（根证书更新） | 上游证书校验失败（也可用 `cacert.pem` 兜底） |
| 浏览器 | Chrome 109 / Edge 109 / Firefox 115 ESR | IE11 打不开面板（面板用 `async/await`、`??`、`?.`） |
| 磁盘 | ≥ 200 MB（运行时 40 MB + 程序 20 MB + 日志/缓存增长） | 日志写失败 |

判断补丁是否装好，装完直接跑 §4 的第 1 步；`check-win7-prereqs.bat` 会明确指出缺哪一项。

## 3. 下载、校验与解压

从 Release 下载两个文件：

- `wb-proxy-v2.1.3-win7.zip`
- `wb-proxy-v2.1.3-win7.zip.sha256`

校验（Win7 自带 PowerShell 2.0 可用）：

```powershell
$zip = "D:\wb-proxy-v2.1.3-win7.zip"
$expected = (Get-Content "$zip.sha256") -split '\s+' | Select-Object -First 1
$actual = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
if ($actual -ne $expected) { "校验失败：$actual" } else { "校验通过" }
```

解压到**路径不含空格与括号**的目录（例如 `D:\wb-proxy-win7\`）。含括号的路径会让部分 `.bat` 的 `if exist` 判断出问题。

Win7 的 PowerShell 2.0 没有 `Expand-Archive`，用资源管理器右键「全部解压缩」，或用 COM：

```powershell
$sh = New-Object -ComObject Shell.Application
$sh.NameSpace("D:\wb-proxy-win7").CopyHere($sh.NameSpace("D:\wb-proxy-v2.1.3-win7.zip").Items(), 16)
```

解压后应看到一层 `wb-proxy\` 目录，里面是：

```
wb-proxy\
├─ wb_proxy.py  dashboard.html  wb_*.py         程序本体
├─ python\                                      CPython 3.8.10 + python38._pth
├─ pricing\  catalog\  tools\wb-tls-bridge\     价格快照、模型目录、可选 TLS 桥
├─ accounts\  usage\                            首次启动时自动创建（数据面）
├─ start-wb-proxy-win7.bat                      静默启动（推荐）
├─ start-wb-proxy-win7-visible.bat              前台窗口，关窗即停
├─ start-wb-proxy-win7-lan.bat                  局域网模式（监听 0.0.0.0）
├─ check-win7-prereqs.bat                       前置检查
├─ README-win7.md                               部署速查
├─ WIN7-GUIDE.md                                本文档
└─ WIN7-RUNTIME.txt                             运行时来源与 MD5
```

## 4. 首次启动

### 第 1 步：前置检查

双击 `check-win7-prereqs.bat`。它按四步给结论：

```
[1/4] interpreter        → python 3.8.10
[2/4] modules            → imports ok / openssl / sqlite / pbkdf2 bytes
[3/4] package shape      → _pth present / no manifest / cacert 状态
[4/4] import chain       → ok: import chain works and port 8788 is free
```

四项全过再继续。任何一项失败，脚本会把对应的补丁名打出来。

### 第 2 步：启动

- **静默模式（推荐）**：双击 `start-wb-proxy-win7.bat`。服务在后台（`pythonw`，无窗口、无任务栏项），另开一个日志窗口；**关掉日志窗口不会停服务**。
- **前台模式**：双击 `start-wb-proxy-win7-visible.bat`。控制台跟着服务，**关窗即停**，适合排查问题。

启动器会先用 `--probe-only` 检查端口：返回 3 表示端口空闲、可以启动；返回 0 表示已有一个实例在跑，此时不会重复启动。

### 第 3 步：打开面板

浏览器访问 <http://127.0.0.1:8788/>。

- 默认面板密码：`admin`
- **第一件事是改密码**：设置 → 安全 → 面板密码

### 第 4 步：确认健康状态

```powershell
(New-Object Net.WebClient).DownloadString('http://127.0.0.1:8788/health')
```

期望看到 `"ok": true` 与 `"crypto_ok": true`。`crypto_ok: false` 说明解释器缺 `pbkdf2_hmac`（UCRT/OpenSSL 没到位），面板登录会一直失败。

## 5. 账号接入

Win7 上有两条可用路径，都**不依赖 WorkBuddy 桌面客户端**：

### 路径 A：浏览器 OAuth（推荐）

1. 面板 → 账号页 → 「+ 添加账号 (OAuth)」
2. 在弹出的官方登录页完成授权
3. 回调落到本机端口，账号自动入库

### 路径 B：手工粘贴解码密钥

面板 → 账号页 → 「回收密钥」弹窗里的输入框，粘贴一次解码密钥即可。密钥只留在网关进程内存，不落盘、不写日志，并且要先过 keyblob 自检（`protectorKeyId` 对得上、能解出 32 字节主密钥）才生效。

### 不可用路径

`--import-desktop` 与面板的「从桌面端回收密钥」需要运行中的 `workbuddy.exe` / `workbuddyai.exe` 进程，而 WorkBuddy 桌面客户端不支持 Win7。这两条在 Win7 上没有对象，用上面两条替代。

### 多账号与代理槽

- 一个账号 = `accounts\` 下一个 JSON 文件；面板支持批量导入导出、分组、备注、启用/停用
- 「设置 → 代理」可按需配置 HTTP/SOCKS5 出口槽（支持账号密码），并把账号绑定到槽位；绑定后该账号的身份请求与出站调用都走这个代理

## 6. API Key 与权限

面板 →「设置 → API Key」可创建多个独立 Key，每个 Key 可以：

| 能力 | 说明 |
|---|---|
| 出口绑定 | 固定走国际版、国内版或 CodeArts |
| 模型限制 | 通配符白名单（如 `deepseek*`、`gpt-6-astra`），越权请求本机直接 400 |
| 账号白名单 | 限定该 Key 只能调度哪些账号 |
| 并发上限 | Key 级 `concurrency_limit`，与全局槽位共用 `WB_CHAT_SLOT_WAIT` 预算 |
| 用量透视 | 看板按 Key 独立统计调用次数、Token、缓存命中与积分 |

没有 Key 时网关只绑 `127.0.0.1` 并且不校验 Bearer；一旦面板里建了 Key，`/v1/*` 就只认这些 Key。局域网模式（`--lan`）会强制要求 Key。

## 7. 客户端接入

- **Base URL**：`http://127.0.0.1:8788/v1`（局域网为 `http://<局域网IP>:8788/v1`）
- **API Key**：面板「设置 → API Key」里创建的那个
- **模型名**：`GET /v1/models` 返回的任意 ID（如 `deepseek-v4.1-flash`、`gpt-6-astra`、`hy3`）

### curl

```bat
curl http://127.0.0.1:8788/v1/chat/completions ^
  -H "Authorization: Bearer 你的Key" ^
  -H "Content-Type: application/json" ^
  -d "{\"model\":\"deepseek-v4.1-flash\",\"messages\":[{\"role\":\"user\",\"content\":\"你好\"}]}"
```

### Python（openai 官方 SDK）

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8788/v1", api_key="你的Key")
print(client.chat.completions.create(
    model="deepseek-v4.1-flash",
    messages=[{"role": "user", "content": "你好"}],
).choices[0].message.content)
```

### Codex CLI / Responses API

```bash
export OPENAI_BASE_URL="http://127.0.0.1:8788/v1"
export OPENAI_API_KEY="你的Key"
```

`/v1/responses` 是 Codex 用的协议端点；长会话的 `compaction_trigger` 由网关自己完成摘要，不依赖上游支持。

### Claude Code / Anthropic Messages（实验性，默认关闭）

```bash
# 网关端设 WB_ENABLE_ANTHROPIC_MESSAGES=1 后重启，再配客户端：
export ANTHROPIC_BASE_URL="http://127.0.0.1:8788"
export ANTHROPIC_API_KEY="你的Key"
```

默认关闭的原因：上游 prompt 缓存按账号存放，长会话命中率低时单次消耗会明显高于预期。

### 局域网共享

1. 设好 Key：`set WB_PROXY_KEY=你的Key`，或先在面板建 Key
2. 双击 `start-wb-proxy-win7-lan.bat`
3. 首次可能需要放行防火墙（管理员运行一次 `allow-firewall.bat`）
4. 其他设备用 `http://<这台机器的IP>:8788/v1`

## 8. 日常运维

| 操作 | 做法 |
|---|---|
| 换端口 | `start-wb-proxy-win7.bat 8799` |
| 停止（静默模式） | 面板电源按钮，或运行 `restart-wb-proxy.bat`（会先停旧的再起新的） |
| 看实时日志 | 静默模式自带日志窗口；关掉后用 `python\python.exe console_tail.py --port 8788` 重新打开 |
| 看历史日志 | 面板「日志」，或 `usage\logs.sqlite3`（SQLite 3 格式） |
| 开机自启 | 见下方 NSSM 或计划任务 |
| 改数据目录 | `--accounts-dir D:\wb-data\accounts --usage-dir D:\wb-data\usage` |

### 开机自启（NSSM，推荐）

```bat
nssm install wb-proxy "D:\wb-proxy-win7\wb-proxy\python\python.exe" "D:\wb-proxy-win7\wb-proxy\wb_proxy.py --port 8788"
nssm set wb-proxy AppDirectory "D:\wb-proxy-win7\wb-proxy"
nssm set wb-proxy AppEnvironmentExtra PYTHONUTF8=1 PYTHONIOENCODING=utf-8
nssm set wb-proxy Start SERVICE_AUTO_START
nssm start wb-proxy
```

NSSM 2.24 支持 Win7。不想装第三方工具就用计划任务：

```bat
schtasks /create /tn "wb-proxy" /tr "\"D:\wb-proxy-win7\wb-proxy\python\pythonw.exe\" \"D:\wb-proxy-win7\wb-proxy\wb_proxy.py\" --port 8788" /sc onlogon /rl highest
```

## 9. 数据、备份与迁移

数据都在两个目录，和运行时无关，跨版本通用：

| 路径 | 内容 | 备份优先级 |
|---|---|---|
| `accounts\` | 账号凭证、面板密码、设置、API Key | **最高**（丢了要重新授权） |
| `usage\` | `usage.jsonl` 请求记录、`logs.sqlite3` 运行日志、聚合缓存 | 中（丢了只是历史） |
| `catalog\` `media\` | 模型目录缓存、生图/生视频产物 | 低（可重建） |

备份（停服务后执行最稳）：

```bat
robocopy "D:\wb-proxy-win7\wb-proxy\accounts" "E:\backup\wb\accounts" /MIR
robocopy "D:\wb-proxy-win7\wb-proxy\usage"    "E:\backup\wb\usage"    /MIR
```

迁移到另一台机器：解压同一个包 → 把 `accounts\` 与 `usage\` 覆盖过去 → 启动。

## 10. 升级与回滚

Win7 包**不参与自更新**（面板没有「安装更新」按钮，因为包里没有 `release-manifest.json`）。升级是手动覆盖应用层：

1. 停服务
2. 备份 `accounts\`、`usage\`
3. 从新 Release 解压，把 `wb_*.py`、`dashboard.html`、`pricing\`、`catalog\`、`tools\` 覆盖到旧目录
4. **不要覆盖** `python\`（新包的运行时是 3.12，Win7 上起不来）
5. 启动，跑一遍 §14 的验收清单

回滚：把备份的 `accounts\` / `usage\` 放回，应用层文件换回旧版即可。

## 11. 故障排查

| 现象 | 原因 | 处置 |
|---|---|---|
| 双击启动器窗口一闪而过 | 缺运行时或路径含括号 | 用 `start-wb-proxy-win7-visible.bat` 看报错；把目录改成 `D:\wb-proxy-win7\` |
| `python38.dll` 加载失败 | 缺 UCRT | 装 KB2999226 或 vc_redist.x64 2015-2019 |
| `import ssl` 报找不到模块 | 缺 UCRT / 缺 KB2533623 | 同上；embeddable 布局通常只需 UCRT |
| `ModuleNotFoundError: No module named 'wb_accounts'` | `python\python38._pth` 少了 `..` | 该文件应为三行：`python38.zip` / `.` / `..` |
| 日志中文乱码 | 控制台不是 UTF-8 | 用 `start-wb-proxy-win7.bat`，别直接双击 `python.exe` |
| 进程被 `UnicodeEncodeError` 打死 | 同上 | 同上 |
| 上游 `certificate verify failed` | Win7 根证书库过期 | 装 KB931125，或把 PEM 存为 `cacert.pem` 放包根后重启 |
| 面板打不开 / 白屏 | 浏览器太旧 | Chrome 109 / Edge 109 / Firefox 115 ESR |
| 面板登录一直失败 | `crypto_ok: false` | 看 `/health`；装 UCRT 后重启 |
| 启动提示端口被占 | 已有实例 | 换端口 `start-wb-proxy-win7.bat 8799`，或 `restart-wb-proxy.bat` |
| 请求 401 / 403 | Key 不对、账号 token 过期 | 面板看账号状态；必要时重新授权 |
| 请求 400 / code `11-128` | 上游对客户端身份的拦截 | 按 [TROUBLESHOOTING-11-128.md](TROUBLESHOOTING-11-128.md) 收集对照，别急着轮换账号 |
| 局域网设备连不上 | 防火墙 | 管理员运行 `allow-firewall.bat` |

需要更细的定位：`python\python.exe wb_proxy.py --port 8788` 前台跑，日志直接打屏。

## 12. 安全建议

- 默认只绑 `127.0.0.1`，这是本地网关的正确姿态；确实要共享再开 LAN 模式，并**先设 Key**
- 面板密码第一次登录就改掉；面板与 API Key 是两套凭据，别复用
- 不要把 8788 直接映射到公网；需要远程访问就套反向代理 + TLS，并限制来源 IP
- 账号凭证在 `accounts\`，属于敏感数据：备份加密存放，不要提交到任何仓库
- 3.8 已 EOL（2021-05 后无安全更新），这是 Win7 的固有限制；把暴露面压到最小

## 13. 已知限制

| 限制 | 说明 |
|---|---|
| 仅 x64 | `wb_atrest.py` 用 `ReadProcessMemory` 读客户端进程，指针宽度与进程位宽绑定；客户端本身也不支持 Win7 |
| 无自更新 | 包里没有 manifest，升级靠覆盖应用层文件（§10） |
| 无「从桌面端回收密钥」 | 需要运行中的 WorkBuddy 客户端；用 OAuth 或手工粘贴替代 |
| 运行时 3.8.10 | 无安全更新；SQLite 3.35.5 / OpenSSL 1.1.1k 覆盖本项目全部用法 |
| 浏览器有下限 | Chrome/Edge 109、Firefox 115 ESR |
| 上游链路未在本机验证 | 端到端需要账号 token；Win7 实机行为按 §14 清单过一遍 |

## 14. 附录

### A. 命令行参数

```text
--info PATH              导入 WorkBuddy *.info 凭据文件
--host HOST              监听地址（默认 127.0.0.1）
--port PORT              监听端口（默认 8788）
--lan                    监听 0.0.0.0 并强制 API Key
--api-key KEY            要求 /v1/* 携带该 Bearer
--system-prompt TEXT     请求没带 system 时注入的内容（上游必需）
--user-agent UA          覆盖出站 UA（默认镜像官方客户端）
--usage-dir DIR          usage 目录（默认 ./usage）
--accounts-dir DIR       accounts 目录（默认 ./accounts）
--import-desktop         导入桌面端凭据后退出（Win7 无客户端，不可用）
--panel-password PWD     启动时设置面板密码（默认 admin）
--probe-only             只探测端口：0 = 已有实例在跑，3 = 端口空闲
```

### B. 常用环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `PORT` / `HOST` | `8788` / `127.0.0.1` | 监听地址与端口 |
| `WB_PROXY_KEY` / `API_KEY` | 自动生成 | 初始 API Key |
| `WB_CA_BUNDLE` | 留空 | 私有/自签根证书 PEM，**追加**到系统根之上（启动器在包根发现 `cacert.pem` 时自动设置） |
| `WB_MAX_PAYLOAD_BYTES` | `16777216` | 单请求体上限（1–256 MB） |
| `WB_CHAT_SLOT_WAIT` | `30` | 并发槽位等待秒数 |
| `WB_ENABLE_ANTHROPIC_MESSAGES` | `0` | 是否开启实验性 Anthropic Messages |
| `WB_DEPLOY_MODE` | `lan` | 部署模式（`lan` / `local` / `public`） |
| `WB_RECENT_FILTER_SCAN` | `20000` | 请求列表筛选回扫行数上限 |
| `WB_UPSTREAM_POOL_IDLE` | `90` | 上游连接池空闲回收秒数 |
| `PYTHONUTF8` / `PYTHONIOENCODING` | 启动器设为 `1` / `utf-8` | 控制台编码；手动启动时请一并设置 |

### C. 主要 API 端点

| 接口 | 方法 | 端点 |
|---|---|---|
| 聊天补全 | `POST` | `/v1/chat/completions` |
| 交互式响应（Codex） | `POST` | `/v1/responses` |
| 模型目录 | `GET` | `/v1/models` |
| 生图 | `POST` | `/v1/images/generations` |
| 生视频 | `POST` | `/v1/videos` |
| 视频状态 / 产物 | `GET` | `/v1/videos/<id>`、`/v1/videos/<id>/content` |
| Anthropic Messages | `POST` | `/v1/messages`（需 `WB_ENABLE_ANTHROPIC_MESSAGES=1`） |
| 健康检查 | `GET` | `/health` |

### D. 验收清单（升级后或首次部署跑一遍）

| # | 项 | 判据 |
|---|---|---|
| 1 | `check-win7-prereqs.bat` | 四步全过，probe 返回 3 |
| 2 | `/health` | `ok: true`、`crypto_ok: true` |
| 3 | `/v1/models` | 200，模型条目齐全 |
| 4 | 面板 | Chrome 109 打开无 JS 报错，可登录 |
| 5 | 非流式对话 | 200，响应带 `usage` |
| 6 | 流式对话 | 末尾 `choices: []` 的 usage 尾帧 + `[DONE]` |
| 7 | 用量落盘 | `usage\usage.jsonl` 新增行，`usage\logs.sqlite3` 可打开 |
| 8 | 重启恢复 | 账号/用量/设置都在，无重复导入 |
| 9 | 静默模式 | 无窗口、无任务栏项，`/health` 正常 |
| 10 | 更新冻结 | 面板无「安装更新」按钮，包根无 `release-manifest.json` |

### E. 相关文档

- [README](../README.md)：功能总览与版本记录
- [user-guide.md](user-guide.md)：上游完整用户手册（面板每一项、任务系统、媒体生成）
- [TROUBLESHOOTING-11-128.md](TROUBLESHOOTING-11-128.md)：上游身份拦截的定位流程
- [win7/README-win7.md](../win7/README-win7.md)：Win7 包的构建方式与约束
