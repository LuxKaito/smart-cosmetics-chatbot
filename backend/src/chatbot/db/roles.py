"""Câu lệnh tạo role đăng nhập của PostgreSQL cho migration. Mật khẩu KHÔNG viết trong file migration: lấy từ cấu hình
(`Settings.role_password`), nên mỗi môi trường tạo role với mật khẩu riêng của nó."""
from __future__ import annotations

import re

from chatbot.core.config import get_settings

_ROLE_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")
_BLOCK_TAG = "$create_role$"


def create_role_sql(role: str, password: str | None = None) -> str:
    """Khối DO tạo role đăng nhập nếu cụm chưa có role đó. Role thuộc về cả cụm, không riêng database: role đã tồn tại thì
    giữ nguyên, kể cả mật khẩu. `password=None`: lấy theo cấu hình."""
    if not _ROLE_NAME.match(role):
        raise ValueError(f"tên role không hợp lệ: {role!r}")
    password = get_settings().role_password(role) if password is None else password
    if not password or _BLOCK_TAG in password:
        raise ValueError(f"mật khẩu của role {role} trống hoặc chứa chuỗi {_BLOCK_TAG}")
    literal = "'" + password.replace("'", "''") + "'"           # hằng chuỗi SQL chuẩn: chỉ cần nhân đôi dấu nháy đơn
    return f"""
        DO {_BLOCK_TAG} BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                CREATE ROLE {role} LOGIN PASSWORD {literal};
            END IF;
        END {_BLOCK_TAG}"""
