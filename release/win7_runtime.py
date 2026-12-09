#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows 7 portable runtime (CPython 3.8.10 embeddable).

为什么不是包里那份 3.12：CPython 3.9 起要求 Windows 8.1+，Win7 上加载
`python39.dll` / `python312.dll` 会直接报缺 `api-ms-win-core-path-l1-1-0.dll`
（Win8 才有的 API set）。3.8.10 是最后一个官方支持 Win7 SP1 的版本，也是最后
一个带 Windows 二进制分发的 3.8，所以 Win7 便携包换用官方 embeddable 包。

两个必须处理的差异：

  * embeddable 存在 `python38._pth` 时进入 isolated 模式，**脚本所在目录不会
    进 `sys.path`**。不把应用根目录写进 `_pth`，`python wb_proxy.py` 会以
    `ModuleNotFoundError: No module named 'wb_accounts'` 结束。`pth_text()`
    写的是相对 `_pth` 所在目录的路径，默认 `..` 即包根。
  * Win7 上没有 UCRT（`api-ms-win-crt-*.dll`）时 `python38.dll` 加载失败，
    这是 OS 前置补丁 KB2999226 / vc_redist 2015-2019 的事，`verify()` 只负责
    把"运行时文件齐不齐"与"这台机器能不能 import ssl/sqlite3"分开报告。

    python release/win7_runtime.py fetch   --dest win7-runtime.zip
    python release/win7_runtime.py prepare --zip win7-runtime.zip --dest python
    python release/win7_runtime.py verify  --root python

`prepare` 是确定性的：同一个 ZIP 解出来的树一致，`_pth` 由本模块写入而不是
依赖 ZIP 里那份 79 字节的原件。
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile

# ---- pinned release input -------------------------------------------------
#
# 与 release/portable_runtime.py 同一个口径：发行资产必须能只凭 tag 复现，
# 所以运行时是带校验和的固定下载，不是"维护者本机恰好有什么"。python.org 的
# embeddable 包不带签名链，MD5 就是 python.org 下载页公布的那个值。
WIN7_PYTHON_VERSION = "3.8.10"
WIN7_ASSET = "python-3.8.10-embed-amd64.zip"
WIN7_URL = "https://www.python.org/ftp/python/%s/%s" % (WIN7_PYTHON_VERSION, WIN7_ASSET)
WIN7_MD5 = "3acb1d7d9bde5a79f840167b166bb633"

# `_pth` 的文件名由解释器版本决定，写死比猜文件名安全。
PTH_NAME = "python38._pth"

# 解压后必须存在的文件。这份清单是"这个运行时能不能跑网关"的最小答案：
#   python.exe / pythonw.exe      启动器与静默模式
#   python38.dll / python38.zip   解释器本体与标准库
#   _ssl.pyd + libssl/libcrypto   上游 HTTPS（缺了 import ssl 就失败）
#   _sqlite3.pyd + sqlite3.dll    usage/logs.sqlite3
#   _hashlib.pyd + _ctypes.pyd    面板密码 PBKDF2、Win32 调用
#   vcruntime140*.dll             解释器依赖的 CRT
REQUIRED_FILES = (
    "python.exe",
    "pythonw.exe",
    "python38.dll",
    "python38.zip",
    "python3.dll",
    "python.cat",
    "LICENSE.txt",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "_ssl.pyd",
    "_hashlib.pyd",
    "_socket.pyd",
    "_sqlite3.pyd",
    "_ctypes.pyd",
    "_asyncio.pyd",
    "_overlapped.pyd",
    "_queue.pyd",
    "_multiprocessing.pyd",
    "_decimal.pyd",
    "_elementtree.pyd",
    "_bz2.pyd",
    "_lzma.pyd",
    "select.pyd",
    "unicodedata.pyd",
    "pyexpat.pyd",
    "winsound.pyd",
    "_msi.pyd",
    "libcrypto-1_1.dll",
    "libssl-1_1.dll",
    "libffi-7.dll",
    "sqlite3.dll",
    PTH_NAME,
)

# 运行时探测：只在能执行这个 exe 的机器上跑（构建机可能是 Linux）。
PROBE = ("import sys, ssl, sqlite3, hashlib\n"
         "print(sys.version.split()[0])\n"
         "print(ssl.OPENSSL_VERSION)\n"
         "print(sqlite3.sqlite_version)\n"
         "print(len(hashlib.pbkdf2_hmac('sha256', b'a', b'b', 1000)))\n")


def pth_text(app_dir=".."):
    """`_pth` 内容：标准库 ZIP、运行时目录本身、应用根目录。

    三行缺一不可。`.`
    是 `python38.zip` 之外的标准库搜索兜底；`app_dir` 让 `import wb_*`
    找到包根下的模块，相对的是 `_pth` 所在目录（即 `python/`）。
    """
    return "python38.zip\n.\n%s\n" % app_dir


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(dest, url=WIN7_URL, expect_md5=WIN7_MD5, timeout=120):
    """下载固定版本的 embeddable 包并校验 MD5；不匹配时删掉半成品再报错。"""
    import urllib.request

    dest = os.path.abspath(dest)
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    if os.path.isfile(dest) and md5(dest) == expect_md5:
        return dest
    tmp = dest + ".part"
    # 默认的 Python-urllib UA 会被一部分 CDN 当成爬虫挡掉，这里显式声明。
    req = urllib.request.Request(url, headers={
        "User-Agent": "workbuddy2api-hub-win7-build/%s" % WIN7_PYTHON_VERSION})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as fh:
        shutil.copyfileobj(resp, fh)
    got = md5(tmp)
    if got != expect_md5:
        os.remove(tmp)
        raise SystemExit("%s 的 MD5 不匹配：期望 %s，实际 %s"
                         % (os.path.basename(url), expect_md5, got))
    os.replace(tmp, dest)
    return dest


