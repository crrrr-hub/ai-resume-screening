"""Initialise the database: create tables and seed default accounts/rules.

Run this once before starting the server:
    python init_db.py
"""

from __future__ import annotations

from sqlmodel import select

from app.database import engine, init_db
from sqlmodel import Session
from app.models import Role, User, UserStatus
from app.services.score_service import ensure_default_rule
from app.utils.security import hash_password


def main() -> None:
    """Create tables and seed the initial super admin and default rule."""
    print("正在创建数据库表 ...")
    init_db()
    print("数据库表创建完成。")

    with Session(engine) as db:
        existing = db.exec(select(User).where(User.username == "admin")).first()
        if existing:
            print("超级管理员 admin 已存在，跳过创建。")
        else:
            user = User(
                username="admin",
                password_hash=hash_password("123456"),
                real_name="系统管理员",
                role=Role.SuperAdmin.value,
                department="技术部",
                status=UserStatus.Active.value,
            )
            db.add(user)
            db.commit()
            print("已创建默认超级管理员：admin / 123456")

        rule = ensure_default_rule(db)
        print(f"已确保评分规则：{rule.name} (v{rule.version})")

    print("完成。可运行 uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 启动服务。")


if __name__ == "__main__":
    main()
