# -*- coding: utf-8 -*-
"""HybridMemory 增强测试：情节→语义压缩（consolidate）。"""
import io, sys, importlib.util, tempfile, shutil
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

mem = _load("memhybrid", "gleanchwah/core/memory_hybrid.py")

passed, failed = [], []
def check(name, cond):
    (passed if cond else failed).append(name)
    print(("[OK]  " if cond else "[FAIL] ") + name)

tmp = tempfile.mkdtemp()
try:
    hm = mem.HybridMemory(memory_dir=tmp, enable_vector=False)
    L1 = mem.LAYER_L1
    # 三条高度相似的 L1 情节记忆（字符 2gram 重叠高）
    hm.ingest("新昌基地7月PE发货1.2万吨", source="d1", layer=L1)
    hm.ingest("新昌基地7月PE发货1.25万吨", source="d2", layer=L1)
    hm.ingest("新昌基地7月PE发货1.3万吨", source="d3", layer=L1)
    # 一条明显不同的
    hm.ingest("衢州基地7月PVC发货0.8万吨", source="d4", layer=L1)
    before = hm.stats()["total"]
    check("合并前共 4 条", before == 4)

    plans = hm.consolidate(similarity=0.7, dry_run=False)
    check("形成合并簇", len(plans) >= 1)
    check("簇含 3 条相似记忆", any(p["cluster_size"] == 3 for p in plans))
    after = hm.stats()["total"]
    check("合并后条目减少(<=2)", after <= 2)
    # 检索仍能命中合并后的语义记忆
    hits = hm.search("新昌 PE 发货", top_k=3)
    joined = "\n".join(h.content for h in hits)
    check("检索命中合并后的语义记忆", "新昌基地7月PE发货" in joined)
    hm.close()
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
print(f"通过 {len(passed)} / {len(passed)+len(failed)}")
if failed:
    print("失败项:", failed)
sys.exit(1 if failed else 0)
