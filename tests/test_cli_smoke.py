from __future__ import annotations

import os
import subprocess
import sys


def test_cli_sample_smoke_runs_successfully() -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = f"src{os.pathsep}{env.get('PYTHONPATH', '')}".strip(os.pathsep)

    result = subprocess.run(
        [sys.executable, "-m", "aidbridge.cli", "--sample", "1", "--funds", "50000"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )

    assert result.returncode == 0, (
        "CLI smoke test failed with non-zero exit code. "
        f"stderr={result.stderr}\nstdout={result.stdout}"
    )
    assert "DecisionStatus" in result.stdout, "CLI output should include DecisionStatus."
    assert "aid_category" in result.stdout, "CLI output should include aid_category."
    assert "requested_amount" in result.stdout, "CLI output should include requested_amount."
    assert "validation_passed" in result.stdout, "CLI output should include validation_passed."
    assert "fraud_score" in result.stdout, "CLI output should include fraud_score."
    assert "need_score" in result.stdout, "CLI output should include need_score."
    assert "recommended_amount" in result.stdout, "CLI output should include recommended_amount."
