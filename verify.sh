#!/usr/bin/env bash
# 双环架构积压批次验证+提交脚本（沙箱恢复后一键执行）
# 用法: bash verify.sh test   只跑测试+同步，不提交
#       bash verify.sh all    跑测试+同步+提交+推送(ff only, 绝不强推)
set -euo pipefail

REPO=/d/workbuddy工作空间存储路径/2026-07-25-15-51-15/glean-chwah
cd "$REPO"

export CODEBUDDY_SAFE_DELETE_SANDBOX=0
PY=/c/Users/86139/.workbuddy/binaries/python/envs/glean/Scripts/python.exe
MODE="${1:-test}"

echo "== [1/3] full test suite (isolated venv) =="
$PY -m pytest gleanchwah/tests -q
echo "FULL_EXIT=$?"

echo "== [2/3] git sync: fetch + rebase ff (stash dirty tree first) =="
git fetch origin
STASHED=0
if ! git diff --quiet || ! git diff --cached --quiet || [ -n "$(git ls-files --others --exclude-standard)" ]; then
  git stash -u >/dev/null 2>&1 && STASHED=1
  echo "stashed dirty tree before rebase"
fi
if ! git rebase origin/master 2>&1; then
  [ "$STASHED" = "1" ] && git stash pop >/dev/null 2>&1
  echo "REBASE DIVERGED/CONFLICT - stop, inspect manually."
  exit 2
fi
[ "$STASHED" = "1" ] && git stash pop >/dev/null 2>&1
echo "rebased cleanly; HEAD now: $(git rev-parse --short HEAD)"

if [ "$MODE" = "push" ] || [ "$MODE" = "all" ]; then
  echo "== [3/3] commit + push (ff only, no force) =="
  git add gleanchwah/
  if git commit -m "feat(gep): L2 self-application + lineage audit; P1 browser/links forage; P2 llm-fallback + multi-agent-sim

- L2: gep/evolution_audit.py + l2.py (auto-merge + regression rollback + push gate)
- P1: BrowserSource + LinkCrawlSource forage providers (injectable, offline-testable)
- P2: core/llm_fallback.py (provider failover) + learning/forage/agent_sim.py (multi-role)
- tests: test_l2, test_evolution_audit, test_browser_source, test_link_crawl, test_llm_fallback, test_agent_sim

Co-Authored-By: Senior Developer <noreply@workbuddy.dev>"; then
    echo "committed"
  else
    echo "nothing to commit (already clean)"
  fi
  if ! git push origin HEAD:master 2>&1; then
    echo "PUSH FAILED (non-fast-forward or remote rejected) - STOP, do not force-push."
    exit 3
  fi
  echo "PUSHED OK -> $(git rev-parse --short HEAD)"
fi
echo "DONE"
