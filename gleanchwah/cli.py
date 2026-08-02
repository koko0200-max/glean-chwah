"""拾遗 CLI — run, config, skill, agent management."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Any

from gleanchwah import __version__
from gleanchwah.config import load_config
from gleanchwah.core.agent import UnifiedAgent
from gleanchwah.core.bootstrap import bootstrap
from gleanchwah.i18n import _
from gleanchwah.sandbox.run_ledger import DEFAULT_LEDGER_PATH

logger = logging.getLogger("gleanchwah.cli")

DATA_DIR = Path.home() / ".gleanchwah"


def _init_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_run(args: argparse.Namespace) -> None:
    """Run an interactive 拾遗 session."""
    config = load_config()
    _init_logging(args.verbose)
    ctx = bootstrap()

    agent_id = args.agent or "default"
    agent_cfg = ctx.agent_manager.get(agent_id)
    if agent_cfg is None:
        from gleanchwah.types import AgentConfig

        agent_cfg = AgentConfig(
            id=agent_id,
            name=agent_id,
            model=args.model or config.get("llm", {}).get("model", "deepseek-v4-flash"),
        )
        ctx.agent_manager.create(agent_cfg)

    agent = UnifiedAgent(
        config=agent_cfg,
        model_factory=ctx.model_factory,
        memory=ctx.memory,
        skills=ctx.skill_system,
        event_bus=ctx.event_bus,
        learning_loop=ctx.learning_loop,
        guard_memory=ctx.guard_memory,
        guard_llm=ctx.guard_llm,
        ledger_path=DEFAULT_LEDGER_PATH,
    )

    print(_("cli.welcome", version=__version__, agent_id=agent_id))
    print(_("cli.model", model=agent_cfg.model))
    print(_("cli.skills_loaded", count=len(ctx.skill_system.list())))
    print(_("cli.exit_hint") + "\n")

    async def interactive_loop() -> None:
        nonlocal agent
        while True:
            try:
                query = input(">>> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n" + _("cli.goodbye"))
                return
            if not query:
                continue
            if query.lower() in ("exit", "quit", "/exit", "/quit"):
                break
            print()
            try:
                async for chunk in agent.run_stream(query):
                    print(chunk, end="", flush=True)
                print("\n")
            except Exception as e:
                logger.exception("Error processing query")
                print(f"\n⚠️  Error: {e}\n")

    try:
        asyncio.run(interactive_loop())
    except KeyboardInterrupt:
        print("\n" + _("cli.goodbye"))


def cmd_config(args: argparse.Namespace) -> None:
    """Show or set configuration."""
    import json

    from gleanchwah.config import load_config, save_config

    if args.action == "show":
        cfg = load_config()
        print(_("cli.config_show"))
        print(json.dumps(cfg, indent=2, default=str, ensure_ascii=False))
        return

    if args.action == "set":
        if not args.key or ("=" not in args.key and not args.value):
            print("Usage: gleanchwah config set llm.model=deepseek-v4-flash")
            print("       gleanchwah config set llm.api_key sk-xxx")
            sys.exit(1)

        cfg = load_config()

        if "=" in args.key:
            key, value = args.key.split("=", 1)
        else:
            key, value = args.key, args.value

        parts = key.split(".")
        section = parts[0]
        field = parts[1] if len(parts) > 1 else None

        if section not in cfg:
            print(
                _(
                    "api.error.validation",
                    detail=f"Unknown section: {section} (available: llm, memory, desktop, learning)",
                )
            )
            sys.exit(1)

        if field:
            if field not in cfg[section]:
                print(_("api.error.validation", detail=f"Unknown field: {key}"))
                sys.exit(1)
            old_val = cfg[section][field]
            if isinstance(old_val, bool):
                value = value.lower() in ("true", "1", "yes")
            elif isinstance(old_val, int):
                value = int(value)
            elif isinstance(old_val, float):
                value = float(value)
            cfg[section][field] = value
            print(_("cli.config_set", key=key, value=value))
        else:
            try:
                cfg[section] = json.loads(value)
            except json.JSONDecodeError:
                print("Whole-section replace requires JSON format")
                sys.exit(1)

        from gleanchwah.config import save_config

        save_config(cfg)
        print("Config saved to ~/.gleanchwah/config.json")


def cmd_skills(args: argparse.Namespace) -> None:
    """List or search skills."""
    _init_logging()
    ctx = bootstrap()
    skills = ctx.skill_system

    results = skills.find(args.query) if args.query else skills.list(category=args.category)

    print(f"{'Name':<30} {'Category':<16} {'State':<10} {'Source':<12} {'Uses':>5}")
    print("-" * 80)
    for s in results:
        state = s.state.value if hasattr(s.state, "value") else s.state
        source = s.source.value if hasattr(s.source, "value") else s.source
        print(f"{s.name:<30} {s.category:<16} {state:<10} {source:<12} {s.use_count:>5}")
    print(f"\n{_('cli.skills_title', count=len(results))}")


def cmd_skill(args: argparse.Namespace) -> None:
    """统一技能包管理（install/uninstall/update/info/search/list/init/pack）。"""
    from gleanchwah.skills.manager import SkillManager

    mgr = SkillManager()
    action = args.action

    handlers = {
        "install": lambda: _skill_install(mgr, args),
        "uninstall": lambda: _skill_uninstall(mgr, args),
        "update": lambda: _skill_update(mgr, args),
        "info": lambda: _skill_info(mgr, args),
        "search": lambda: _skill_search(mgr, args),
        "list": lambda: _skill_list(mgr, args),
        "init": lambda: _skill_init(mgr, args),
        "pack": lambda: _skill_pack(mgr, args),
    }
    handler = handlers.get(action)
    if handler:
        handler()


def _skill_install(mgr: Any, args: argparse.Namespace) -> None:
    result = mgr.install(args.target, force=getattr(args, "force", False))
    print(result.message)
    if result.warnings:
        for w in result.warnings:
            print(f"  ⚠ {w}")
    if not result.success:
        sys.exit(1)


def _skill_uninstall(mgr: Any, args: argparse.Namespace) -> None:
    result = mgr.uninstall(args.target)
    print(result.message)
    if not result.success:
        sys.exit(1)


def _skill_update(mgr: Any, args: argparse.Namespace) -> None:
    results = mgr.update(getattr(args, "target", None))
    for r in results:
        print(f"  {r.name}: {r.message}")


def _skill_info(mgr: Any, args: argparse.Namespace) -> None:
    info = mgr.info(args.target)
    if info is None:
        print(f"❌ 技能 '{args.target}' 未安装")
        sys.exit(1)
    print(f"Name:        {info.name}")
    print(f"Version:     {info.version}")
    print(f"Category:    {info.category}")
    print(f"Description: {info.description}")
    print(f"Source:      {info.source}")
    print(f"Path:        {info.path}")
    if info.installed_at:
        print(f"Installed:   {info.installed_at}")


def _skill_search(mgr: Any, args: argparse.Namespace) -> None:
    results = mgr.search(args.target, local_only=getattr(args, "local", False))
    if not results:
        print(f"未找到匹配 '{args.target}' 的技能")
        return
    print(f"\n找到 {len(results)} 个技能:\n")
    for s in results:
        src_tag = "✓" if s.get("_source") == "installed" else " "
        print(
            f"  {src_tag} {s.get('name', '?'):<30} v{s.get('version', '?'):<10} {s.get('_source', '')}"
        )


def _skill_list(mgr: Any, args: argparse.Namespace) -> None:
    installed = mgr.list_installed(category=getattr(args, "category", None))
    if not installed:
        print("未安装任何技能。用 `gleanchwah skill install <name>` 开始。")
        return
    print(f"\n已安装技能 ({len(installed)}):\n")
    print(f"  {'Name':<30} {'Version':<10} {'Category':<16} {'Source':<12}")
    print(f"  {'-' * 70}")
    for s in installed:
        print(f"  {s.name:<30} {s.version:<10} {s.category:<16} {s.source:<12}")


def _skill_init(mgr: Any, args: argparse.Namespace) -> None:
    result = mgr.init_skeleton(
        name=args.target,
        category=getattr(args, "category", "general"),
        author=getattr(args, "author", "unknown"),
        description=getattr(args, "description", ""),
    )
    print(result.message)
    if result.success:
        print("  ├── skill.py")
        print("  ├── SKILL.md")
        print("  ├── plugin.json")
        print("  └── tests/test_skill.py")
        print(f"\n下一步: cd {args.target} && gleanchwah skill search <query>")
    else:
        sys.exit(1)


def _skill_pack(mgr: Any, args: argparse.Namespace) -> None:
    pack_action = getattr(args, "pack_action", "list")
    if pack_action == "list":
        packs = mgr.list_packs()
        if not packs:
            print("无可用技能包。")
            return
        print(f"\n可用技能包 ({len(packs)}):\n")
        for p in packs:
            print(
                f"  {p.get('name', '?'):<30} v{p.get('version', '?'):<10} {p.get('description', '')[:50]}"
            )
            skills = p.get("skills", [])
            if skills:
                print(f"    技能: {', '.join(skills)}")
    elif pack_action == "install":
        result = mgr.install_pack(args.target, force=getattr(args, "force", False))
        print(result.message)
        if result.warnings:
            for w in result.warnings:
                print(f"  ⚠ {w}")
        if not result.success:
            sys.exit(1)


def cmd_agents(args: argparse.Namespace) -> None:
    """List or manage agents."""
    _init_logging()
    ctx = bootstrap()
    agents = ctx.agent_manager

    if args.action == "list":
        print(f"{'ID':<20} {'Name':<20} {'Model':<30} {'Skills':>6}")
        print("-" * 80)
        for a in agents.list():
            print(f"{a.id:<20} {a.name:<20} {a.model:<30} {len(a.skills):>6}")
    elif args.action == "create":
        from gleanchwah.types import AgentConfig

        cfg = AgentConfig(
            id=args.name,
            name=args.name,
            model=args.model or ctx.config.get("llm", {}).get("model", "deepseek-v4-flash"),
        )
        agents.create(cfg)
        print(_("common.done") + f" — Agent '{args.name}' created")
    elif args.action == "delete":
        agents.delete(args.name)
        print(f"✅ Agent '{args.name}' deleted")
    elif args.action == "switch":
        agents.switch(args.name)
        print(f"✅ Switched to agent '{args.name}'")


def cmd_kits(args: argparse.Namespace) -> None:
    """List or apply expert kits."""
    _init_logging()
    ctx = bootstrap()
    kits = ctx.expert_kits

    if args.action == "list":
        print(f"{'Name':<20} {'Description':<40} {'Skills':>6}")
        print("-" * 70)
        for k in kits.list():
            print(f"{k.name:<20} {k.description:<40} {len(k.skills):>6}")
    elif args.action == "apply":
        result = kits.apply(args.kit, ctx.skill_system)
        if result:
            print(f"✅ Kit '{args.kit}' applied ({len(result)} skills activated)")
        else:
            print(f"❌ Kit '{args.kit}' not found")


def cmd_learning(args: argparse.Namespace) -> None:
    """View learning traces and pending proposals."""
    _init_logging()
    ctx = bootstrap()

    if args.action == "traces":
        traces = ctx.tracker.list_recent(limit=args.limit or 20)
        print(f"{'ID':<36} {'Query':<40} {'Success':<8} {'Tokens':>8} {'Time':>20}")
        print("-" * 115)
        for t in traces:
            print(
                f"{t.trace_id:<36} {t.query[:38]:<40} {'✅' if t.success else '❌':<8} {t.tokens_used:>8} {t.end_time or '...':>20}"
            )
    elif args.action == "pending":
        pending = ctx.nudge.pending()
        if pending:
            print(f"{'Skill Name':<25} {'Description':<40} {'Confidence':>10}")
            print("-" * 80)
            for p in pending:
                print(
                    f"{p.name:<25} {p.description[:38]:<40} {getattr(p, '_confidence', 0.0):>10.2f}"
                )
        else:
            print("No pending skill proposals.")
    elif args.action == "accept":
        ctx.nudge.accept(args.skill, ctx.skill_system)
        print(f"✅ Skill '{args.skill}' accepted")
    elif args.action == "reject":
        ctx.nudge.reject(args.skill, ctx.skill_system)
        print(f"✅ Skill '{args.skill}' rejected")

    elif args.action == "self-rotate":
        """读账本 → 定位不健康技能 → 用真实指标进化（闭环自转一次）。"""
        from gleanchwah.learning.self_tuner import SelfTuner
        from gleanchwah.sandbox.run_ledger import RunLedger

        ledger = RunLedger(args.ledger)
        tuner = SelfTuner(use_engine=args.engine)
        plan = tuner.run_once(
            ledger,
            skill_resolver=ctx.skill_system.get,
            min_runs=args.min_runs,
            fitness_floor=args.fitness_floor,
            success_floor=args.success_floor,
            auto_evolve=not args.no_evolve,
        )
        print(f"🔄 自转完成：{plan.summary_line()}")
        for d in plan:
            tag = "🧬 进化" if d.action == "evolve" else "✅ 跳过"
            print(f"  {tag} {d.skill} — {d.reason}")

    elif args.action == "dashboard":
        """生成账本学习看板 (HTML)。"""
        from gleanchwah.learning.ledger_dashboard import main as dash_main

        argv = ["--ledger", args.ledger]
        if args.out:
            argv += ["--out", args.out]
        dash_main(argv)


def cmd_evolve(args: argparse.Namespace) -> None:
    """对指定技能执行 GEP 自我调教进化。"""
    _init_logging()
    ctx = bootstrap()

    # 查找技能（兼容连字符/下划线命名）
    skill = ctx.skill_system.get(args.skill)
    if skill is None:
        found = ctx.skill_system.find(args.skill)
        if found:
            skill = found[0]
    if skill is None:
        print(f"❌ 未找到技能 '{args.skill}'。可用 `gleanchwah skills` 查看。")
        sys.exit(1)

    from gleanchwah.learning.nudge_bridge import NudgeBridge
    from gleanchwah.learning.self_tuner import SelfTuner

    # Nudge 硬门控：低置信度变异会被拦截，保护技能不被盲目改写
    tuner = SelfTuner(
        nudge_bridge=NudgeBridge(),
        use_llm=args.llm,
        seed=args.seed,
    )

    scorer_label = "本地小模型(Qwen3-4B)" if args.llm else "启发式"
    print(f"🧬 开始对技能 '{skill.name}' 自我调教（{args.generations} 代，评分：{scorer_label}）\n")

    report = tuner.evolve(skill, generations=args.generations)

    # 真实指标测量结果
    if report.real_metrics:
        rm = report.real_metrics
        print(
            f"📊 真实运行指标（实际跑了 {rm['cases_run']} 个用例）: "
            f"成功率={rm['success_rate']:.2f} 平均耗时={rm['latency_ms']:.1f}ms "
            f"输出质量={rm['feedback']:.2f}\n"
        )
    else:
        print("📊 指标来源: 默认指标（技能无法实际运行测量）\n")

    print(f"初始基因数: {report.initial_genes}")
    print(f"{'代':<4} {'变异策略':<20} {'适应度':<18} {'评分':<10} {'门控':<8}")
    print("-" * 70)
    for s in report.steps:
        parent = f"{s.parent_fitness:.3f}" if s.parent_fitness is not None else "  -  "
        gate = "✅通过" if s.gate_passed else "⛔拦截"
        print(
            f"g{s.generation:<3} {s.strategy:<20} {parent} → {s.fitness:.3f}  {s.scorer:<10} {gate}"
        )

    trend = report.fitness_trend
    if trend:
        improved = "📈 上升" if len(trend) > 1 and trend[-1] > trend[0] else "➡️ 平稳"
        print(
            f"\n最终适应度: {report.final_fitness:.3f}（趋势 {improved}: "
            f"{' → '.join(f'{x:.3f}' for x in trend)}）"
        )
        print("✅ 自我调教完成。进化记录已写入审计（~/.gleanchwah/data/gep.db）。")
    else:
        print("\n⚠️ 未产生有效进化（可能被门控拦截或无候选变异）。")


def cmd_desktop(args: argparse.Namespace) -> None:
    """Start the Desktop API + UI."""
    _init_logging(args.verbose)
    ctx = bootstrap()
    config = ctx.config

    port = args.port or config.get("desktop", {}).get("api_port", 8765)
    host = args.host or config.get("desktop", {}).get("host", "127.0.0.1")

    (DATA_DIR / "data").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "memories").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "documents").mkdir(parents=True, exist_ok=True)

    os.environ["API_PORT"] = str(port)

    logger.debug("GleanChwah desktop starting on %s:%s", host, port)

    project_root = Path(__file__).resolve().parent.parent
    api_script = project_root / "desktop" / "server" / "api.py"

    import subprocess

    if args.electron:
        logger.debug("Launching Electron...")
        desktop_dir = project_root / "desktop"
        subprocess.Popen(
            ["npx", "electron", "."],
            cwd=str(desktop_dir),
            env={**os.environ, "NODE_ENV": os.environ.get("NODE_ENV", "development")},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    api_proc = subprocess.Popen(
        [sys.executable, str(api_script)],
        env=os.environ,
    )
    try:
        api_proc.wait()
    except KeyboardInterrupt:
        api_proc.terminate()
        api_proc.wait()


def cmd_install_deps(args: argparse.Namespace) -> None:
    """Install optional heavy dependencies."""
    from gleanchwah.scripts.install_deps import install_group, show_status

    if args.group == "status":
        show_status()
        return

    if args.group == "heavy":
        ok_ml = install_group("ml", yes=args.yes)
        ok_vec = install_group("vector", yes=args.yes)
        sys.exit(0 if (ok_ml and ok_vec) else 1)

    success = install_group(args.group, yes=args.yes)
    sys.exit(0 if success else 1)


def cmd_kb(args: argparse.Namespace) -> None:
    """Manage knowledge bases (build / list / search)."""

    from gleanchwah.rag.kb_manager import KBManager

    try:
        kb = KBManager()
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  无法初始化知识库（RAG 依赖缺失？运行 `gleanchwah install-deps rag`）: {e}")
        sys.exit(1)

    action = args.action
    handler = _KB_ACTION_HANDLERS.get(action)
    if handler is None:
        print(f"未知操作: {action}")
        return
    handler(kb, args)


def _kb_list(kb, args: argparse.Namespace) -> None:
    kbs = kb.list_kbs()
    if not kbs:
        print("（无知识库）")
        return
    for k in kbs:
        print(f"• {k.name}  — {k.description or ''}  ({kb.get_chunk_count(k.name)} chunks)")


def _kb_build(kb, args: argparse.Namespace) -> None:

    name = args.name
    if not name:
        print("⚠️  需要 -n/--name 指定知识库名称")
        sys.exit(1)
    try:
        kb.create_kb(name, args.description or "")
    except Exception as _exc:  # noqa: BLE001 — already exists is fine
        pass
    files = _collect_kb_files(args)
    if files is None:
        return
    total = _add_kb_files(kb, name, files)
    print(f"✅ 知识库 '{name}' 构建完成：共 {total} chunks（{len(files)} 文件）")


def _collect_kb_files(args: argparse.Namespace):
    from pathlib import Path

    target = Path(args.path)
    files: list[Path] = []
    if target.is_dir():
        exts = ("*.md", "*.txt", "*.pdf", "*.docx", "*.html", "*.json", "*.csv", "*.rst")
        for ext in exts:
            files.extend(target.rglob(ext))
    elif target.is_file():
        files = [target]
    else:
        print(f"⚠️  路径不存在: {args.path}")
        sys.exit(1)
    return files


def _add_kb_files(kb, name: str, files) -> int:
    total = 0
    for f in files:
        try:
            n = kb.add_file(f, kb_name=name)
            total += n
            print(f"  + {f}  → {n} chunks")
        except Exception as e:  # noqa: BLE001
            print(f"  ✗ {f}: {e}")
    return total


def _kb_search(kb, args: argparse.Namespace) -> None:
    if not args.query:
        print("⚠️  需要 -q/--query")
        sys.exit(1)
    res = kb.search(args.query, kb_name=args.name, top_k=args.top_k)
    if not res.chunks:
        print("（无结果）")
        return
    for i, c in enumerate(res.chunks[: args.top_k or len(res.chunks)], 1):
        src = c.metadata.get("source", "") if c.metadata else ""
        print(f"{i}. [{c.score:.3f}] {src}\n   {c.text[:200]}")


_KB_ACTION_HANDLERS = {
    "list": _kb_list,
    "build": _kb_build,
    "search": _kb_search,
}


def _add_run_parser(sub: Any) -> None:
    p_run = sub.add_parser("run", help="Start interactive agent session")
    p_run.add_argument("-a", "--agent", default="default", help="Agent ID")
    p_run.add_argument("-m", "--model", default="", help="Model override")
    p_run.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")
    p_run.set_defaults(func=cmd_run)


def _add_config_parser(sub: Any) -> None:
    p_cfg = sub.add_parser("config", help="Show / set configuration")
    p_cfg.add_argument("action", nargs="?", default="show", choices=["show", "set"], help="Action")
    p_cfg.add_argument("key", nargs="?", default="", help="Config key (e.g. llm.model)")
    p_cfg.add_argument("value", nargs="?", default="", help="Config value")
    p_cfg.set_defaults(func=cmd_config)


def _add_skills_parser(sub: Any) -> None:
    p_sk = sub.add_parser("skills", help="List/search skills")
    p_sk.add_argument(
        "action",
        nargs="?",
        default="list",
        choices=["list", "search"],
        help="list (default) or search",
    )
    p_sk.add_argument("-q", "--query", help="Search query")
    p_sk.add_argument("-c", "--category", help="Filter by category")
    p_sk.set_defaults(func=cmd_skills)


def _add_skill_parser(sub: Any) -> None:
    """统一技能包管理子命令 (opkg-style install)。"""
    p_sk = sub.add_parser(
        "skill",
        help="技能包管理 (install/uninstall/update/info/search/list/init/pack)",
    )
    p_sk.add_argument(
        "action",
        choices=["install", "uninstall", "update", "info", "search", "list", "init", "pack"],
        help="操作",
    )
    p_sk.add_argument(
        "target",
        nargs="?",
        default="",
        help="技能名/路径/openpackage://name (install/uninstall/info/search/init) 或 pack 名",
    )
    p_sk.add_argument("--force", action="store_true", help="强制覆盖已安装")
    p_sk.add_argument("-c", "--category", default=None, help="分类过滤 (list) 或新技能分类 (init)")
    p_sk.add_argument("--author", default="unknown", help="作者 (init)")
    p_sk.add_argument("--description", default="", help="描述 (init)")
    p_sk.add_argument("--local", action="store_true", help="仅搜索本地 (search)")
    p_sk.add_argument(
        "pack_action",
        nargs="?",
        default="list",
        choices=["list", "install"],
        help="pack 子操作 (list/install)",
    )
    p_sk.set_defaults(func=cmd_skill)


def _add_agents_parser(sub: Any) -> None:
    p_ag = sub.add_parser("agents", help="Manage agents")
    p_ag.add_argument("action", choices=["list", "create", "delete", "switch"], help="Action")
    p_ag.add_argument("name", nargs="?", default="", help="Agent name/id")
    p_ag.add_argument("-m", "--model", help="Model for new agent")
    p_ag.set_defaults(func=cmd_agents)


def _add_kits_parser(sub: Any) -> None:
    p_kt = sub.add_parser("kits", help="Manage expert kits")
    p_kt.add_argument("action", choices=["list", "apply"], help="Action")
    p_kt.add_argument("kit", nargs="?", default="", help="Kit name")
    p_kt.set_defaults(func=cmd_kits)


def _add_desktop_parser(sub: Any) -> None:
    p_desk = sub.add_parser("desktop", help="Start Desktop API + UI")
    p_desk.add_argument("--host", default="127.0.0.1", help="Bind host")
    p_desk.add_argument("-p", "--port", type=int, default=8765, help="API port")
    p_desk.add_argument("--electron", action="store_true", help="Launch Electron window")
    p_desk.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")
    p_desk.set_defaults(func=cmd_desktop)


def _add_learning_parser(sub: Any) -> None:
    p_ln = sub.add_parser("learning", help="Learning loop status")
    p_ln.add_argument(
        "action",
        choices=["traces", "pending", "accept", "reject", "self-rotate", "dashboard"],
        help="Action",
    )
    p_ln.add_argument("skill", nargs="?", default="", help="Skill name")
    p_ln.add_argument("-l", "--limit", type=int, default=20, help="Trace limit")
    p_ln.add_argument(
        "--ledger",
        default=str(DEFAULT_LEDGER_PATH),
        help="RunLedger 路径 (self-rotate / dashboard)",
    )
    p_ln.add_argument("--out", default="", help="输出 HTML 路径 (dashboard)")
    p_ln.add_argument("--min-runs", type=int, default=3, help="纳入评估的最少运行数")
    p_ln.add_argument("--fitness-floor", type=float, default=0.6, help="总适应度阈值")
    p_ln.add_argument("--success-floor", type=float, default=0.7, help="成功率阈值")
    p_ln.add_argument("--engine", action="store_true", help="用 EvolutionEngine 人口搜索")
    p_ln.add_argument("--no-evolve", action="store_true", help="只巡检不实际进化")
    p_ln.set_defaults(func=cmd_learning)


def _add_evolve_parser(sub: Any) -> None:
    p_ev = sub.add_parser("evolve", help="自我调教：对技能执行 GEP 进化")
    p_ev.add_argument("skill", help="Skill name to evolve")
    p_ev.add_argument("-g", "--generations", type=int, default=3, help="进化代数（默认 3）")
    p_ev.add_argument("--llm", action="store_true", help="用本地小模型评分（默认启发式）")
    p_ev.add_argument("--seed", type=int, default=None, help="随机种子（可复现）")
    p_ev.set_defaults(func=cmd_evolve)


def _add_deps_parser(sub: Any) -> None:
    p_deps = sub.add_parser("install-deps", help="Install optional heavy dependencies")
    p_deps.add_argument(
        "group",
        nargs="?",
        default="status",
        choices=["status", "all", "ml", "vector", "rag", "doc", "forecaster", "heavy"],
        help="Dependency group to install",
    )
    p_deps.add_argument("-y", "--yes", action="store_true", help="Skip confirmation")
    p_deps.set_defaults(func=cmd_install_deps)


def _add_kb_parser(sub: Any) -> None:
    p_kb = sub.add_parser("kb", help="管理知识库 (build/list/search)")
    p_kb.add_argument(
        "action",
        nargs="?",
        default="list",
        choices=["list", "build", "search"],
        help="Action",
    )
    p_kb.add_argument("path", nargs="?", default="", help="Path (file or directory) for build")
    p_kb.add_argument("-n", "--name", default="", help="Knowledge base name")
    p_kb.add_argument("-d", "--description", default="", help="KB description (build)")
    p_kb.add_argument("-q", "--query", default="", help="Search query")
    p_kb.add_argument("-k", "--top_k", type=int, default=5, help="Top-K results (search)")
    p_kb.set_defaults(func=cmd_kb)


def main() -> None:
    """GleanChwah CLI entry point."""
    parser = argparse.ArgumentParser(prog="gleanchwah", description="拾遗 — 通用 AI Agent 框架")
    sub = parser.add_subparsers(dest="command", help="Sub-commands")

    _add_run_parser(sub)
    _add_config_parser(sub)
    _add_skills_parser(sub)
    _add_skill_parser(sub)
    _add_agents_parser(sub)
    _add_kits_parser(sub)
    _add_desktop_parser(sub)
    _add_learning_parser(sub)
    _add_evolve_parser(sub)
    _add_deps_parser(sub)
    _add_kb_parser(sub)

    args = parser.parse_args()
    if args.command is None:
        parser.print_help()
        sys.exit(1)
    args.func(args)


if __name__ == "__main__":
    main()
