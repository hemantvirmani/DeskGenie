"""Install git hooks from hooks/ into .git/hooks/.

Run once after cloning:
    python scripts/install_hooks.py
"""

import os
import shutil
import stat
import sys
from pathlib import Path


def _make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def main() -> None:
    root = Path(__file__).parent.parent
    hooks_src = root / "hooks"
    hooks_dst = root / ".git" / "hooks"

    if not (root / ".git").exists():
        print("Error: not a git repository (no .git/ found).")
        sys.exit(1)

    if not hooks_src.exists():
        print(f"Error: hooks/ directory not found at {hooks_src}")
        sys.exit(1)

    installed = []
    for src in hooks_src.iterdir():
        if src.is_file():
            dst = hooks_dst / src.name
            shutil.copy2(src, dst)
            _make_executable(dst)
            installed.append(src.name)
            print(f"  ✔ Installed {src.name} -> .git/hooks/{src.name}")

    if installed:
        print(f"\nInstalled {len(installed)} hook(s): {', '.join(installed)}")
        print("\nHooks are now active:")
        print("  pre-commit  — runs unit tests before every `git commit`")
        print("  pre-push    — runs the checks of the GitHub build before every `git push`")
    else:
        print("No hooks found in hooks/")


if __name__ == "__main__":
    main()
