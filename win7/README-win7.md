# Windows 7 SP1 x64 便携包

> 这是同一套网关代码在 Windows 7 上的构建方式，**业务代码零改动**。
> 差异只有三处：运行时换成 CPython 3.8.10、启动器加 UTF-8 与 CA 兜底、包里不放 `release-manifest.json`（自更新会把它换回跑不起来的 3.12）。
>
> 本文件讲**怎么构建与部署**；操作层面的完整手册（账号接入、API Key、客户端配置、运维、故障排查、验收清单）见 [`docs/win7-guide.md`](../docs/win7-guide.md)，便携包里对应 `WIN7-GUIDE.md`。

## 1. 为什么是 3.8

| 事实 | 后果 |
|---|---|
| CPython 3.9 起要求 Windows 8.1+，Win7 缺 `api-ms-win-core-path-l1-1-0.dll` | `python39.dll` / `python312.dll` 在 Win7 上加载即失败 |
| 3.8.10 是最后一个官方支持 Win7 SP1 的版本，也是最后一个带 Windows 二进制的 3.8 | 运行时选 3.8.10 embeddable（amd64） |
| 仓库既有便携包用 python-build-standalone 的 3.12.15 | Win7 包必须换掉 `python/`，其余文件一致 |
| embeddable 有 `python38._pth` 时进入 isolated 模式，脚本目录不进 `sys.path` | `_pth` 必须写 `..`（应用根目录），否则 `import wb_accounts` 直接失败 |

本项目**没有第三方依赖**，全部标准库；3.8.10 自带的 SQLite 3.35.5 与 OpenSSL 1.1.1k 覆盖网关用到的全部 SQL 与 TLS 能力。语法与语义层面已逐文件核对：仓库里 42 个运行时模块在 3.8 语法下全部解析通过，没有 `removeprefix` / `functools.cache` / `zoneinfo` / `asyncio.to_thread` / `TaskGroup` / `datetime.UTC` / `tomllib` 这类 3.9+ 名字。

## 2. Windows 7 前置补丁

| 补丁 | 作用 | 缺了会怎样 |
|---|---|---|
| SP1 | 基线 | — |
| **KB2999226**（或 vc_redist.x64 2015-2019） | Universal C Runtime | `python38.dll` 加载失败，`import ssl` 报找不到模块 |
| KB2533623 | `AddDllDirectory` | 官方 3.8 安装版布局下 `import ssl` 失败；embeddable 布局通常不受影响，装上无害 |
| KB4474419 / KB4490628 | SHA-2 签名支持 | 现代安装包校验失败 |
| KB931125（可选） | 根证书库更新 | 上游证书校验失败（也可用 `cacert.pem` 兜底，见 §4） |

装完跑一次：

```bat
check-win7-prereqs.bat
```

它按「解释器 → 模块 → 包结构 → 导入链与端口」四步给出结论，失败时直接指向对应的补丁。

## 3. 构建

在仓库根目录：

```bash
# 1) 取并校验 CPython 3.8.10 embeddable（MD5 与 python.org 公布值比对）
python release/win7_runtime.py fetch   --dest build/win7-runtime.zip

# 2) 解压到 python/ 并写入 python38._pth（python38.zip / . / ..）
python release/win7_runtime.py prepare --zip build/win7-runtime.zip --dest build/win7-runtime --force

# 3) 打 Win7 便携 ZIP（文件清单复用 release/portable.txt；
#    --version 省略时取 wb_proxy.py 里的 server_version）
python release/win7_release.py build \
    --tag v2.1.3-win7 \
    --runtime build/win7-runtime \
    --out dist/wb-proxy-v2.1.3-win7.zip
```

产物结构（与既有便携包同一层 `wb-proxy/`，但**没有** `release-manifest.json`）：

```
wb-proxy/
├─ wb_*.py  dashboard.html  pricing/  tools/wb-tls-bridge/  ...
├─ python/                     CPython 3.8.10 embeddable + python38._pth
├─ start-wb-proxy-win7.bat     静默启动（pythonw + 独立日志窗口）
├─ start-wb-proxy-win7-visible.bat   前台窗口，关窗即停
├─ start-wb-proxy-win7-lan.bat       监听 0.0.0.0（需 API Key）
├─ check-win7-prereqs.bat
├─ README-win7.md
└─ WIN7-RUNTIME.txt            运行时来源与 MD5，说明自更新为何关闭
```

同一 tag 两次构建字节一致（ZIP 时间戳固定为 `DEFAULT_EPOCH`，条目排序）。

## 4. 部署与首次启动

1. 解压到任意目录（不需要管理员权限，不写注册表）。
2. 双击 `check-win7-prereqs.bat`，四项全过再继续。
3. 双击 `start-wb-proxy-win7.bat`（静默）或 `start-wb-proxy-win7-visible.bat`（前台）。
4. 浏览器打开 `http://127.0.0.1:8788/`。Win7 上请用 Chrome 109 / Edge 109 / Firefox 115 ESR——面板用了 `async/await`、`??`、`?.`，IE11 打不开。

