#!/usr/bin/env python3
"""呀呀法语发布前静态门禁：双副本 md5 / SW 版本同步 / rpcCall 契约齐全。

用法：
    python scripts/preflight_check.py                         # 当前状态检查
    python scripts/preflight_check.py --require-version-bump  # 额外要求：若前端 JS/HTML 有未提交改动，sw.js 缓存版本必须相对 HEAD 升版

只读，不改任何文件；PASS 退出 0，FAIL 退出 1。
"""
from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy_workbuddy"
FRONT = DEPLOY / "frontend"
CONTRACT = ROOT / "docs" / "CLOUD_CONTRACT.md"

CACHE_RE = re.compile(r"const\s+CACHE\s*=\s*'([^']+)'")
MAIN_VER_SW_RE = re.compile(r"'/js/main\.js\?v=(\d+)'")
MAIN_VER_HTML_RE = re.compile(r"js/main\.js\?v=(\d+)")
CSS_VER_SW_RE = re.compile(r"'/styles\.css\?v=(\d+)'")
CSS_VER_HTML_RE = re.compile(r"styles\.css\?v=(\d+)")
RPC_CALL_RE = re.compile(r"rpcCall\(\s*'([A-Za-z0-9_]+)'")
RPC_DIRECT_RE = re.compile(r"database\.rpc\(\s*'([A-Za-z0-9_]+)'")
FRONT_CODE = FRONT / "js"


def md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def check_mirror() -> tuple[list[str], int]:
    errors: list[str] = []
    count = 0
    for src in sorted(FRONT.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(FRONT)
        # tests/ 不参与站点 serve，不属于运行时双副本范围
        if rel.parts and rel.parts[0] == "tests":
            continue
        dst = DEPLOY / rel
        if not dst.is_file():
            errors.append(f"[mirror] 外层镜像缺失: {rel.as_posix()}")
            continue
        if md5(src) != md5(dst):
            errors.append(f"[mirror] 双副本不一致: {rel.as_posix()}")
        count += 1
    return errors, count


def check_versions() -> tuple[list[str], str]:
    errors: list[str] = []
    sw = (FRONT / "sw.js").read_text(encoding="utf-8")
    html = (FRONT / "index.html").read_text(encoding="utf-8")

    cache = CACHE_RE.search(sw)
    if not cache or not re.fullmatch(r"yaya-cache-v\d+", cache.group(1)):
        errors.append("[version] sw.js 的 CACHE 必须是 yaya-cache-vN")
    shell_main = MAIN_VER_SW_RE.search(sw)
    html_main = MAIN_VER_HTML_RE.search(html)
    if not shell_main or not html_main:
        errors.append("[version] 找不到 main.js?v= 引用")
    elif shell_main.group(1) != html_main.group(1):
        errors.append(
            f"[version] main.js 版本不同步: sw={shell_main.group(1)} index={html_main.group(1)}"
        )
    shell_css = CSS_VER_SW_RE.search(sw)
    html_css = CSS_VER_HTML_RE.search(html)
    if not shell_css or not html_css:
        errors.append("[version] 找不到 styles.css?v= 引用")
    elif shell_css.group(1) != html_css.group(1):
        errors.append(
            f"[version] styles.css 版本不同步: sw={shell_css.group(1)} index={html_css.group(1)}"
        )
    return errors, cache.group(1) if cache else "未知"


def check_contract() -> tuple[list[str], list[str]]:
    errors: list[str] = []
    names: set[str] = set()
    for src in sorted(FRONT_CODE.rglob("*.js")):
        text = src.read_text(encoding="utf-8")
        names.update(RPC_CALL_RE.findall(text))
        names.update(RPC_DIRECT_RE.findall(text))
    if not CONTRACT.is_file():
        return ["[contract] 契约表不存在: docs/CLOUD_CONTRACT.md"], sorted(names)
    contract = CONTRACT.read_text(encoding="utf-8")
    for name in sorted(names):
        if f"`{name}`" not in contract:
            errors.append(f"[contract] 云端契约表缺少 RPC: {name}")
    return errors, sorted(names)


def check_version_bump() -> list[str]:
    """可选：若前端 JS/HTML 相对 HEAD 有改动，sw 缓存版本必须升版。"""
    errors: list[str] = []
    try:
        changed = subprocess.run(
            ["git", "-C", str(ROOT), "diff", "--name-only", "HEAD", "--",
             "deploy_workbuddy/frontend/js", "deploy_workbuddy/frontend/index.html",
             "deploy_workbuddy/frontend/styles.css"],
            capture_output=True, text=True, check=True,
        ).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError) as exc:
        return [f"[bump] 无法读取 git 差异: {exc}"]
    if not changed:
        return errors
    head_sw = subprocess.run(
        ["git", "-C", str(ROOT), "show", "HEAD:deploy_workbuddy/frontend/sw.js"],
        capture_output=True, text=True, check=True,
    ).stdout
    old = CACHE_RE.search(head_sw)
    new = CACHE_RE.search((FRONT / "sw.js").read_text(encoding="utf-8"))
    if not old or not new or old.group(1) == new.group(1):
        errors.append(
            f"[bump] 前端有改动但 sw 缓存版本未升版（HEAD={old.group(1) if old else '?'}，当前={new.group(1) if new else '?'}）"
        )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-version-bump", action="store_true")
    args = parser.parse_args()

    errors: list[str] = []
    mirror_errors, mirror_count = check_mirror()
    errors += mirror_errors
    version_errors, cache = check_versions()
    errors += version_errors
    contract_errors, rpc_names = check_contract()
    errors += contract_errors
    if args.require_version_bump:
        errors += check_version_bump()

    print(f"双副本 md5：检查 {mirror_count} 个文件，{'OK' if not mirror_errors else 'FAIL'}")
    print(f"SW 缓存版本：{cache}，main.js/styles.css 版本引用{'OK' if not version_errors else 'FAIL'}")
    print(f"云端 RPC 契约：{len(rpc_names)} 个调用点（{', '.join(rpc_names)}），{'OK' if not contract_errors else 'FAIL'}")
    if args.require_version_bump:
        print("git 升版门禁：已启用")
    if errors:
        print("\nPREFLIGHT FAIL")
        for err in errors:
            print(" -", err)
        return 1
    print("\nPREFLIGHT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
