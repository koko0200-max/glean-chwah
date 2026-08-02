import pytest, sys
rc = pytest.main([
    "gleanchwah/tests/",
    "-q",
    "--tb=line",
    "--no-header",
    "-p", "no:cacheprovider",
    "--override-ini=tmpdir_retention_count=0",
])
print("PYTEST_RC=%d" % rc)
sys.exit(0)
