"""Sandboxed code execution — run Python in a subprocess.

Demonstrates: the built-in ``code-execution`` skill. Code runs in a
separate subprocess with a timeout, and dangerous patterns
(subprocess, os.system, file deletion, ...) are blocked up front.
Expected output: stdout of the snippet, then a blocked-pattern message.

Run (no API key needed):
    python examples/skills/03_code_execution_demo.py
"""

import asyncio

from gleanchwah.skills.builtin import code_execution


async def main() -> None:
    print("Skill meta:", code_execution.skill_meta)

    # 1. A normal snippet — executed in a temp file via a subprocess.
    snippet = "\n".join([
        "total = sum(i * i for i in range(10))",
        "print('sum of squares 0..9 =', total)",
    ])
    result = await code_execution.execute(
        {"language": "python", "code": snippet, "timeout": 15}, {}
    )
    print("Python result:", result)

    # 2. Dangerous code is rejected BEFORE execution.
    evil = "import subprocess; subprocess.run(['rm', '-rf', '/'])"
    blocked = await code_execution.execute(
        {"language": "python", "code": evil}, {}
    )
    print("Dangerous code ->", blocked)

    # 3. The skill also supports "js"/"node" and "shell"/"bash" if the
    #    corresponding runtime is installed on this machine.


if __name__ == "__main__":
    try:
        asyncio.run(main())
        print("✅ 03_code_execution_demo finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
