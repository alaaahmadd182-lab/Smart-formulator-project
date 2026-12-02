import pathlib
import subprocess
import sys

OUTPUTS = pathlib.Path(__file__).resolve().parents[1] / "outputs"


def test_coverage_report_runs_and_flags_nothing_missing():
    script = pathlib.Path(__file__).resolve().parents[1] / "run_validation_coverage_report.py"
    result = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, cwd=str(script.parents[2])
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (OUTPUTS / "validation_coverage_report.csv").is_file()
    assert (OUTPUTS / "validation_coverage_report.md").is_file()
    report_text = (OUTPUTS / "validation_coverage_report.md").read_text(encoding="utf-8")
    assert "missing_expected_column" not in report_text or "## Missing expected columns" not in report_text
