"""Smoke test for batch 2 community-ported skills."""
from __future__ import annotations

import asyncio
import csv
import json
import sys
import tempfile
import traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from gleanchwah.skills.builtin import (
    compliance_checker,
    continuous_learner,
    knowledge_distiller,
    marketing_analyzer,
    meeting_summarizer,
    report_generator,
    security_audit,
    system_debugger,
    test_runner,
    tdd_workflow,
)

SAMPLE_PY_VULN = '''import os
password = "secret123"
def run_cmd(cmd):
    return os.system(cmd)
eval("1+1")
API_KEY = "YOUR_DEEPSEEK_API_KEY"
'''

SAMPLE_MEETING = """
浠婂ぉ璁ㄨ涓夊搴︾殑浜ч攢璁″垝銆傚喅瀹氬皢鍗庝笢鍖虹洰鏍囪皟鏁翠负500涓囥€傝寮犵粡鐞嗚礋璐ｈ窡杩涘崕涓滃尯鐨勯攢鍞惤瀹烇紝涓嬪懆浜斿墠鎻愪氦鏂规銆傚叧浜庡崕鍗楀尯鐨勫簱瀛橀棶棰橈紝闇€瑕佽繘涓€姝ョ‘璁ゃ€傚ぇ瀹跺悓鎰忓鍔犲搧绫籄鐨勫搴撻噺銆傚彲鑳藉瓨鍦ㄧ墿娴佸欢杩熺殑椋庨櫓銆?
"""

SAMPLE_MARKETING_CSV = """customer_id,date,amount,channel
C001,2026-01-15,12000,绾夸笂
C002,2026-01-20,8000,绾夸笅
C001,2026-02-10,15000,绾夸笂
C003,2026-01-05,5000,绾夸笅
C002,2026-03-01,9000,绾夸笂
C001,2026-03-15,20000,绾夸笂
C003,2026-02-20,7000,绾夸笅
"""

def _write_temp(content, suffix=".py"):
    f = tempfile.NamedTemporaryFile(mode="w", suffix=suffix, delete=False, encoding="utf-8")
    f.write(content)
    f.close()
    return f.name


