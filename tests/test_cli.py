"""Tests for the xfa-to-acroform CLI."""

import json
import os
import subprocess
import sys

import pytest

from xfa_to_acroform.cli import main

from .conftest import make_plain_pdf_bytes, make_xfa_pdf_bytes


# ── Helpers ───────────────────────────────────────────────────────────────────


def _call_main(argv, expect_exit=0):
    """Invoke cli.main() directly, catching SystemExit.

    Returns the exit code.  Raises AssertionError if the exit code does not
    match *expect_exit* when *expect_exit* is not None.
    """
    with pytest.raises(SystemExit) as exc_info:
        main(argv)
    code = exc_info.value.code
    if expect_exit is not None:
        assert code == expect_exit, (
            f"Expected exit {expect_exit}, got {code} for argv={argv!r}"
        )
    return code


def _run_cli(*args):
    """Run the installed `xfa-to-acroform` entry-point via subprocess.

    Returns a CompletedProcess instance.
    """
    return subprocess.run(
        ["xfa-to-acroform", *args],
        capture_output=True,
        text=True,
    )


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def xfa_file(tmp_path):
    p = tmp_path / "sample_xfa.pdf"
    p.write_bytes(make_xfa_pdf_bytes())
    return str(p)


@pytest.fixture
def plain_file(tmp_path):
    p = tmp_path / "plain.pdf"
    p.write_bytes(make_plain_pdf_bytes())
    return str(p)


# ═══════════════════════════════════════════════════════════════════════════════
# --version
# ═══════════════════════════════════════════════════════════════════════════════


class TestVersion:
    def test_version_subprocess_exits_zero(self):
        result = _run_cli("--version")
        assert result.returncode == 0

    def test_version_output_contains_version(self):
        result = _run_cli("--version")
        # argparse prints to stdout for --version
        output = result.stdout + result.stderr
        assert "0.1.0" in output

    def test_version_via_main_raises_systemexit_0(self):
        """main(["--version"]) must raise SystemExit(0)."""
        with pytest.raises(SystemExit) as exc_info:
            main(["--version"])
        assert exc_info.value.code == 0


# ═══════════════════════════════════════════════════════════════════════════════
# convert sub-command
# ═══════════════════════════════════════════════════════════════════════════════


class TestConvertCommand:
    def test_convert_xfa_exits_zero(self, xfa_file, tmp_path):
        out = str(tmp_path / "out.pdf")
        _call_main(["convert", xfa_file, out], expect_exit=0)

    def test_convert_creates_output_file(self, xfa_file, tmp_path):
        out = str(tmp_path / "out.pdf")
        _call_main(["convert", xfa_file, out], expect_exit=0)
        assert os.path.exists(out)
        assert os.path.getsize(out) > 0

    def test_convert_output_is_valid_pdf(self, xfa_file, tmp_path):
        import pikepdf

        out = str(tmp_path / "out.pdf")
        _call_main(["convert", xfa_file, out], expect_exit=0)
        with pikepdf.open(out) as pdf:
            assert len(pdf.pages) >= 1

    def test_convert_plain_pdf_exits_nonzero(self, plain_file, tmp_path):
        out = str(tmp_path / "out.pdf")
        code = _call_main(["convert", plain_file, out], expect_exit=None)
        assert code != 0

    def test_convert_plain_pdf_prints_error(self, plain_file, tmp_path, capsys):
        out = str(tmp_path / "out.pdf")
        with pytest.raises(SystemExit):
            main(["convert", plain_file, out])
        captured = capsys.readouterr()
        assert "Error" in captured.err or "error" in captured.err.lower()

    def test_convert_subprocess_exit_zero(self, xfa_file, tmp_path):
        out = str(tmp_path / "out.pdf")
        result = _run_cli("convert", xfa_file, out)
        assert result.returncode == 0

    def test_convert_subprocess_plain_pdf_nonzero(self, plain_file, tmp_path):
        out = str(tmp_path / "out.pdf")
        result = _run_cli("convert", plain_file, out)
        assert result.returncode != 0

    def test_convert_subprocess_plain_pdf_stderr_message(self, plain_file, tmp_path):
        out = str(tmp_path / "out.pdf")
        result = _run_cli("convert", plain_file, out)
        assert len(result.stderr) > 0

    def test_convert_with_title_flag(self, xfa_file, tmp_path):
        out = str(tmp_path / "out.pdf")
        _call_main(["convert", xfa_file, out, "--title", "My Custom Form"], expect_exit=0)
        assert os.path.exists(out)

    def test_convert_prints_summary(self, xfa_file, tmp_path, capsys):
        out = str(tmp_path / "out.pdf")
        with pytest.raises(SystemExit):
            main(["convert", xfa_file, out])
        captured = capsys.readouterr()
        assert "Pages" in captured.out or "Fields" in captured.out


