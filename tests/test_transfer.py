"""Skill transfer tests (issue #1): cross-model/workspace skill export/import."""

import os
import subprocess

import pytest

from wikiskill import transfer


def make_ws(root: str, with_skill: str | None = None) -> str:
    d = os.path.join(root, "skills", "active")
    os.makedirs(d, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=d, check=False)
    if with_skill:
        s = os.path.join(d, with_skill)
        os.makedirs(s, exist_ok=True)
        with open(os.path.join(s, "SKILL.md"), "w") as f:
            f.write(f"---\nname: {with_skill}\n---\nbody")
        subprocess.run(["git", "add", "-A"], cwd=d, check=False)
        subprocess.run(["git", "-c", "user.email=wikiskill@local",
                        "-c", "user.name=wikiskill", "commit", "-q",
                        "-m", f"add {with_skill}"], cwd=d, check=False)
    return root


def test_transfer_copies_skills(tmp_path):
    src = make_ws(str(tmp_path / "src"), with_skill="keep-calm")
    dst = make_ws(str(tmp_path / "dst"))
    m = transfer.transfer_skills(src, dst)
    assert m["transferred"] == ["keep-calm"]
    assert os.path.isfile(os.path.join(dst, "skills", "active", "keep-calm", "SKILL.md"))
    # source untouched
    assert transfer.active_skills(src) == ["keep-calm"]
    # destination git history records the transfer (rollback available)
    log = subprocess.run(["git", "-C", os.path.join(dst, "skills", "active"),
                          "log", "--oneline"], capture_output=True, text=True).stdout
    assert "transfer from src" in log


def test_transfer_skips_duplicate_without_force(tmp_path):
    src = make_ws(str(tmp_path / "src"), with_skill="same-skill")
    dst = make_ws(str(tmp_path / "dst"), with_skill="same-skill")
    m = transfer.transfer_skills(src, dst)
    assert m["transferred"] == [] and m["skipped"] == ["same-skill"]
    m2 = transfer.transfer_skills(src, dst, force=True)
    assert m2["transferred"] == ["same-skill"]


@pytest.mark.parametrize("force", [False, True])
def test_transfer_to_self_preserves_local_changes(tmp_path, force):
    ws = make_ws(str(tmp_path / "ws"), with_skill="local")
    skill = tmp_path / "ws" / "skills" / "active" / "local"
    (skill / "SKILL.md").write_text("unstaged edits")
    (skill / "notes.txt").write_text("untracked notes")

    m = transfer.transfer_skills(ws, ws, force=force)

    assert m["transferred"] == [] and m["skipped"] == ["local"]
    assert (skill / "SKILL.md").read_text() == "unstaged edits"
    assert (skill / "notes.txt").read_text() == "untracked notes"
    assert "use --force" not in transfer.format_report(m)


def test_force_skips_shared_skill_but_transfers_other_skills(tmp_path):
    src = make_ws(str(tmp_path / "src"), with_skill="other")
    dst = make_ws(str(tmp_path / "dst"), with_skill="shared")
    shared = tmp_path / "dst" / "skills" / "active" / "shared"
    link = tmp_path / "src" / "skills" / "active" / "shared"
    try:
        link.symlink_to(shared, target_is_directory=True)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f"cannot create symlinks here: {e}")
    (shared / "SKILL.md").write_text("shared edits")
    subprocess.run(["git", "add", "SKILL.md"], cwd=shared, check=True)
    (shared / "notes.txt").write_text("untracked notes")
    status = ["git", "status", "--porcelain", "--", "shared"]
    before = subprocess.check_output(status, cwd=shared.parent)

    m = transfer.transfer_skills(src, dst, force=True)

    assert m["transferred"] == ["other"] and m["skipped"] == ["shared"]
    assert (link / "SKILL.md").read_text() == "shared edits"
    assert subprocess.check_output(status, cwd=shared.parent) == before
    committed = subprocess.check_output(["git", "show", "HEAD:other/SKILL.md"],
                                        cwd=shared.parent, text=True)
    assert committed == (link.parent / "other" / "SKILL.md").read_text()


def test_transfer_to_self_does_not_initialize_git(tmp_path):
    active = tmp_path / "skills" / "active"
    (active / "shared").mkdir(parents=True)
    (active / "shared" / "SKILL.md").write_text("local skill")
    transfer.transfer_skills(str(tmp_path), str(tmp_path), force=True)
    assert not (active / ".git").exists()


def test_transfer_requires_active_skills(tmp_path):
    src = make_ws(str(tmp_path / "src"))
    dst = make_ws(str(tmp_path / "dst"))
    with pytest.raises(ValueError, match="no active skills"):
        transfer.transfer_skills(src, dst)


def test_transfer_skips_dirs_without_skillmd(tmp_path):
    src = make_ws(str(tmp_path / "src"), with_skill="good")
    os.makedirs(os.path.join(src, "skills", "active", "no-skill-md"), exist_ok=True)
    dst = make_ws(str(tmp_path / "dst"))
    m = transfer.transfer_skills(src, dst)
    assert m["transferred"] == ["good"]
    assert "no-skill-md" in m["skipped"]
