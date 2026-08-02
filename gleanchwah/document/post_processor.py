"""PostProcessor — AI-powered document post-processing and field extraction.

After MinerU parses raw content, this module uses LLM to:
- Classify document type (quotation, policy, technical, etc.)
- Extract structured fields (key-value pairs)
- Generate summaries and tags
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from gleanchwah.document.types import (
    DocType,
    DocumentResult,
    ExtractionField,
    PostProcessResult,
)

logger = logging.getLogger(__name__)

# Document type detection patterns
DOCTYPE_PATTERNS: dict[str, list[str]] = {
    DocType.QUOTATION: [
        "报价",
        "quotation",
        "报价单",
        "price",
        "单价",
        "金额",
        "total",
        "合计",
        "供应商",
        "vendor",
    ],
    DocType.POLICY: [
        "政策",
        "policy",
        "regulation",
        "办法",
        "通知",
        "规定",
        "管理办法",
        "实施细则",
    ],
    DocType.TECHNICAL: [
        "技术",
        "technical",
        "specification",
        "参数",
        "工艺",
        "标准",
        "配方",
        "产品规格",
    ],
    DocType.REPORT: [
        "报告",
        "report",
        "分析",
        "analysis",
        "summary",
        "总结",
        "月报",
        "年报",
    ],
    DocType.INVOICE: [
        "发票",
        "invoice",
        "税",
        "tax",
        "纳税人",
        "识别号",
    ],
    DocType.CONTRACT: [
        "合同",
        "contract",
        "协议",
        "agreement",
        "条款",
        "甲方",
        "乙方",
        "签署",
    ],
}

# Field extraction prompts for different document types
FIELD_PROMPTS: dict[str, list[str]] = {
    DocType.QUOTATION: [
        "供应商名称",
        "报价日期",
        "有效期",
        "总金额",
        "付款条件",
        "交货期",
    ],
    DocType.POLICY: [
        "发文机关",
        "发布日期",
        "实施日期",
        "文号",
        "适用范围",
        "关键条款",
    ],
    DocType.TECHNICAL: [
        "产品名称",
        "型号",
        "技术参数",
        "标准",
        "工艺要求",
        "注意事项",
    ],
    DocType.REPORT: [
        "报告标题",
        "报告期",
        "编制单位",
        "关键发现",
        "建议",
        "结论",
    ],
    DocType.INVOICE: [
        "发票号码",
        "开票日期",
        "金额",
        "税额",
        "销售方",
        "购买方",
    ],
    DocType.CONTRACT: [
        "合同编号",
        "签约方",
        "签署日期",
        "合同金额",
        "有效期",
        "违约责任",
    ],
}


class PostProcessor:
    """AI post-processor for parsed documents.

    Uses LLM to extract structured fields, classify document type,
    and generate summaries.
    """

    def __init__(
        self,
        llm_client: Any = None,
        model: str = "deepseek-chat",
    ) -> None:
        self.llm = llm_client
        self.model = model

    def process(
        self,
        result: DocumentResult,
        doc_type: str | None = None,
    ) -> PostProcessResult:
        """Run full post-processing pipeline.

        Args:
            result: Parsed document result.
            doc_type: Optional override for document type.

        Returns:
            PostProcessResult with extracted fields, summary, tags.
        """
        pp_result = PostProcessResult(raw_text=result.text)

        # 1. Classify document type
        if doc_type:
            pp_result.doc_type = doc_type
        else:
            pp_result.doc_type = self._classify_document(result.text)

        # 2. Extract fields
        if self.llm is not None:
            pp_result.fields = self._extract_fields_via_llm(
                result.text,
                pp_result.doc_type,
            )
        else:
            pp_result.fields = self._extract_fields_keyword(
                result.text,
                pp_result.doc_type,
            )

        # 3. Generate summary
        if self.llm is not None:
            pp_result.summary = self._summarize_via_llm(result.text)
        else:
            pp_result.summary = self._summarize_simple(result.text)

        # 4. Extract tags
        pp_result.tags = self._extract_tags(result.text, pp_result.doc_type)

        return pp_result

    def _classify_document(self, text: str) -> str:
        """Classify document type using keyword matching."""
        text_lower = text.lower()

        scores: dict[str, int] = {}
        for doc_type, patterns in DOCTYPE_PATTERNS.items():
            score = 0
            for pat in patterns:
                if pat.lower() in text_lower:
                    score += 1
            if score > 0:
                scores[doc_type] = score

        if not scores:
            return DocType.GENERAL

        return max(scores, key=lambda k: scores[k])

    def _extract_fields_via_llm(
        self,
        text: str,
        doc_type: str,
    ) -> list[ExtractionField]:
        """Extract structured fields using LLM."""
        if self.llm is None:
            return self._extract_fields_keyword(text, doc_type)

        field_names = FIELD_PROMPTS.get(doc_type, [])
        if not field_names:
            return []

        prompt = (
            f"从以下文档中提取 {doc_type} 相关字段。\n"
            f"需要提取的字段: {', '.join(field_names)}\n\n"
            f"文档内容:\n{text[:8000]}\n\n"
            "以JSON格式返回，key为字段名，value为提取值。"
        )

        try:
            response = self.llm.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=1024,
            )
            content = response.choices[0].message.content.strip()
            return self._parse_llm_response(content, field_names)
        except Exception as e:
            logger.warning("LLM extraction failed: %s", e)
            return self._extract_fields_keyword(text, doc_type)

    def _extract_fields_keyword(
        self,
        text: str,
        doc_type: str,
    ) -> list[ExtractionField]:
        """Simple keyword-based field extraction fallback."""
        fields: list[ExtractionField] = []
        field_names = FIELD_PROMPTS.get(doc_type, [])

        for name in field_names[:5]:  # Limit to 5 for keyword mode
            # Try to find "field: value" patterns nearby
            pattern = re.compile(
                rf"{re.escape(name)}\s*[：:]\s*([^\n。]+)",
                re.IGNORECASE,
            )
            match = pattern.search(text)
            if match:
                fields.append(
                    ExtractionField(
                        name=name,
                        value=match.group(1).strip(),
                        confidence=0.5,
                    )
                )
            else:
                fields.append(ExtractionField(name=name, value="", confidence=0.0))

        return fields

    def _summarize_via_llm(self, text: str) -> str:
        """Generate summary using LLM."""
        if self.llm is None:
            return self._summarize_simple(text)

        prompt = f"用2-3句话概括以下文档的核心内容：\n\n{text[:6000]}"
        try:
            response = self.llm.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=300,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.warning("LLM summary failed: %s", e)
            return self._summarize_simple(text)

    def _summarize_simple(self, text: str) -> str:
        """Simple extractive summary."""
        if len(text) < 200:
            return text[:500]
        # Take first meaningful paragraph
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        meaningful = [line for line in lines if len(line) > 20]
        if meaningful:
            return meaningful[0][:300]
        return text[:300] + "..."

    def _extract_tags(self, text: str, doc_type: str) -> list[str]:
        """Extract keyword tags from text."""
        # Domain-specific tag keywords
        domain_tags = {
            "供应链": ["供应链", "supply chain", "物流", "库存", "运输"],
            "财务": ["财务", "finance", "预算", "成本", "利润"],
            "制造": ["制造", "manufacturing", "生产", "工艺", "产能"],
            "HR": ["人力", "HR", "招聘", "绩效", "薪酬"],
            "IT": ["IT", "系统", "软件", "数据", "技术"],
        }

        text_lower = text.lower()
        tags: list[str] = []
        for domain, keywords in domain_tags.items():
            if any(kw.lower() in text_lower for kw in keywords):
                tags.append(domain)

        tags.append(doc_type)
        return tags[:8]

    def _parse_llm_response(
        self,
        content: str,
        field_names: list[str],
    ) -> list[ExtractionField]:
        """Parse LLM JSON response into ExtractionField list."""
        # Try to extract JSON from markdown code block
        json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", content)
        if json_match:
            content = json_match.group(1).strip()

        try:
            data = json.loads(content)
            fields: list[ExtractionField] = []
            for name in field_names:
                value = data.get(name, "")
                fields.append(
                    ExtractionField(
                        name=name,
                        value=str(value) if value else "",
                        confidence=0.8 if value else 0.0,
                    )
                )
            return fields
        except json.JSONDecodeError:
            # Try line-by-line parsing
            fields = []
            for line in content.split("\n"):
                line = line.strip()
                if ":" in line:
                    k, v = line.split(":", 1)
                    k = k.strip().strip('"').strip("'")
                    v = v.strip().strip('"').strip("'").strip(",")
                    if k in field_names:
                        fields.append(
                            ExtractionField(
                                name=k,
                                value=v,
                                confidence=0.7,
                            )
                        )
            return fields