**TLS 兜底**：Windows 7 的根证书库停在 2020 年，新签发的上游证书可能校验失败。把一个 PEM 包命名为 `cacert.pem` 放在包根，启动器会自动设 `WB_CA_BUNDLE`，网关会把它**追加**到系统根之上（`wb_upstream_pool.ca_bundle_path()` / `shared_ssl_context()`），不会丢掉系统信任集。

## 5. 账号接入

| 路径 | Win7 可用 | 说明 |
|---|---|---|
| 面板「Login new account」浏览器 OAuth | ✅ | 不依赖桌面客户端 |
| 面板粘贴解码密钥 | ✅ | `wb_atrest.adopt_key()`，`source="manual"`，只留内存不落盘 |
| `--import-desktop` / 「回收密钥」 | ❌ | 需要运行中的 `workbuddy.exe` / `workbuddyai.exe`，桌面客户端不支持 Win7 |

## 6. 自更新为什么关闭

既有便携包的 `release-manifest.json` 带 `runtime` 段，自更新会把 `python/` 整体替换成 python-build-standalone 的 3.12 —— 在 Win7 上换完就再也起不来。Win7 包因此**不生成 manifest**：

- `wb_update_portable.available()` 找不到 manifest，返回 `False`，面板「安装更新」按钮不存在；
- 想再关掉每日版本检查，去面板「设置」取消勾选即可（`accounts/settings.json` 的 `update_check_enabled`）。

升级方式：用新 tag 的 Win7 包覆盖**应用层文件**（`wb_*.py`、`dashboard.html`、`pricing/` 等），`python/`、`accounts/`、`usage/` 保持不动。

## 7. 验收清单

| # | 项 | 判据 |
|---|---|---|
| 1 | `check-win7-prereqs.bat` | 四步全过，probe-only 返回 3 |
| 2 | `/health` | `{"ok": true, "crypto_ok": true}` |
| 3 | `/v1/models` | 200，模型条目齐全 |
| 4 | 面板 | Chrome 109 打开无 JS 报错，可登录 |
| 5 | 非流式对话 | 200，响应带 `usage` |
| 6 | 流式对话 | 末尾 `choices: []` 的 usage 尾帧 + `[DONE]` |
| 7 | 用量落盘 | `usage/usage.jsonl` 新增行，`usage/logs.sqlite3` 可打开 |
| 8 | 重启恢复 | 账号/用量/设置都在，无重复导入 |
| 9 | 静默模式 | pythonw 启动后无窗口、无任务栏项，`/health` 正常 |
| 10 | 更新冻结 | 面板无「安装更新」按钮，包根无 `release-manifest.json` |

PowerShell 2.0 兼容的探测写法（Win7 没有 `Invoke-WebRequest`）：

```powershell
(New-Object Net.WebClient).DownloadString('http://127.0.0.1:8788/health')
```

## 8. 故障排查

| 现象 | 原因 | 处置 |
|---|---|---|
| `python38.dll` 加载失败 / `import ssl` 报找不到模块 | 缺 UCRT | 装 KB2999226 或 vc_redist.x64 2015-2019 |
| `ModuleNotFoundError: No module named 'wb_accounts'` | `python38._pth` 少了 `..` | 重新 `prepare`，或手写三行：`python38.zip` / `.` / `..` |
| 日志里中文变乱码 / 进程被 `UnicodeEncodeError` 打死 | 控制台不是 UTF-8 | 用 `start-wb-proxy-win7.bat`（内含 `chcp 65001` 与 `PYTHONUTF8=1`），不要直接双击 `python.exe` |
| 上游 `certificate verify failed` | Win7 根证书库过期 | 装 KB931125，或放 `cacert.pem` 到包根 |
| 端口 8788 被占 | 已有实例在跑 | 换端口：`start-wb-proxy-win7.bat 8799`，或用 `restart-wb-proxy.bat` 先停 |

## 9. 已知限制

- 只支持 **x64**：`wb_atrest.py` 用 `ReadProcessMemory` 读客户端进程，指针宽度与进程位宽绑定，而客户端本身不支持 Win7。
- 3.8 已 EOL（2021-05 之后无安全更新）：默认只绑 `127.0.0.1`；LAN 模式务必先设 `WB_PROXY_KEY`。
- Windows 的 `SO_REUSEADDR` 允许两个进程绑同一端口，启动器的 `--probe-only` 前置检查就是为此保留的，不要绕过它直接跑 `python wb_proxy.py`。
- 面板依赖现代 JS，浏览器固定 Chrome/Edge 109 或 Firefox 115 ESR。

---

## English summary

The Windows 7 package is the same gateway with a different runtime: CPython 3.8.10
embeddable (the last release supporting Windows 7 SP1) instead of the bundled 3.12
build, a launcher that pins UTF-8 and an optional `WB_CA_BUNDLE`, and **no**
`release-manifest.json` — the self-updater would replace `python/` with a 3.12
build that cannot start on Windows 7. Build it with
`release/win7_runtime.py` + `release/win7_release.py`; the managed file list is
still `release/portable.txt`, so both packages ship the same application files.
