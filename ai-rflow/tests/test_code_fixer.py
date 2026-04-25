"""Tests for the code_fixer module — covers parsing, reading, and patching."""

import json
import os
import tempfile
from unittest.mock import patch

import pytest

from ai_rflow.code_fixer import (
    read_dag_source,
    get_dag_file_path,
    apply_fix,
    _parse_fix_instruction,
)


# ── _parse_fix_instruction ────────────────────────────────────────────────

class TestParseFixInstruction:
    """Test all 4 supported fix instruction formats."""

    # Format 1: JSON
    def test_json_format(self):
        fix = json.dumps({"find": "emial", "replace": "email"})
        f, r = _parse_fix_instruction(fix)
        assert f == "emial"
        assert r == "email"

    def test_json_with_multiline_strings(self):
        fix = json.dumps({"find": "line1\nline2", "replace": "fixed1\nfixed2"})
        f, r = _parse_fix_instruction(fix)
        assert f == "line1\nline2"
        assert r == "fixed1\nfixed2"

    def test_json_missing_find_key(self):
        fix = json.dumps({"replace": "email"})
        f, r = _parse_fix_instruction(fix)
        assert f is None

    def test_json_missing_replace_key(self):
        fix = json.dumps({"find": "emial"})
        f, r = _parse_fix_instruction(fix)
        assert f is None

    def test_json_non_dict_value(self):
        fix = json.dumps(["find", "replace"])
        f, r = _parse_fix_instruction(fix)
        assert f is None

    # Format 2: Arrow notation
    def test_arrow_unicode(self):
        f, r = _parse_fix_instruction("`old_col` → `new_col`")
        assert f == "old_col"
        assert r == "new_col"

    def test_arrow_ascii(self):
        f, r = _parse_fix_instruction("`old_code` -> `new_code`")
        assert f == "old_code"
        assert r == "new_code"

    def test_arrow_fat(self):
        f, r = _parse_fix_instruction("`before` => `after`")
        assert f == "before"
        assert r == "after"

    def test_arrow_with_spaces(self):
        f, r = _parse_fix_instruction("`SELECT * FROM ordrs`  →  `SELECT * FROM orders`")
        assert f == "SELECT * FROM ordrs"
        assert r == "SELECT * FROM orders"

    # Format 3: Replace "X" with "Y"
    def test_replace_double_quotes(self):
        f, r = _parse_fix_instruction('Replace "SELEC" with "SELECT"')
        assert f == "SELEC"
        assert r == "SELECT"

    def test_replace_single_quotes(self):
        f, r = _parse_fix_instruction("Replace 'ordrs' with 'orders'")
        assert f == "ordrs"
        assert r == "orders"

    def test_replace_lowercase(self):
        f, r = _parse_fix_instruction('replace "old" with "new"')
        assert f == "old"
        assert r == "new"

    # Format 4: find/replace in text
    def test_find_replace_in_text(self):
        text = 'find: "emial" replace: "email"'
        f, r = _parse_fix_instruction(text)
        assert f == "emial"
        assert r == "email"

    # Edge cases
    def test_empty_string(self):
        f, r = _parse_fix_instruction("")
        assert f is None
        assert r is None

    def test_none_like_empty(self):
        f, r = _parse_fix_instruction("")
        assert (f, r) == (None, None)

    def test_unparseable_text(self):
        f, r = _parse_fix_instruction("This error needs manual review")
        assert f is None
        assert r is None

    def test_invalid_json_falls_through_to_other_formats(self):
        text = 'not json but Replace "old" with "new"'
        f, r = _parse_fix_instruction(text)
        assert f == "old"
        assert r == "new"


# ── read_dag_source ───────────────────────────────────────────────────────

