"""Regression cases for resident diagnostics, endpoint and intent hardening."""
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "lumen-pc"), str(ROOT / "lumen-core"), str(ROOT / "tools")]


def test_endpoint_consistency(monkeypatch):
    from core_endpoint import core_url, local_bind, is_gaia_health
    monkeypatch.setenv("LUMEN_PORT", "8091")
    monkeypatch.delenv("LUMEN_CORE_URL", raising=False)
    monkeypatch.delenv("LUMEN_HOST", raising=False)
    monkeypatch.setenv("LUMEN_ASSISTANT_NAME", "GAIA")
    assert core_url() == "http://127.0.0.1:8091"
    assert local_bind(core_url()) == ("127.0.0.1", 8091)
    with pytest.raises(ValueError):
        local_bind("http://127.0.0.1:8090")
    assert not is_gaia_health({"status": "online"})
    assert not is_gaia_health({"name": "Bridge", "version": "1", "status": "online"})
    assert is_gaia_health({"name": "GAIA", "version": "2.0", "status": "online"})


def test_doctor_detects_broken_python(tmp_path):
    from gaia_doctor_v2 import syntax_check
    folder = tmp_path / "lumen-pc"
    folder.mkdir()
    (folder / "broken.py").write_text("if (True:\n    pass\n", encoding="utf-8")
    result = syntax_check(tmp_path)
    assert result["status"] == "FAIL"
    assert result["failures"][0]["file"].endswith("broken.py")


def test_stale_startup(monkeypatch):
    import gaia_startup
    monkeypatch.setattr(gaia_startup, "command", lambda: "current")
    assert gaia_startup.registered_status("old")["status"] == "STALE_OR_CUSTOM"
    assert gaia_startup.registered_status("current")["status"] == "ENABLED"


def test_polite_and_negative_intent():
    from action_intent import detect_action
    assert detect_action("GAIA, por favor, puedes abrir VS Code").name == "open_vscode"
    assert detect_action("No abrir VS Code") is None
