#!/usr/bin/env python
"""Learning Loop End-to-End Validation Script.

Runs 10鈥?0 rounds of agent interactions through the full learning pipeline
(Tracker 鈫?Evaluator 鈫?Reflector 鈫?Crystallizer 鈫?Nudge) and reports on
the quality of crystallized skills.

Prerequisites:
    - A valid LLM API key in .env (GLEANCHWAH_LLM_API_KEY)
    - DeepSeek or OpenAI provider configured

Usage::

    # Run with default 15 rounds
    python scripts/validate_learning_loop.py

    # Run with 20 rounds and verbose output
    python scripts/validate_learning_loop.py --rounds 20 --verbose

    # Run with mock LLM (no API key needed, for smoke testing)
    python scripts/validate_learning_loop.py --mock
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

# Ensure the project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from gleanchwah.config import _env_get  # noqa: E402
from gleanchwah.core.agent import UnifiedAgent  # noqa: E402
from gleanchwah.core.event_bus import EventBus  # noqa: E402
from gleanchwah.core.memory import UnifiedMemory  # noqa: E402
from gleanchwah.core.models import ModelFactory  # noqa: E402
from gleanchwah.core.skills import SkillSystem  # noqa: E402
from gleanchwah.learning.crystallizer import Crystallizer  # noqa: E402
from gleanchwah.learning.evaluator import Evaluator  # noqa: E402
from gleanchwah.learning.loop import LearningLoop  # noqa: E402
from gleanchwah.learning.reflector import Reflector  # noqa: E402
from gleanchwah.learning.tracker import Tracker  # noqa: E402
from gleanchwah.types import AgentConfig  # noqa: E402

logger = logging.getLogger("validate_learning")

# 鈹€鈹€ Test Queries 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

# Diverse queries designed to exercise different skill areas
TEST_QUERIES: list[str] = [
    "What is 15% of 240?",
    "Translate 'good morning' to Japanese.",
    "Search the web for the latest news about AI agents.",
    "Write a Python function to reverse a string.",
    "What's the weather like in Beijing today?",
    "Calculate the compound interest on $10,000 at 5% for 3 years.",
    "Create a bar chart showing sales: Q1=100, Q2=150, Q3=120, Q4=180.",
    "Query the database: SELECT name, salary FROM employees WHERE dept = 'Eng'.",
    "Summarize the key points of machine learning in 3 bullet points.",
    "Convert this CSV to JSON: name,age\\nAlice,30\\nBob,25",
    "Find all email addresses in this text: contact us at info@example.com.",
    "Generate a regex to match US phone numbers like (555) 123-4567.",
    "Compress the file report.pdf into a zip archive.",
    "List all running processes and their memory usage.",
    "Schedule a daily backup task at 2 AM.",
]

# 鈹€鈹€ Validation Harness 鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€鈹€

class LearningValidator:
    """Runs end-to-end learning loop validation."""

    def __init__(
        self,
        model_factory: ModelFactory,
        rounds: int = 15,
        verbose: bool = False,
    ) -> None:
        self.model_factory = model_factory
        self.rounds = min(rounds, len(TEST_QUERIES))
        self.verbose = verbose

        # Initialise components
        self.memory = UnifiedMemory()
        self.skills = SkillSystem()
        # Load built-in skills so tool calls can be executed
        builtin_dir = PROJECT_ROOT / "gleanchwah" / "skills" / "builtin"
        loaded = self.skills.scan_directory(builtin_dir)
        logger.info("Loaded %d built-in skills from %s", loaded, builtin_dir)
        self.event_bus = EventBus()

        tracker = Tracker()
        evaluator = Evaluator()
        reflector = Reflector()
        crystallizer = Crystallizer()

        # Nudge bridge: collects skill proposals for inspection
        from gleanchwah.learning.nudge import Nudge
        nudge = Nudge()

        self.learning_loop = LearningLoop(
            tracker=tracker,
            evaluator=evaluator,
            reflector=reflector,
            crystallizer=crystallizer,
            nudge=nudge,
            skill_system=self.skills,
        )

        self.agent = UnifiedAgent(
            config=AgentConfig(
                id="validator",
                model_provider=_env_get("GLEANCHWAH_LLM_PROVIDER", "deepseek"),
                model=_env_get("GLEANCHWAH_LLM_MODEL", "deepseek-v4-flash"),
                system_prompt=(
                    "You are a helpful assistant. Answer concisely. "
                    "When appropriate, use tool calls in ```tool blocks."
                ),
                learning_enabled=True,
            ),
            model_factory=self.model_factory,
            memory=self.memory,
            skills=self.skills,
            event_bus=self.event_bus,
            learning_loop=self.learning_loop,
        )

        self.results: list[dict[str, Any]] = []

    async def run(self) -> dict[str, Any]:
        """Execute the validation rounds and return a summary report."""
        print(f"\n{'='*60}")
        print(f"  Learning Loop Validation 鈥?{self.rounds} rounds")
        print(f"{'='*60}\n")

        start_time = time.monotonic()

        for i in range(self.rounds):
            query = TEST_QUERIES[i]
            print(f"  Round {i+1}/{self.rounds}: {query[:60]}...")

            round_start = time.monotonic()
            try:
                result = await self.agent.run(query)
                elapsed = time.monotonic() - round_start

                trace = result.trace
                round_info = {
                    "round": i + 1,
                    "query": query,
                    "response_length": len(result.response),
                    "tokens_used": trace.tokens_used,
                    "tool_calls": len(trace.tool_calls),
                    "success": trace.success,
                    "error": trace.error,
                    "duration_s": round(elapsed, 2),
                    "memory_ids": result.memory_ids,
                }

                if self.verbose:
                    print(f"    Response: {result.response[:100]}...")
                    print(f"    Tokens: {trace.tokens_used}, Tools: {len(trace.tool_calls)}")

                self.results.append(round_info)

            except Exception as e:
                print(f"    ERROR: {e}")
                self.results.append({
                    "round": i + 1,
                    "query": query,
                    "error": str(e),
                    "success": False,
                })

        total_elapsed = time.monotonic() - start_time

        # Check crystallized skills
        all_skills = self.skills.list() if hasattr(self.skills, 'list') else []
        crystallized = [s for s in all_skills if getattr(s, 'source', '') == 'learning']

        # Build summary
        successful = sum(1 for r in self.results if r.get("success"))
        total_tokens = sum(r.get("tokens_used", 0) for r in self.results)
        total_tools = sum(r.get("tool_calls", 0) for r in self.results)

        summary = {
            "total_rounds": self.rounds,
            "successful": successful,
            "failed": self.rounds - successful,
            "success_rate": f"{successful/self.rounds*100:.1f}%",
            "total_tokens": total_tokens,
            "avg_tokens_per_round": total_tokens // max(self.rounds, 1),
            "total_tool_calls": total_tools,
            "crystallized_skills": len(crystallized),
            "skill_names": [s.name for s in crystallized],
            "total_duration_s": round(total_elapsed, 2),
            "avg_duration_s": round(total_elapsed / max(self.rounds, 1), 2),
        }

        self._print_summary(summary)
        return summary

    def _print_summary(self, summary: dict[str, Any]) -> None:
        print(f"\n{'='*60}")
        print("  Validation Summary")
        print(f"{'='*60}")
        for k, v in summary.items():
            if isinstance(v, list):
                print(f"  {k}:")
                for item in v:
                    print(f"    - {item}")
            else:
                print(f"  {k}: {v}")
        print(f"{'='*60}\n")


async def main():
    parser = argparse.ArgumentParser(description="Learning loop validation")
    parser.add_argument("--rounds", type=int, default=15,
                       help="Number of interaction rounds (max 15)")
    parser.add_argument("--verbose", "-v", action="store_true",
                       help="Verbose output")
    parser.add_argument("--mock", action="store_true",
                       help="Use mock LLM (no API key needed)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    # Load .env
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

    if args.mock:
        print("Using mock LLM provider")
        factory = ModelFactory()
        # Force mock provider
        factory.base_urls.clear()  # no real providers
    else:
        api_key = _env_get("GLEANCHWAH_LLM_API_KEY", "")
        if not api_key or api_key == "YOUR_API_KEY":
            print("ERROR: No valid GLEANCHWAH_LLM_API_KEY found in .env")
            print("Set GLEANCHWAH_LLM_API_KEY in .env or use --mock for smoke testing")
            sys.exit(1)

        provider = _env_get("GLEANCHWAH_LLM_PROVIDER", "deepseek")
        factory = ModelFactory(api_keys={provider: api_key})

    validator = LearningValidator(
        model_factory=factory,
        rounds=args.rounds,
        verbose=args.verbose,
    )

    summary = await validator.run()

    # Save results to file
    output_path = PROJECT_ROOT / "docs" / "learning_validation_report.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps({
        "summary": summary,
        "rounds": validator.results,
    }, indent=2, ensure_ascii=False, default=str))
    print(f"Report saved to: {output_path}")


if __name__ == "__main__":
    asyncio.run(main())