def prepare(zip_path, dest, app_dir="..", force=False):
    """把 embeddable ZIP 解到 `dest` 并写入 `_pth`，返回落盘的文件名列表。

    `force` 只控制"目标目录已有内容时要不要清空"，不清空会把上一次残留的
    `.pyd` 混进来，而 `verify()` 只查存在性、查不出多出来的东西。
    """
    zip_path = os.path.abspath(zip_path)
    dest = os.path.abspath(dest)
    if not os.path.isfile(zip_path):
        raise SystemExit("找不到运行时 ZIP：%s" % zip_path)
    if os.path.isdir(dest) and os.listdir(dest):
        if not force:
            raise SystemExit("目标目录非空：%s（加 --force 覆盖）" % dest)
        shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)
    names = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            # 防穿越：ZIP 里的相对路径不许带 .. 或盘符。
            rel = info.filename.replace("\\", "/")
            if rel.startswith("/") or ".." in rel.split("/"):
                raise SystemExit("运行时 ZIP 里有非法路径：%s" % info.filename)
            target = os.path.join(dest, *rel.split("/"))
            os.makedirs(os.path.dirname(target) or dest, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            names.append(rel)
    with open(os.path.join(dest, PTH_NAME), "w", encoding="ascii", newline="\n") as fh:
        fh.write(pth_text(app_dir))
    if PTH_NAME not in names:
        names.append(PTH_NAME)
    return sorted(names)


def verify(root, probe=True):
    """校验运行时目录，返回 {version, openssl, sqlite, pth, files}。

    缺文件时一次性把缺的列全（而不是第一个就抛），因为这里最常见的现场是
    "解压被中断"——只报一个名字会让人反复重试。
    """
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise SystemExit("运行时目录不存在：%s" % root)
    missing = [name for name in REQUIRED_FILES
               if not os.path.isfile(os.path.join(root, name))]
    if missing:
        raise SystemExit("运行时缺文件：%s" % ", ".join(missing))
    pth_path = os.path.join(root, PTH_NAME)
    with open(pth_path, encoding="ascii", errors="replace") as fh:
        lines = [line.strip() for line in fh if line.strip()]
    if "python38.zip" not in lines or "." not in lines or ".." not in lines:
        raise SystemExit("%s 内容不对：需要 python38.zip / . / ..，实际 %r"
                         % (PTH_NAME, lines))
    info = {
        "version": WIN7_PYTHON_VERSION,
        "pth": lines,
        "files": sum(len(filenames) for _d, _s, filenames in os.walk(root)),
        "openssl": "",
        "sqlite": "",
    }
    exe = os.path.join(root, "python.exe")
    if probe and os.name == "nt" and os.path.isfile(exe):
        out = subprocess.run([exe, "-c", PROBE], capture_output=True, text=True,
                             timeout=60)
        if out.returncode != 0:
            raise SystemExit("运行时自检失败：%s" % (out.stderr.strip() or out.stdout))
        lines = [line.strip() for line in out.stdout.splitlines() if line.strip()]
        if len(lines) < 4:
            raise SystemExit("运行时自检输出不完整：%r" % lines)
        info["version"], info["openssl"], info["sqlite"] = lines[0], lines[1], lines[2]
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description="Windows 7 portable runtime (CPython 3.8.10)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_fetch = sub.add_parser("fetch", help="下载并校验 embeddable ZIP")
    p_fetch.add_argument("--dest", required=True)
    p_fetch.add_argument("--url", default=WIN7_URL)
    p_fetch.add_argument("--md5", default=WIN7_MD5)

    p_prep = sub.add_parser("prepare", help="解压 ZIP 并写 python38._pth")
    p_prep.add_argument("--zip", required=True, dest="zip_path")
    p_prep.add_argument("--dest", required=True)
    p_prep.add_argument("--app-dir", default="..",
                        help="应用根目录相对 python/ 的路径（默认 ..）")
    p_prep.add_argument("--force", action="store_true")

    p_verify = sub.add_parser("verify", help="校验运行时目录")
    p_verify.add_argument("--root", required=True)
    p_verify.add_argument("--no-probe", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "fetch":
        path = fetch(args.dest, url=args.url, expect_md5=args.md5)
        print(path)
    elif args.cmd == "prepare":
        names = prepare(args.zip_path, args.dest, app_dir=args.app_dir, force=args.force)
        print("prepared %d files -> %s" % (len(names), os.path.abspath(args.dest)))
    else:
        info = verify(args.root, probe=not args.no_probe)
        print("python %s | %s | sqlite %s | %d files | _pth %s"
              % (info["version"], info["openssl"] or "(not probed)",
                 info["sqlite"] or "(not probed)", info["files"],
                 " / ".join(info["pth"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
