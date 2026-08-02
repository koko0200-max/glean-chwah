import subprocess
import sys

result = subprocess.run(
    [sys.executable, "-m", "pytest", "gleanchwah/tests/", "-q", "--tb=no"],
    capture_output=True,
    text=True,
    cwd=r"D:\GleanChwah0.9.2\glean-chwah",
)
lines = (result.stdout + result.stderr).strip().splitlines()
for line in lines[-5:]:
    print(line)
