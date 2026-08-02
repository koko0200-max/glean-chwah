"""compliance_checker - Data compliance and regulation checker skill.

Ported and adapted from alirezarezvani/claude-skills (compliance category).

Checks data files for compliance with common regulations: PII detection,
data retention rules, field masking requirements, and export compliance.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

skill_meta = {
    "name": "compliance_checker",
    "description": "Data compliance: PII detection, data retention, field masking, export regulation checks",
    "category": "compliance",
    "version": "1.0.0",
    "source": "adapted from alirezarezvani/claude-skills compliance category",
    "license": "MIT",
}

# PII patterns
_PII_PATTERNS: dict[str, list[tuple[str, str]]] = {
    "手机号": [(r"1[3-9]\d{9}", "中国大陆手机号")],
    "身份证号": [(r"\d{17}[\dXx]", "18位身份证号"), (r"\d{15}", "15位身份证号")],
    "邮箱": [(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", "电子邮箱地址")],
    "银行卡号": [(r"\d{16,19}", "可能是银行卡号（16-19位连续数字）")],
    "IP地址": [(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "IP地址")],
    "车牌号": [(r"[\u4e00-\u9fa5][A-Z]\d{5,6}", "中国车牌号")],
    "护照号": [(r"[A-Z]\d{8}", "护照号格式")],
    "社保号": [(r"\d{18}", "可能是社保号")],
}

# Sensitive column name patterns
_SENSITIVE_COLUMNS = {
    "name": ["name", "姓名", "username", "用户名", "full_name", "真实姓名"],
    "phone": ["phone", "mobile", "tel", "电话", "手机", "联系方式"],
    "id_card": ["id_card", "idcard", "身份证", "sfz", "证件号"],
    "email": ["email", "邮箱", "mail", "e-mail"],
    "address": ["address", "地址", "addr", "住址"],
    "bank": ["bank", "银行卡", "卡号", "account", "账号"],
    "password": ["password", "passwd", "密码", "pwd", "secret"],
    "salary": ["salary", "薪资", "工资", "收入", "income", "薪酬"],
    "health": ["health", "病历", "诊断", "diagnosis", "medical"],
}

# Data retention rules (days)
_RETENTION_RULES: dict[str, int] = {
    "transaction": 2555,  # 7 years for financial transactions
    "customer": 1095,  # 3 years for customer data
    "marketing": 365,  # 1 year for marketing data
    "log": 180,  # 6 months for logs
    "temp": 30,  # 30 days for temporary data
}


async def execute(args: dict, context: dict) -> str:
    """Run a compliance check.

    Args:
      - action (str): "pii_scan" | "column_audit" | "retention" | "masking" | "full_audit" (required)
      - file_path (str): Path to data file (CSV/JSON)
      - data_type (str): For retention — "transaction" | "customer" | "marketing" | "log" | "temp"
      - date_column (str): Column containing dates for retention check
      - mask_fields (list[str]): Fields to mask in output
      - regulations (list[str]): Regulations to check against: "GDPR" | "PIPL" | "PCI-DSS"

    Returns:
        Compliance check report.
    """
    action = args.get("action", "").strip()
    if not action:
        return "❌ No action specified. Use: pii_scan | column_audit | retention | masking | full_audit"

    logger = context.get("logger")
    if logger:
        logger.info("compliance_checker: action=%s", action)

    if action == "pii_scan":
        return _pii_scan(args)
    elif action == "column_audit":
        return _column_audit(args)
    elif action == "retention":
        return _retention_check(args)
    elif action == "masking":
        return _masking_guide(args)
    elif action == "full_audit":
        return _full_audit(args)
    else:
        return f"❌ Unknown action: {action}"


def _load_data(file_path: str) -> list[dict[str, str]]:
    path = Path(file_path)
    if not path.exists():
        return []
    if path.suffix.lower() == ".json":
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        return raw if isinstance(raw, list) else [raw]
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _pii_scan(args: dict) -> str:
    """Scan data for PII (Personally Identifiable Information)."""
    file_path = args.get("file_path", "")
    if not file_path:
        return "❌ file_path is required."

    data = _load_data(file_path)
    if not data:
        return "❌ Could not load data."

    findings: list[dict[str, Any]] = []
    columns = list(data[0].keys()) if data else []

    for row_idx, row in enumerate(data[:1000]):  # Limit to 1000 rows
        for col in columns:
            value = str(row.get(col, ""))
            if not value:
                continue
            for pii_type, patterns in _PII_PATTERNS.items():
                for pattern, desc in patterns:
                    matches = re.findall(pattern, value)
                    if matches:
                        findings.append(
                            {
                                "row": row_idx + 1,
                                "column": col,
                                "pii_type": pii_type,
                                "description": desc,
                                "match_count": len(matches),
                                "sample": matches[0][:6] + "***" if matches else "",
                                "severity": "high"
                                if pii_type in ("身份证号", "银行卡号", "社保号")
                                else "medium",
                            }
                        )

    # Deduplicate by column + type
    seen: set[str] = set()
    unique_findings: list[dict[str, Any]] = []
    for f in findings:
        key = f"{f['column']}:{f['pii_type']}"
        if key not in seen:
            seen.add(key)
            unique_findings.append(f)

    lines = [
        "# PII 敏感信息扫描报告",
        "",
        f"**扫描文件:** {Path(file_path).name}",
        f"**扫描行数:** {min(len(data), 1000)}",
        f"**发现 PII 类型:** {len(unique_findings)}",
        "",
    ]

    if not unique_findings:
        lines.append("✅ 未检测到明显 PII 数据。")
        return "\n".join(lines)

    lines.extend(
        [
            "## 检测结果",
            "",
            "| 列名 | PII类型 | 说明 | 命中次数 | 严重程度 | 样本(脱敏) |",
            "|------|---------|------|---------|---------|-----------|",
        ]
    )

    for f in unique_findings:
        icon = "🔴" if f["severity"] == "high" else "🟡"
        total_count = sum(
            ff["match_count"]
            for ff in findings
            if ff["column"] == f["column"] and ff["pii_type"] == f["pii_type"]
        )
        lines.append(
            f"| {f['column']} | {f['pii_type']} | {f['description']} | {total_count} | {icon} {f['severity']} | {f['sample']} |"
        )

    lines.extend(
        [
            "",
            "## 风险评估",
            f"- 🔴 高风险: {sum(1 for f in unique_findings if f['severity'] == 'high')} 项",
            f"- 🟡 中风险: {sum(1 for f in unique_findings if f['severity'] == 'medium')} 项",
            "",
            "## 合规建议",
            "- 对身份证号、银行卡号等高敏数据进行加密存储或脱敏处理",
            "- 使用 `action=masking` 生成脱敏方案",
            "- 确保数据传输使用 HTTPS/TLS 加密",
            "- 定期审查数据访问权限，遵循最小权限原则",
            "- 如涉及个人信息出境，需符合《个人信息保护法》要求",
        ]
    )
    return "\n".join(lines)


def _column_audit(args: dict) -> str:
    """Audit column names for sensitive data fields."""
    file_path = args.get("file_path", "")
    if not file_path:
        return "❌ file_path is required."

    data = _load_data(file_path)
    if not data:
        return "❌ Could not load data."

    columns = list(data[0].keys()) if data else []
    findings: list[dict[str, Any]] = []

    for col in columns:
        col_lower = col.lower().replace(" ", "_")
        for category, patterns in _SENSITIVE_COLUMNS.items():
            for pattern in patterns:
                if pattern.lower() in col_lower:
                    findings.append(
                        {
                            "column": col,
                            "category": category,
                            "matched_pattern": pattern,
                            "risk_level": "high"
                            if category in ("id_card", "bank", "password")
                            else "medium"
                            if category in ("phone", "email", "salary", "health")
                            else "low",
                        }
                    )
                    break

    lines = [
        "# 列名敏感度审计",
        "",
        f"**审计列数:** {len(columns)}",
        f"**敏感列数:** {len(findings)}",
        "",
    ]

    if not findings:
        lines.append("✅ 未检测到敏感列名。")
        return "\n".join(lines)

    lines.extend(
        [
            "## 敏感列清单",
            "",
            "| 列名 | 数据类别 | 匹配模式 | 风险等级 | 建议处理 |",
            "|------|---------|---------|---------|---------|",
        ]
    )

    handling = {
        "id_card": "加密存储+访问日志",
        "bank": "加密存储+访问日志",
        "password": "不可明文存储，使用哈希",
        "phone": "脱敏显示 (138****1234)",
        "email": "脱敏显示 (a***@example.com)",
        "name": "脱敏显示 (张**)",
        "address": "部分脱敏 (北京市**)",
        "salary": "权限控制+脱敏",
        "health": "严格权限控制+加密",
    }

    for f in findings:
        icon = "🔴" if f["risk_level"] == "high" else "🟡" if f["risk_level"] == "medium" else "🔵"
        suggest = handling.get(f["category"], "评估后处理")
        lines.append(
            f"| {f['column']} | {f['category']} | {f['matched_pattern']} | {icon} {f['risk_level']} | {suggest} |"
        )

    lines.extend(
        ["", "⚠️ 请确保敏感数据的收集、存储、使用符合《个人信息保护法》和《数据安全法》要求。"]
    )
    return "\n".join(lines)


def _retention_check(args: dict) -> str:
    """Check data against retention rules."""
    file_path = args.get("file_path", "")
    data_type = args.get("data_type", "customer")
    date_col = args.get("date_column", "date")

    if not file_path:
        return "❌ file_path is required."

    data = _load_data(file_path)
    if not data:
        return "❌ Could not load data."

    retention_days = _RETENTION_RULES.get(data_type, 1095)

    from datetime import datetime, timedelta

    cutoff_date = datetime.now() - timedelta(days=retention_days)

    expired_count = 0
    total_count = 0

    for row in data:
        date_val = row.get(date_col, "")
        if not date_val:
            continue
        total_count += 1
        try:
            row_date = datetime.strptime(date_val[:10], "%Y-%m-%d")
            if row_date < cutoff_date:
                expired_count += 1
        except ValueError:
            continue

    lines = [
        "# 数据保留期检查",
        "",
        f"**数据类型:** {data_type}",
        f"**保留期限:** {retention_days} 天 ({retention_days / 365:.1f} 年)",
        f"**截止日期:** {cutoff_date.strftime('%Y-%m-%d')} (此日期之前的数据应删除)",
        f"**总记录数:** {total_count}",
        f"**过期记录:** {expired_count}",
        "",
    ]

    if total_count > 0:
        pct = expired_count / total_count * 100
        lines.append(f"**过期比例:** {pct:.1f}%")

    if expired_count > 0:
        lines.extend(
            [
                "",
                "## ⚠️ 行动建议",
                f"- 发现 {expired_count} 条过期数据，建议在合规流程下安全删除",
                "- 删除前请确认无审计/法律保留需求",
                "- 建议建立自动过期清理机制",
            ]
        )
    else:
        lines.append("\n✅ 所有数据均在保留期内。")

    return "\n".join(lines)


def _masking_guide(args: dict) -> str:
    """Generate data masking recommendations."""
    mask_fields = args.get("mask_fields", [])
    if not mask_fields:
        return "❌ mask_fields is required. List the fields you need to mask."

    masking_rules = _get_masking_rules()
    auto_types = _auto_detect_field_types(mask_fields)
    return _format_masking_report(mask_fields, auto_types, masking_rules)


def _get_masking_rules() -> dict[str, dict[str, str]]:
    return {
        "phone": {
            "method": "中间4位脱敏",
            "example": "138****5678",
            "code": "phone[:3] + '****' + phone[-4:]",
        },
        "email": {
            "method": "用户名部分脱敏",
            "example": "z***@example.com",
            "code": "email[0] + '***' + email[email.index('@'):]",
        },
        "id_card": {
            "method": "出生日期脱敏",
            "example": "110105********1234",
            "code": "id[:6] + '********' + id[-4:]",
        },
        "name": {
            "method": "保留姓氏",
            "example": "张**",
            "code": "name[0] + '*' * (len(name) - 1)",
        },
        "address": {
            "method": "保留省市区",
            "example": "北京市朝阳区***",
            "code": "address[:6] + '***'",
        },
        "bank": {
            "method": "只保留后4位",
            "example": "**** **** **** 1234",
            "code": "'**** **** **** ' + bank[-4:]",
        },
        "salary": {
            "method": "区间化",
            "example": "10K-15K",
            "code": "f'{salary//1000}K-{salary//1000+5}K'",
        },
    }


def _auto_detect_field_types(mask_fields: list[str]) -> dict[str, str]:
    auto_types: dict[str, str] = {}
    for field in mask_fields:
        field_lower = field.lower().replace(" ", "_")
        for category, patterns in _SENSITIVE_COLUMNS.items():
            for pattern in patterns:
                if pattern.lower() in field_lower:
                    auto_types[field] = category
                    break
            if field in auto_types:
                break
    return auto_types


def _format_masking_report(
    mask_fields: list[str],
    auto_types: dict[str, str],
    masking_rules: dict[str, dict[str, str]],
) -> str:
    lines = [
        "# 数据脱敏方案",
        "",
        "| 字段 | 推测类型 | 脱敏方法 | 示例 | 代码 |",
        "|------|---------|---------|------|------|",
    ]

    for field in mask_fields:
        ftype = auto_types.get(field, "unknown")
        rule = masking_rules.get(ftype, {"method": "全脱敏", "example": "***", "code": "'***'"})
        lines.append(
            f"| {field} | {ftype} | {rule['method']} | {rule['example']} | `{rule['code']}` |"
        )

    lines.extend(
        [
            "",
            "## 脱敏代码模板",
            "",
            "```python",
            "import pandas as pd",
            "",
            "df = pd.read_csv('data.csv')",
            "",
        ]
    )

    for field in mask_fields:
        ftype = auto_types.get(field, "unknown")
        rule = masking_rules.get(ftype, {"code": "'***'"})
        lines.append(f"# Mask {field} ({ftype})")
        lines.append(
            f"df['{field}'] = df['{field}'].apply(lambda x: {rule['code']} if pd.notna(x) else x)"
        )
        lines.append("")

    lines.extend(
        [
            "df.to_csv('data_masked.csv', index=False)",
            "```",
            "",
            "⚠️ 脱敏后的数据仍需妥善保管，脱敏不等同于加密。",
        ]
    )
    return "\n".join(lines)


def _full_audit(args: dict) -> str:
    """Run full compliance audit combining all checks."""
    sections = [
        _pii_scan(args),
        "\n---\n",
        _column_audit(args),
    ]

    if args.get("date_column"):
        sections.extend(["\n---\n", _retention_check(args)])

    sections.extend(
        [
            "\n---\n",
            "# 合规审计总结",
            "",
            "## 检查项目",
            "- [x] PII 敏感信息扫描",
            "- [x] 列名敏感度审计",
        ]
    )
    if args.get("date_column"):
        sections.append("- [x] 数据保留期检查")

    sections.extend(
        [
            "",
            "## 适用法规",
            "- 《个人信息保护法》(PIPL) — 个人信息处理规则",
            "- 《数据安全法》 — 数据分类分级保护",
            "- 《网络安全法》 — 网络运营者数据保护义务",
            "- GDPR (如涉及跨境) — 欧盟通用数据保护条例",
            "",
            "⚠️ 本审计为自动化扫描，不构成法律合规意见。重要场景请咨询专业法律顾问。",
        ]
    )

    return "\n".join(sections)
