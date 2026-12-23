"""Skill transfer across workspaces/models (issue #1).

The paper shows evolved skills transfer across models and model families.
`transfer` exports the active skill set from one workspace and installs it
into another workspace's active set, where the destination's own model can be
gated against it (`wikiskill gate` / `evolve`). The destination's previous
skill state is preserved in its own git history, so a rejected transfer rolls
back exactly like any other rejected proposal.
"""

from __future__ import annotations

import os
import shutil
import subprocess


def active_skills(ws: str) -> list[str]:
    d = os.path.join(ws, "skills", "active")
    if not os.path.isdir(d):
        return []
    return sorted(n for n in os.listdir(d)
                  if os.path.isdir(os.path.join(d, n)) and not n.startswith("."))


def transfer_skills(src: str, dst: str, *, force: bool = False) -> dict:
    """Copy src's active skills into dst's active set. Returns a manifest."""
    src_dir = os.path.join(src, "skills", "active")
    dst_dir = os.path.join(dst, "skills", "active")
    if not os.path.isdir(src_dir):
        raise ValueError(f"no active skills in source workspace: {src}")
    if not os.path.isdir(dst_dir):
        raise ValueError(f"no active skills in destination workspace: {dst}")
    names = active_skills(src)
    if not names:
        raise ValueError(f"no active skills in source workspace: {src}")

    transferred, skipped = [], []
    for n in names:
        s = os.path.join(src_dir, n)
        if not os.path.isfile(os.path.join(s, "SKILL.md")):
            skipped.append(n)
            continue
        t = os.path.join(dst_dir, n)
        if os.path.exists(t):
            # A symlink can make a single skill shared across workspaces.
            # Removing the destination would also delete the source.
            if not force or os.path.samefile(s, t):
                skipped.append(n)
                continue
            shutil.rmtree(t)
        shutil.copytree(s, t)
        transferred.append(n)
    if transferred:
        # A skipped transfer should leave a shared directory untouched.
        if not os.path.isdir(os.path.join(dst_dir, ".git")):
            subprocess.run(["git", "init", "-q"], cwd=dst_dir, check=False)
        # Keep edits to skipped skills out of both the index update and the commit.
        git = ["git", "--literal-pathspecs", "-c", "user.email=wikiskill@local",
               "-c", "user.name=wikiskill"]
        subprocess.run([*git, "add", "-A", "--", *transferred],
                       cwd=dst_dir, check=False)
        subprocess.run([*git, "commit", "-q",
                        "-m", f"transfer from {os.path.basename(src)}: "
                              f"{', '.join(transferred)}", "--", *transferred],
                       cwd=dst_dir, check=False)
    return {"transferred": transferred, "skipped": skipped,
            "source": os.path.basename(src), "destination": os.path.basename(dst)}


def format_report(m: dict) -> str:
    lines = [f"transfer {m['source']} → {m['destination']}"]
    if m["transferred"]:
        lines.append("  installed: " + ", ".join(m["transferred"]))
    if m["skipped"]:
        lines.append("  skipped:   " + ", ".join(m["skipped"]) +
                     " (no SKILL.md or already present)")
        lines.append("  --force only overwrites distinct skill directories.")
    if not m["transferred"]:
        lines.append("  nothing to transfer")
    lines.append("  next: `wikiskill gate --iter 0` in the destination to test "
                 "the transferred skills against its own model")
    return "\n".join(lines)
