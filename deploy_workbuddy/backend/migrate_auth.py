"""一次性迁移脚本：给 id=1（YU）绑定邮箱 + 随机初始密码，首次登录强制改密。

用法：python migrate_auth.py <email>（在 backend/ 目录下执行）
幂等：id=1 已有 email 时直接跳过；只在 `email IS NULL` 时写入。
注意：初始密码只打印到控制台，不写库明文、不写文件。数据（XP/词卡/报告）零改动。
"""
from __future__ import annotations

import secrets
import sys

import auth
import db

USAGE = "用法：python migrate_auth.py <email>（例：python migrate_auth.py yu@example.com）"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1].strip().lower() in ("-h", "--help"):
        print(USAGE)
        return 0 if len(argv) == 2 else 2
    try:
        email = auth.normalize_email(argv[1])
    except Exception as exc:  # noqa: BLE001 — 命令行入口，给出人话提示即可
        print(f"邮箱格式不对：{exc}")
        return 2

    db.init_db()
    db.init_auth_schema()

    conn = db.get_conn()
    try:
        row = conn.execute("SELECT id, email FROM users WHERE id = 1").fetchone()
        if row is None:
            print("库里没有 id=1 的用户，请先启动一次服务灌入种子数据。")
            return 2
        if row["email"]:
            print(f"id=1 已绑定邮箱 {row['email']}，迁移做过了，跳过。")
            return 0

        initial_password = secrets.token_urlsafe(12)
        password_hash = auth.hash_password(initial_password)
        with conn:
            cur = conn.execute(
                "UPDATE users SET email = ?, password_hash = ?, email_verified = 1, "
                "role = 'admin', must_change_password = 1 "
                "WHERE id = 1 AND email IS NULL",
                (email, password_hash),
            )
        if cur.rowcount != 1:
            print("迁移未产生变更（可能已被其它进程处理），未覆盖任何数据。")
            return 0
    finally:
        conn.close()

    print("迁移完成。初始密码（只显示这一次，请立刻保存）：")
    print(initial_password)
    print("首次登录会强制改密；XP / 词卡 / 口语报告等数据均未改动。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
