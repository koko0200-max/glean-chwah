"""Calculator skill end-to-end — safe math evaluation.

Demonstrates: the built-in ``calculator`` skill, which parses the
expression with ``ast`` and only allows whitelisted operators/functions
(no arbitrary code execution).
Expected output: results for four expressions, and a blocked attempt.

Run (no API key needed):
    python examples/skills/02_calculator_demo.py
"""

import asyncio

from gleanchwah.skills.builtin import calculator


async def main() -> None:
    print("Skill meta:", calculator.skill_meta)

    expressions = [
        "2 + 2 * 10",
        "sqrt(144) + 2 ** 10",
        "sin(pi / 2) + cos(0)",
        "round(log10(1000), 2)",
    ]

    # Each built-in skill exposes: async execute(args: dict, context: dict)
    for expr in expressions:
        result = await calculator.execute({"expr": expr}, {})
        print(f"{expr:<28} = {result}")

    # Safety: names outside the whitelist are rejected, not executed.
    blocked = await calculator.execute(
        {"expr": "__import__('os').system('echo pwned')"}, {}
    )
    print("Malicious input ->", blocked)


if __name__ == "__main__":
    try:
        asyncio.run(main())
        print("✅ 02_calculator_demo finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
