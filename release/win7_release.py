#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows 7 portable ZIP.

与 `release/release_tools.py` 的 portable 资产同源，只换两件事：

  * 运行时是 CPython 3.8.10 embeddable（`release/win7_runtime.py`），因为
    Win7 加载不了 3.9+ 的 `python3xx.dll`；
  * **不带 `release-manifest.json`**。自更新按 manifest 的 `runtime` 段把
    `python/` 整体换成 python-build-standalone 的 3.12，换完在 Win7 上直接
    起不来。没有 manifest，`wb_update_portable.available()` 返回 False，
    面板的「安装更新」按钮也就不存在 —— 这是刻意的：Win7 包的升级路径是
    "覆盖应用层文件"，不是"一键更新"。

文件清单仍然读 `release/portable.txt`，不另立一份"哪些文件属于发行版"的
答案：两份清单迟早会漂移，而漏一个 `wb_*.py` 就是启动即崩。

    python release/win7_release.py build \
        --version 2.1.3 --tag v2.1.3-win7 \
        --runtime build/win7-runtime --out dist/wb-proxy-v2.1.3-win7.zip
"""
import argparse
import os
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import release_tools  # noqa: E402
import win7_runtime  # noqa: E402

# `win7/` 下的这些文件平铺进包根：用户解压后双击的就是它们，不该再点一层
# 目录。名字与根目录既有的 start-wb-proxy*.bat 区分开，两套启动器可以共存。
# 每项是 (仓库内路径, 包内文件名)：文档统一叫 ASCII 名字，zip 里带中文文件名
# 在旧版资源管理器解压时会变成乱码。
WIN7_EXTRAS = (
    ("win7/start-wb-proxy-win7.bat", "start-wb-proxy-win7.bat"),
    ("win7/start-wb-proxy-win7-visible.bat", "start-wb-proxy-win7-visible.bat"),
    ("win7/start-wb-proxy-win7-lan.bat", "start-wb-proxy-win7-lan.bat"),
    ("win7/check-win7-prereqs.bat", "check-win7-prereqs.bat"),
    ("win7/README-win7.md", "README-win7.md"),
    ("docs/win7-guide.md", "WIN7-GUIDE.md"),
)

WIN7_MARKER = "WIN7-RUNTIME.txt"

CRLF = b"\r\n"
LF = b"\n"


def _zip_date(epoch):
    t = time.gmtime(max(epoch, 315532800))  # 1980-01-01 is ZIP's floor
    return (t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec)


def _entry(name, data):
    """(数据, 权限位)：与 release_tools.build_portable 同一套规则。

    .sh / .command 必须 LF（CRLF 会让 macOS / Linux 报 bad interpreter）；
    .bat 必须 CRLF（Win7 的 cmd 对 LF-only 批处理的 goto/label 解析会出错）；
    文本文件统一 LF；可执行与运行时文件 0755。
    """
    lower = name.lower()
    if lower.endswith((".sh", ".command")):
        return data.replace(CRLF, LF), 0o755
    if lower.endswith(".bat"):
        return data.replace(CRLF, LF).replace(LF, CRLF), 0o755
    if lower.endswith(".exe") or lower.endswith((".dll", ".pyd", ".cat")):
        return data, 0o755
    if lower.endswith((".py", ".json", ".md", ".html", ".txt", "license")):
        return data.replace(CRLF, LF), 0o644
    return data, 0o644


def runtime_marker(runtime_dir):
    """包内的人类可读标记：这个包的运行时是什么、从哪来、为什么没有 manifest。

    不写构建时间与机器信息：同一 tag 两次构建必须给出同样的字节。
    """
    return (
        "workbuddy2api-hub — Windows 7 portable package\n"
        "\n"
        "runtime      : CPython %s (embeddable, amd64)\n"
        "source       : %s\n"
        "md5          : %s\n"
        "site-packages: none (the gateway has no third-party dependencies)\n"
        "pth          : %s  (python38.zip / . / ..)\n"
        "updater      : disabled — this package ships no release-manifest.json,\n"
        "               because the updater would replace python/ with a 3.12\n"
        "               build that cannot start on Windows 7. Upgrade by\n"
        "               overwriting the application files, keep python/ as is.\n"
        "\n"
        "Windows 7 SP1 x64 needs KB2999226 (Universal C Runtime) before\n"
        "python38.dll can load; run check-win7-prereqs.bat to verify.\n"
        % (win7_runtime.WIN7_PYTHON_VERSION, win7_runtime.WIN7_URL,
           win7_runtime.WIN7_MD5, win7_runtime.PTH_NAME)
    )


def build_win7(version, tag, out_path, source=ROOT, runtime_dir=None,
               root=release_tools.PACKAGE_ROOT, epoch=release_tools.DEFAULT_EPOCH,
               bridge_dir=None, extras=WIN7_EXTRAS, runtime_probe=True):
    """写 Win7 便携 ZIP，返回 (path, [清单文件])。

    `runtime_probe=False` 只给测试用：桩运行时的 python.exe 是个空文件，
    在 Windows 构建机上真去执行它只会得到一句 "not a valid application"。
    `version=None` 时从 `wb_proxy.py` 的 `server_version` 取，CI 不用再单独
    解析一次版本号（也就不会出现"tag 与源码版本对不上"的第二种写法）。
    """
    got = release_tools.source_version(source)
    if version is None:
        version = got
    if got != version:
        raise SystemExit("版本不一致：wb_proxy.py=%s，参数=%s" % (got, version))
    if not runtime_dir or not os.path.isdir(runtime_dir):
        raise SystemExit("缺少 --runtime：Win7 包必须带 python/ 运行时"
                         "（先用 release/win7_runtime.py prepare 生成）")
    win7_runtime.verify(runtime_dir, probe=runtime_probe)

    files = release_tools.read_manifest()
    missing = [p for p in files if not os.path.isfile(os.path.join(source, p))]
    if missing:
        raise SystemExit("清单里的文件不存在：%s" % ", ".join(missing))
    bridge_assets = release_tools.bridge_files(bridge_dir)
    files.extend(bridge_assets)
    if len(files) != len(set(files)):
        raise SystemExit("清单与 bridge 产物存在重复路径")

    for src_rel, _dest in extras:
        path = os.path.join(source, *src_rel.split("/"))
        if not os.path.isfile(path):
            raise SystemExit("Win7 附加文件不存在：%s" % src_rel)

    entries = []
    for name in files:
        is_bridge = name in bridge_assets
        path = (os.path.join(bridge_dir, os.path.basename(name))
                if is_bridge else os.path.join(source, name))
        with open(path, "rb") as fh:
            data, mode = _entry(name, fh.read())
        if is_bridge or "/wb-tls-bridge" in name.lower():
            mode = 0o755
        entries.append(("%s/%s" % (root, name), data, mode))

    for src_rel, dest_name in extras:
        with open(os.path.join(source, *src_rel.split("/")), "rb") as fh:
            data, mode = _entry(dest_name, fh.read())
        entries.append(("%s/%s" % (root, dest_name), data, mode))

    runtime_files = 0
    for dirpath, _dirnames, filenames in os.walk(runtime_dir):
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, runtime_dir).replace(os.sep, "/")
            with open(full, "rb") as fh:
                entries.append(("%s/python/%s" % (root, rel), fh.read(), 0o755))
            runtime_files += 1

    entries.append(("%s/%s" % (root, WIN7_MARKER),
                    runtime_marker(runtime_dir).encode("utf-8"), 0o644))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    when = _zip_date(epoch)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data, mode in sorted(entries, key=lambda e: e[0]):
            info = zipfile.ZipInfo(name, date_time=when)
            info.external_attr = mode << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # Unix, so the mode above survives
            zf.writestr(info, data)
    return out_path, files


def main(argv=None):
    ap = argparse.ArgumentParser(description="Windows 7 portable ZIP builder")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build", help="生成 Win7 便携 ZIP")
    p.add_argument("--version", default=None,
                   help="默认取 wb_proxy.py 的 server_version")
    p.add_argument("--tag", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--runtime", required=True, help="已 prepare 的 python 目录")
    p.add_argument("--source", default=ROOT)
    p.add_argument("--root", default=release_tools.PACKAGE_ROOT)
    p.add_argument("--bridge-dir", default=None)
    p.add_argument("--epoch", type=int, default=release_tools.DEFAULT_EPOCH)
    p.add_argument("--no-probe", action="store_true",
                   help="跳过运行时自检（交叉构建时用）")
    args = ap.parse_args(argv)

    path, files = build_win7(args.version, args.tag, args.out, source=args.source,
                             runtime_dir=args.runtime, root=args.root,
                             epoch=args.epoch, bridge_dir=args.bridge_dir,
                             runtime_probe=not args.no_probe)
    print("%s\n%s\n%d managed files"
          % (os.path.abspath(path), release_tools.sha256(path), len(files)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
