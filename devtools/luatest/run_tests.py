"""Run the fake-engine test suite. Usage:  devtools\\luatest\\.venv\\Scripts\\python -I devtools\\luatest\\run_tests.py [pytest args]

Exits nonzero on failure. xfail (known bug) tests count as passing; an XPASS means a fix landed and the
xfail marker should be removed (reported, but not a failure).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))      # -I drops the script dir from sys.path; the tests import harness

import pytest  # noqa: E402

if __name__ == "__main__":
    args = sys.argv[1:] or ["-q", "-rxXf"]
    sys.exit(pytest.main([str(HERE)] + args + ["-p", "no:cacheprovider", "--rootdir", str(HERE)]))