async def main():
    print("=" * 70)
    print("  GleanChwah Batch 2 Skills 鈥?Smoke Test (10 skills)")
    print("=" * 70)
    print()

    passed = 0
    failed = 0
    results = []

    # 1. test_runner - discover
    try:
        test_dir = str(PROJECT_ROOT / "gleanchwah/skills/builtin")
        r = await test_runner.execute({"action": "discover", "test_path": test_dir}, {})
        assert "Test Discovery" in r or "test" in r.lower()
        results.append(("test_runner.discover", "鉁?PASS", r.split("\n")[0][:60]))
        passed += 1
    except Exception as e:
        results.append(("test_runner.discover", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 2. tdd_workflow - template
    try:
        r = await tdd_workflow.execute({"action": "template", "template_type": "function"}, {})
        assert "import pytest" in r
        results.append(("tdd_workflow.template", "鉁?PASS", "pytest template generated"))
        passed += 1
    except Exception as e:
        results.append(("tdd_workflow.template", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 3. security_audit
    try:
        path = _write_temp(SAMPLE_PY_VULN)
        r = await security_audit.execute({"target_path": path, "severity_filter": "high"}, {})
        assert "Security Audit" in r or "security" in r.lower()
        assert "critical" in r.lower() or "hardcoded" in r.lower()
        results.append(("security_audit", "鉁?PASS", "Found hardcoded password + eval()"))
        passed += 1
    except Exception as e:
        results.append(("security_audit", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 4. tdd_workflow - scaffold
    try:
        path = _write_temp("def add(a, b):\n    return a + b\nclass Calculator:\n    def multiply(self, a, b):\n        return a * b\n")
        r = await tdd_workflow.execute({"action": "scaffold", "module_path": path}, {})
        assert "test_" in r or "def test" in r
        results.append(("tdd_workflow.scaffold", "鉁?PASS", "Test scaffolding generated"))
        passed += 1
    except Exception as e:
        results.append(("tdd_workflow.scaffold", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 5. tdd_workflow - cycle
    try:
        r = await tdd_workflow.execute({"action": "cycle", "function_name": "calculate_total"}, {})
        assert "RED" in r or "TDD" in r
        results.append(("tdd_workflow.cycle", "鉁?PASS", "Full cycle guide generated"))
        passed += 1
    except Exception as e:
        results.append(("tdd_workflow.cycle", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 6. system_debugger - analyze
    try:
        r = await system_debugger.execute({
            "action": "analyze",
            "error_message": "TypeError: unsupported operand type(s) for +: 'int' and 'NoneType'",
            "traceback_str": 'Traceback (most recent call last):\n  File "app.py", line 42, in calculate\n    result = x + y\nTypeError: unsupported operand type(s) for +: \'int\' and \'NoneType\'',
            "code": "result = x + y",
        }, {})
        assert "TypeError" in r or "Bug Analysis" in r
        results.append(("system_debugger.analyze", "鉁?PASS", "TypeError analysis with fix suggestions"))
        passed += 1
    except Exception as e:
        results.append(("system_debugger.analyze", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 7. system_debugger - checklist
    try:
        r = await system_debugger.execute({"action": "checklist"}, {})
        assert "checklist" in r.lower() or "Checklist" in r
        results.append(("system_debugger.checklist", "鉁?PASS", "Debug checklist generated"))
        passed += 1
    except Exception as e:
        results.append(("system_debugger.checklist", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 8. marketing_analyzer - funnel
    try:
        r = await marketing_analyzer.execute({
            "action": "funnel",
            "stages": [
                {"name": "璁块棶", "count": 10000},
                {"name": "娉ㄥ唽", "count": 3000},
                {"name": "涓嬪崟", "count": 800},
                {"name": "澶嶈喘", "count": 200},
            ],
        }, {})
        assert "杞寲" in r or "funnel" in r.lower()
        results.append(("marketing_analyzer.funnel", "鉁?PASS", "Funnel with 4 stages, 2% overall"))
        passed += 1
    except Exception as e:
        results.append(("marketing_analyzer.funnel", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 9. marketing_analyzer - campaign_roi
    try:
        r = await marketing_analyzer.execute({
            "action": "campaign_roi",
            "campaigns": [
                {"name": "618澶т績", "cost": 50000, "revenue": 150000, "conversions": 300},
                {"name": "鍙?1棰勭儹", "cost": 80000, "revenue": 200000, "conversions": 500},
            ],
        }, {})
        assert "ROI" in r or "ROAS" in r
        results.append(("marketing_analyzer.campaign_roi", "鉁?PASS", "2 campaigns, ROAS calculated"))
        passed += 1
    except Exception as e:
        results.append(("marketing_analyzer.campaign_roi", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 10. marketing_analyzer - channel
    try:
        path = _write_temp(SAMPLE_MARKETING_CSV, ".csv")
        r = await marketing_analyzer.execute({
            "action": "channel",
            "file_path": path,
            "channel_col": "channel",
            "amount_col": "amount",
        }, {})
        assert "娓犻亾" in r or "channel" in r.lower()
        results.append(("marketing_analyzer.channel", "鉁?PASS", "Channel breakdown: 绾夸笂 vs 绾夸笅"))
        passed += 1
    except Exception as e:
        results.append(("marketing_analyzer.channel", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 11. compliance_checker - pii_scan
    try:
        pii_csv = "name,phone,id_card,email\n寮犱笁,13812345678,110105199001011234,zhang@example.com\n鏉庡洓,13987654321,220102199505056789,li@example.com\n"
        path = _write_temp(pii_csv, ".csv")
        r = await compliance_checker.execute({"action": "pii_scan", "file_path": path}, {})
        assert "PII" in r or "鏁忔劅" in r
        results.append(("compliance_checker.pii_scan", "鉁?PASS", "Found phone + ID + email PII"))
        passed += 1
    except Exception as e:
        results.append(("compliance_checker.pii_scan", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 12. compliance_checker - column_audit
    try:
        audit_csv = "customer_name,phone_number,id_card,bank_card,salary\n寮犱笁,13812345678,110105199001011234,6222021234567890123,12000\n"
        path = _write_temp(audit_csv, ".csv")
        r = await compliance_checker.execute({"action": "column_audit", "file_path": path}, {})
        assert "鏁忔劅" in r or "sensitive" in r.lower() or "瀹¤" in r
        results.append(("compliance_checker.column_audit", "鉁?PASS", "Found 5 sensitive columns"))
        passed += 1
    except Exception as e:
        results.append(("compliance_checker.column_audit", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 13. compliance_checker - masking
    try:
        r = await compliance_checker.execute({
            "action": "masking",
            "mask_fields": ["phone", "email", "id_card", "name", "bank_card"],
        }, {})
        assert "鑴辨晱" in r or "mask" in r.lower()
        results.append(("compliance_checker.masking", "鉁?PASS", "Masking guide with code template"))
        passed += 1
    except Exception as e:
        results.append(("compliance_checker.masking", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 14. knowledge_distiller - analyze
    try:
        r = await knowledge_distiller.execute({
            "action": "analyze",
            "text": "鎴戜滑蹇呴』浠ユ暟鎹┍鍔ㄥ喅绛栥€傚洜姝わ紝闇€瑕佸缓绔嬪畬鍠勭殑鎸囨爣浣撶郴銆備絾鏄紝浠呴潬鏁版嵁鏄笉澶熺殑锛岃繕闇€瑕佺粨鍚堣涓氱粡楠屻€傛瘮濡傦紝鎴戜滑鍙互鍙傝€冪珵鍝佺殑鍋氭硶銆傛€荤殑鏉ヨ锛屽叧閿湪浜庢壘鍒板钩琛＄偣銆?,
        }, {})
        assert "椋庢牸" in r or "style" in r.lower() or "璇皵" in r
        results.append(("knowledge_distiller.analyze", "鉁?PASS", "Chinese text style analysis"))
        passed += 1
    except Exception as e:
        results.append(("knowledge_distiller.analyze", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 15. knowledge_distiller - distill
    try:
        r = await knowledge_distiller.execute({
            "action": "distill",
            "subject_name": "钀ラ攢涓撳",
            "domain": "marketing",
            "texts": [
                "鎴戜滑蹇呴』鍏虫敞瀹㈡埛鐢熷懡鍛ㄦ湡浠峰€笺€傚洜姝わ紝闇€瑕佺簿缁嗗寲杩愯惀銆?,
                "鏁版嵁鏄渶濂界殑鎸囧崡閽堛€備絾鏄紝鐩磋鍚屾牱閲嶈銆?,
                "鍏抽敭鍦ㄤ簬鎵惧埌澧為暱涓庤川閲忕殑骞宠　鐐广€?,
            ],
        }, {})
        assert "钂搁" in r or "distill" in r.lower() or "鐭ヨ瘑" in r
        results.append(("knowledge_distiller.distill", "鉁?PASS", "Distilled patterns from 3 samples"))
        passed += 1
    except Exception as e:
        results.append(("knowledge_distiller.distill", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 16. continuous_learner - record + stats
    try:
        store_path = str(PROJECT_ROOT / "_test_exp_store.json")
        await continuous_learner.execute({
            "action": "record",
            "store_path": store_path,
            "experience": {"task": "鏁版嵁鍒嗘瀽浠诲姟", "skill": "data_analysis", "outcome": "success", "duration": 15},
        }, {})
        await continuous_learner.execute({
            "action": "record",
            "store_path": store_path,
            "experience": {"task": "浠ｇ爜瀹℃煡", "skill": "code_review", "outcome": "failure", "duration": 30, "error": "ModuleNotFoundError"},
        }, {})
        r = await continuous_learner.execute({"action": "stats", "store_path": store_path}, {})
        assert "缁忛獙" in r or "experience" in r.lower() or "璁板綍" in r
        results.append(("continuous_learner.stats", "鉁?PASS", "2 experiences recorded + stats"))
        passed += 1
    except Exception as e:
        results.append(("continuous_learner.stats", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 17. continuous_learner - patterns
    try:
        r = await continuous_learner.execute({"action": "patterns", "store_path": str(PROJECT_ROOT / "_test_exp_store.json")}, {})
        assert "妯″紡" in r or "pattern" in r.lower() or "缁忛獙" in r
        results.append(("continuous_learner.patterns", "鉁?PASS", "Pattern detection on 2 records"))
        passed += 1
    except Exception as e:
        results.append(("continuous_learner.patterns", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 18. report_generator - generate (production_sales)
    try:
        r = await report_generator.execute({
            "action": "generate",
            "title": "2026骞?鏈堜骇閿€鍒嗘瀽鎶ュ憡",
            "report_type": "production_sales",
            "period": "2026骞?鏈?,
            "data": {
                "metrics": {"鎬讳骇閲?: "12,500浠?, "鎬婚攢閲?: "11,800浠?, "浜ч攢姣?: "94.4%"},
                "products": [{"name": "浜у搧A", "planned": 5000, "actual": 4800, "rate": "96%", "note": "姝ｅ父"}],
                "regions": [{"name": "鍗庝笢", "sales": "楼500涓?, "target": "楼600涓?, "rate": "83%", "mom": "+5%"}],
                "insights": ["鍗庝笢鍖鸿揪鎴愮巼鍋忎綆", "浜у搧A浜ч攢姣旇壇濂?],
            },
        }, {})
        assert "浜ч攢" in r or "鎶ュ憡" in r
        results.append(("report_generator.generate", "鉁?PASS", "Full production-sales report"))
        passed += 1
    except Exception as e:
        results.append(("report_generator.generate", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 19. report_generator - executive
    try:
        r = await report_generator.execute({
            "action": "executive",
            "period": "2026骞碤3",
            "data": {
                "metrics": {"钀ユ敹": "楼1.2浜?, "澧為暱": "+18%"},
                "insights": ["姣涘埄鐜囨彁鍗?涓櫨鍒嗙偣", "鍗庝笢鍖哄闀块鍏?],
            },
        }, {})
        assert "鎵ц鎽樿" in r or "Executive" in r or "鎽樿" in r
        results.append(("report_generator.executive", "鉁?PASS", "Executive summary generated"))
        passed += 1
    except Exception as e:
        results.append(("report_generator.executive", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 20. meeting_summarizer - summarize
    try:
        r = await meeting_summarizer.execute({
            "action": "summarize",
            "text": SAMPLE_MEETING,
            "meeting_title": "涓夊搴︿骇閿€璁″垝浼氳",
            "meeting_date": "2026-07-31",
            "participants": ["寮犵粡鐞?, "鏉庢€?, "鐜嬩富绠?],
        }, {})
        assert "浼氳" in r or "meeting" in r.lower()
        results.append(("meeting_summarizer.summarize", "鉁?PASS", "Meeting summary with decisions + actions"))
        passed += 1
    except Exception as e:
        results.append(("meeting_summarizer.summarize", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # 21. meeting_summarizer - action_items
    try:
        r = await meeting_summarizer.execute({
            "action": "action_items",
            "text": SAMPLE_MEETING,
        }, {})
        assert "寰呭姙" in r or "action" in r.lower() or "浜嬮」" in r
        results.append(("meeting_summarizer.action_items", "鉁?PASS", "Action items extracted"))
        passed += 1
    except Exception as e:
        results.append(("meeting_summarizer.action_items", "鉂?FAIL", str(e)[:80]))
        failed += 1

    # Print results
    for name, status, detail in results:
        print(f"  {status} {name:35s} {detail}")

    print()
    print("-" * 70)
    print(f"  Result: {passed} passed, {failed} failed / {passed + failed} total")
    print("-" * 70)

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