class TestReadDagSource:
    def test_finds_dag_by_double_quote_id(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dag_file = os.path.join(tmpdir, "my_dag.py")
            content = 'DAG(dag_id="test_dag", schedule=None)'
            with open(dag_file, "w") as f:
                f.write(content)

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                result = read_dag_source("test_dag")
                assert result == content

    def test_finds_dag_by_single_quote_id(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dag_file = os.path.join(tmpdir, "my_dag.py")
            content = "DAG(dag_id='test_dag', schedule=None)"
            with open(dag_file, "w") as f:
                f.write(content)

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                result = read_dag_source("test_dag")
                assert result == content

    def test_returns_none_for_missing_dag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                assert read_dag_source("nonexistent") is None

    def test_skips_non_python_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            txt_file = os.path.join(tmpdir, "not_a_dag.txt")
            with open(txt_file, "w") as f:
                f.write('dag_id="test_dag"')

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                assert read_dag_source("test_dag") is None

    def test_handles_unreadable_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dag_file = os.path.join(tmpdir, "bad.py")
            with open(dag_file, "w") as f:
                f.write('dag_id="test_dag"')
            os.chmod(dag_file, 0o000)

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                result = read_dag_source("test_dag")
            os.chmod(dag_file, 0o644)  # restore for cleanup
            assert result is None

    def test_multiple_dags_in_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for name, dag_id in [("a.py", "dag_a"), ("b.py", "dag_b")]:
                with open(os.path.join(tmpdir, name), "w") as f:
                    f.write(f'DAG(dag_id="{dag_id}")')

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                assert read_dag_source("dag_a") is not None
                assert read_dag_source("dag_b") is not None
                assert read_dag_source("dag_c") is None


# ── get_dag_file_path ─────────────────────────────────────────────────────

class TestGetDagFilePath:
    def test_returns_correct_path(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dag_file = os.path.join(tmpdir, "my_dag.py")
            with open(dag_file, "w") as f:
                f.write('DAG(dag_id="test_dag")')

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                path = get_dag_file_path("test_dag")
                assert path == dag_file

    def test_returns_none_for_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                assert get_dag_file_path("nope") is None


# ── apply_fix ─────────────────────────────────────────────────────────────

class TestApplyFix:
    def _create_dag(self, tmpdir, dag_id, content):
        dag_file = os.path.join(tmpdir, "dag.py")
        with open(dag_file, "w") as f:
            f.write(content)
        return dag_file

    def test_successful_fix(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            content = 'query = "SELECT * FROM ordrs"\ndag_id="fix_dag"'
            self._create_dag(tmpdir, "fix_dag", content)
            fix = json.dumps({"find": "ordrs", "replace": "orders"})

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir), \
                 patch("ai_rflow.code_fixer._backup_dir", return_value=os.path.join(tmpdir, ".bak")):
                report = apply_fix("fix_dag", fix)

            assert report["success"] is True
            with open(os.path.join(tmpdir, "dag.py")) as f:
                assert "orders" in f.read()

    def test_creates_backup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = os.path.join(tmpdir, ".backups")
            content = 'x = "emial"\ndag_id="bk_dag"'
            self._create_dag(tmpdir, "bk_dag", content)
            fix = json.dumps({"find": "emial", "replace": "email"})

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir), \
                 patch("ai_rflow.code_fixer._backup_dir", return_value=backup_dir):
                report = apply_fix("bk_dag", fix)

            assert report["success"] is True
            assert os.path.isdir(backup_dir)
            backups = os.listdir(backup_dir)
            assert len(backups) == 1
            assert backups[0].endswith(".bak")

    def test_backup_contains_original_content(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = os.path.join(tmpdir, ".backups")
            original = 'val = "emial"\ndag_id="orig_dag"'
            self._create_dag(tmpdir, "orig_dag", original)
            fix = json.dumps({"find": "emial", "replace": "email"})

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir), \
                 patch("ai_rflow.code_fixer._backup_dir", return_value=backup_dir):
                report = apply_fix("orig_dag", fix)

            backup_file = report["backup"]
            with open(backup_file) as f:
                assert f.read() == original

    def test_pattern_not_found(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            content = 'x = 1\ndag_id="nf_dag"'
            self._create_dag(tmpdir, "nf_dag", content)
            fix = json.dumps({"find": "nonexistent", "replace": "x"})

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                report = apply_fix("nf_dag", fix)

            assert report["success"] is False
            assert "not found" in report["details"]

    def test_dag_not_found(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                report = apply_fix("missing_dag", '{"find":"x","replace":"y"}')
            assert report["success"] is False
            assert "not found" in report["details"]

    def test_unparseable_fix_instruction(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            content = 'dag_id="parse_dag"\nx = 1'
            self._create_dag(tmpdir, "parse_dag", content)

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir):
                report = apply_fix("parse_dag", "some random text")

            assert report["success"] is False
            assert "Could not parse" in report["details"]

    def test_replaces_only_first_occurrence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            content = 'a = "bug"\nb = "bug"\ndag_id="once_dag"'
            self._create_dag(tmpdir, "once_dag", content)
            fix = json.dumps({"find": "bug", "replace": "fix"})

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir), \
                 patch("ai_rflow.code_fixer._backup_dir", return_value=os.path.join(tmpdir, ".bak")):
                apply_fix("once_dag", fix)

            with open(os.path.join(tmpdir, "dag.py")) as f:
                result = f.read()
            assert result.count("fix") == 1
            assert result.count("bug") == 1

    def test_report_details_contain_find_replace_preview(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            content = 'q = "ordrs"\ndag_id="prev_dag"'
            self._create_dag(tmpdir, "prev_dag", content)
            fix = json.dumps({"find": "ordrs", "replace": "orders"})

            with patch("ai_rflow.code_fixer._dags_dir", return_value=tmpdir), \
                 patch("ai_rflow.code_fixer._backup_dir", return_value=os.path.join(tmpdir, ".bak")):
                report = apply_fix("prev_dag", fix)

            assert "ordrs" in report["details"]
            assert "orders" in report["details"]
