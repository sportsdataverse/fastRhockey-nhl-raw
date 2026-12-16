"""The daily driver's exit code: a failed scrape turns the run red, and its data still lands.

Runs the real ``scripts/daily_nhl_scraper.sh`` end to end in a throwaway clone with a bare
origin, with ``NHL_RAW_PYTHON`` pointed at a stub that writes one game file and exits with
``STUB_RC``. The scrape call sits inside a ``{ ... } | tee`` block (a subshell), where its
exit code used to be dropped.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "daily_nhl_scraper.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None or os.name != "posix", reason="bash + git")


def _hermetic(tmp_path: Path) -> dict[str, str]:
    """No machine-level git hooks (a developer's global pre-push can block a local push)."""
    (tmp_path / "nohooks").mkdir(exist_ok=True)
    return {
        **os.environ,
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": (tmp_path / "nohooks").as_posix(),
    }


def _git(cwd: Path, *args: str) -> str:
    env = _hermetic(cwd.parent)
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return _make_repo(tmp_path)


def _make_repo(tmp_path: Path) -> Path:
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    env = _hermetic(tmp_path)
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], env=env, check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], env=env, check=True)
    (work / "nhl" / "json").mkdir(parents=True)
    (work / "nhl" / "json" / "1.json").write_text("{}")
    for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
        _git(work, "config", k, v)
    _git(work, "add", ".")
    _git(work, "commit", "-q", "-m", "init")
    _git(work, "push", "-q", "-u", "origin", "HEAD:main")
    stub = tmp_path / "stub_py"
    stub.write_text(
        '#!/usr/bin/env bash\necho \'{"g": 2}\' > nhl/json/2.json\necho "stub scrape"\nexit "${STUB_RC:-0}"\n'
    )
    stub.chmod(0o755)
    return work


def _run(repo: Path, stub_rc: int) -> subprocess.CompletedProcess:
    env = {
        **_hermetic(repo.parent),
        "NHL_RAW_PYTHON": (repo.parent / "stub_py").as_posix(),
        "STUB_RC": str(stub_rc),
        "SDV_ROTATE_LOGS": "/nonexistent",
    }
    return subprocess.run(
        ["bash", SCRIPT.as_posix(), "-s", "2027", "-e", "2027"], cwd=repo, env=env, capture_output=True, text=True
    )


def _pushed_files(repo: Path) -> list[str]:
    _git(repo, "fetch", "-q", "origin")
    return _git(repo, "ls-tree", "-r", "--name-only", "origin/main").split()


def test_a_clean_scrape_exits_zero_and_pushes(repo):
    out = _run(repo, 0)
    assert out.returncode == 0, out.stdout + out.stderr
    assert {"nhl/json/2.json", "logs/fastRhockey_nhl_raw_logfile_2027.log"} <= set(_pushed_files(repo))


def test_a_failed_scrape_exits_nonzero_after_pushing_its_data(repo):
    out = _run(repo, 1)
    assert out.returncode == 1, out.stdout + out.stderr
    assert "nhl_raw_01_scrape exited 1" in out.stdout
    # the data and the log still reached origin before the red exit
    assert {"nhl/json/2.json", "logs/fastRhockey_nhl_raw_logfile_2027.log"} <= set(_pushed_files(repo))


def test_a_rejected_data_push_exits_nonzero(repo):
    _git(repo, "remote", "set-url", "--push", "origin", str(repo.parent / "missing.git"))
    out = _run(repo, 0)
    assert out.returncode == 1, out.stdout + out.stderr
    assert "failed to reach origin" in out.stdout


def test_a_rejected_data_push_is_red_even_when_the_log_push_lands(repo):
    # Only the data commit is refused (origin's pre-receive rejects a tip whose subject is
    # the data commit's); the later log push carries both commits and is accepted. So the
    # red exit can come only from the data push's status leaving the piped subshell.
    # The hook dir is set in origin's own config: git drops GIT_CONFIG_* for the local
    # receive-pack, so the hermetic env does not reach origin.
    hooks = repo.parent / "originhooks"
    hooks.mkdir()
    _git(repo, "--git-dir", str(repo.parent / "origin.git"), "config", "core.hooksPath", hooks.as_posix())
    hook = hooks / "pre-receive"
    hook.write_text(
        "#!/usr/bin/env bash\n"
        "while read -r old new ref; do\n"
        '  case "$(git log -1 --format=%s "$new")" in "NHL Raw Updated"*) exit 1 ;; esac\n'
        "done\n"
    )
    hook.chmod(0o755)
    out = _run(repo, 0)
    assert out.returncode == 1, out.stdout + out.stderr
    assert "failed to reach origin" in out.stdout
    assert "pushed: NHL Raw log update" in out.stdout  # the log push itself succeeded
    assert {"nhl/json/2.json", "logs/fastRhockey_nhl_raw_logfile_2027.log"} <= set(_pushed_files(repo))
