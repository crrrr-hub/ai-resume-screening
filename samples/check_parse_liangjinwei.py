"""Verify the generated resume parses correctly with the project parser."""

from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from app.services.parser import parse_resume


TARGET = Path(__file__).resolve().parent / "梁晋维_后端架构工程师_20261023.docx"


def main() -> None:
    data = TARGET.read_bytes()
    structured, raw = parse_resume(TARGET.name, data)

    print("===== 解析结果 =====")
    print(json.dumps(structured, ensure_ascii=False, indent=2))

    print()
    print("===== 关键字段校验 =====")
    checks = {
        "姓名识别正确": structured["name"] == "梁晋维",
        "邮箱已提取": bool(structured["email"]),
        "手机号已提取": bool(structured["phone"]),
        "技能非空": len(structured["skills"]) > 0,
        "教育经历非空": len(structured["education"]) > 0,
        "工作经历非空": len(structured["experience"]) > 0,
    }
    for label, ok in checks.items():
        print(f"{'OK  ' if ok else 'FAIL'} {label}")

    print()
    print(f"原文长度：{len(raw)} 字符")


if __name__ == "__main__":
    main()