# ═══════════════════════════════════════════════════════════════════════════════
# detect sub-command
# ═══════════════════════════════════════════════════════════════════════════════


class TestDetectCommand:
    def test_detect_xfa_exits_zero(self, xfa_file):
        _call_main(["detect", xfa_file], expect_exit=0)

    def test_detect_xfa_prints_has_xfa_true(self, xfa_file, capsys):
        with pytest.raises(SystemExit):
            main(["detect", xfa_file])
        captured = capsys.readouterr()
        assert "True" in captured.out

    def test_detect_xfa_prints_has_xfa_label(self, xfa_file, capsys):
        with pytest.raises(SystemExit):
            main(["detect", xfa_file])
        captured = capsys.readouterr()
        assert "Has XFA" in captured.out

    def test_detect_plain_pdf_exits_one(self, plain_file):
        _call_main(["detect", plain_file], expect_exit=1)

    def test_detect_plain_pdf_prints_false(self, plain_file, capsys):
        with pytest.raises(SystemExit):
            main(["detect", plain_file])
        captured = capsys.readouterr()
        assert "False" in captured.out

    def test_detect_subprocess_xfa_exits_zero(self, xfa_file):
        result = _run_cli("detect", xfa_file)
        assert result.returncode == 0

    def test_detect_subprocess_plain_exits_one(self, plain_file):
        result = _run_cli("detect", plain_file)
        assert result.returncode == 1

    def test_detect_json_flag_valid_json(self, xfa_file, capsys):
        with pytest.raises(SystemExit):
            main(["detect", xfa_file, "--json"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert isinstance(data, dict)

    def test_detect_json_has_xfa_true(self, xfa_file, capsys):
        with pytest.raises(SystemExit):
            main(["detect", xfa_file, "--json"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["has_xfa"] is True

    def test_detect_json_contains_xfa_type(self, xfa_file, capsys):
        with pytest.raises(SystemExit):
            main(["detect", xfa_file, "--json"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "xfa_type" in data

    def test_detect_json_contains_packet_names(self, xfa_file, capsys):
        with pytest.raises(SystemExit):
            main(["detect", xfa_file, "--json"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "packet_names" in data
        assert "template" in data["packet_names"]

    def test_detect_subprocess_json_valid(self, xfa_file):
        result = _run_cli("detect", xfa_file, "--json")
        data = json.loads(result.stdout)
        assert data["has_xfa"] is True


# ═══════════════════════════════════════════════════════════════════════════════
# extract sub-command
# ═══════════════════════════════════════════════════════════════════════════════


class TestExtractCommand:
    def test_extract_exits_zero(self, xfa_file, tmp_path):
        out_dir = str(tmp_path / "packets")
        _call_main(["extract", xfa_file, "--output-dir", out_dir], expect_exit=0)

    def test_extract_creates_template_xml(self, xfa_file, tmp_path):
        out_dir = str(tmp_path / "packets")
        _call_main(["extract", xfa_file, "--output-dir", out_dir], expect_exit=0)
        assert os.path.exists(os.path.join(out_dir, "template.xml"))

    def test_extract_template_xml_non_empty(self, xfa_file, tmp_path):
        out_dir = str(tmp_path / "packets")
        _call_main(["extract", xfa_file, "--output-dir", out_dir], expect_exit=0)
        path = os.path.join(out_dir, "template.xml")
        assert os.path.getsize(path) > 0

    def test_extract_creates_output_dir(self, xfa_file, tmp_path):
        out_dir = str(tmp_path / "new_dir" / "packets")
        _call_main(["extract", xfa_file, "--output-dir", out_dir], expect_exit=0)
        assert os.path.isdir(out_dir)

    def test_extract_subprocess_creates_template(self, xfa_file, tmp_path):
        out_dir = str(tmp_path / "sub_packets")
        result = _run_cli("extract", xfa_file, "--output-dir", out_dir)
        assert result.returncode == 0
        assert os.path.exists(os.path.join(out_dir, "template.xml"))
