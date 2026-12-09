"""The README's claims, checked by running the demo. Needs no API key."""

import os
import pathlib
import shutil
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
SOURCES = [*HERE.glob("*.py"), *HERE.glob("*.nd")]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """Run host.py from a copy, so output/ is this run's and not a leftover."""
    work = tmp_path_factory.mktemp("crew")
    for src in SOURCES:
        shutil.copy(src, work)
    env = {**os.environ, "CREW_MOCK": "1", "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run(
        [sys.executable, "host.py"], cwd=work, env=env, timeout=120,
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc, work


@pytest.mark.parametrize("line", [
    "[mode] MOCK (no API key)",
    "manager -> delegate(research) -> researcher",
    "[researcher] mcp tools/call research.lookup -> 3 sources found",
    "manager -> delegate(writing) -> writer",
    "[writer] Brief: A one-paragraph brief on electric cargo bikes.",
    "crew done: delegated to [researcher, writer] via A2A coordinator; 1 tool over MCP",
])
def test_the_crew_prints_what_the_readme_shows(run, line):
    assert line in run[0].stdout


@pytest.mark.parametrize("line", [
    "bearer auth enforced: unauthenticated /message:send -> HTTP 401",
    "security: ['bearer']",
    "tools/list -> ['research.lookup', 'research.competitors', 'research.trends']",
    "recalled 2 node(s) from /memory/demo/crew/** by scope path",
])
def test_the_companion_packages_did_the_work(run, line):
    assert line in run[0].stderr


def test_the_writer_artifact_carries_the_research(run):
    text = (run[1] / "output" / "writer.md").read_text(encoding="utf-8")
    assert text.startswith("Brief: ")
    assert "3 sources found" in text


def test_a_failing_writer_fails_the_run(tmp_path):
    # It printed "OK" and exited 0.
    for src in SOURCES:
        shutil.copy(src, tmp_path)
    (tmp_path / "broken.py").write_text(
        "import a2a_client, host\n"
        "real = a2a_client.send_message\n"
        "def send(url, tool, args, *, token=None):\n"
        "    if token:\n"                            # not the auth probe, which sends none
        "        raise RuntimeError('model is down')\n"
        "    return real(url, tool, args)\n"
        "a2a_client.send_message = send\n"
        "raise SystemExit(host.main())\n"
    )
    proc = subprocess.run(
        [sys.executable, "broken.py"], cwd=tmp_path, timeout=120, capture_output=True, text=True,
        encoding="utf-8", env={**os.environ, "CREW_MOCK": "1", "PYTHONIOENCODING": "utf-8"},
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "the writer failed: model is down" in proc.stderr
    assert "FLOW ERROR:" in proc.stderr
    assert "OK. Artifacts" not in proc.stdout


@pytest.mark.parametrize("src", [p for p in SOURCES if p.suffix == ".py" and p.name != "test_showcase.py"],
                         ids=lambda p: p.name)
def test_imports_do_not_depend_on_one_machine(src):
    # The demo once put C:/dev checkouts on sys.path, so it ran on one machine only.
    assert "sys.path" not in src.read_text(encoding="utf-8")


@pytest.mark.parametrize("env, extra", [
    ({}, {}),                                # nothing configured
    ({"ANTHROPIC_API_KEY": "x"}, {"nodus_llm": None}),   # key set, nodus-llm absent
])
def test_no_usable_provider_means_the_mock(monkeypatch, env, extra):
    import llm_provider
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    for name, value in extra.items():
        monkeypatch.setitem(sys.modules, name, value)   # None makes the import fail
    assert llm_provider.get_chat() == (None, None)
