"""Build a private MXU copy. For an independent export call prepare(export_root)."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "third_party/MXU"
CORE = Path("src-tauri/src/commands/maa_core.rs")
HELPER = Path(__file__).with_name("mxu_mumu.rs")
EXCLUDE = (".git", "target", "node_modules", "dist")


def prepare(destination: Path, standard_user: bool = False) -> Path:
    """Copy into an empty directory or patch an exported MXU tree in place."""
    dest = Path(destination).resolve()
    if dest.is_relative_to(SOURCE.resolve()) or dest.is_relative_to((ROOT / "third_party").resolve()):
        raise ValueError("Refusing to patch third-party sources")
    dest.mkdir(parents=True, exist_ok=True)
    if not any(dest.iterdir()):
        shutil.copytree(SOURCE, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*EXCLUDE))

    main = dest / "src-tauri/src/main.rs"
    if standard_user or main.exists():
        if main.resolve() != main or main.stat().st_nlink != 1:
            raise ValueError(f"Expected an independent source file: {main}")
        startup = main.read_bytes()
        guard = b"if !cfg!(debug_assertions) && !mxu_lib::commands::system::is_elevated() {"
        disabled = b"if false /* MaaPCR standard-user */ {"
        if not standard_user and disabled in startup:
            raise ValueError("Already patched for standard-user; use a fresh export")
        if standard_user and startup.count(guard) + startup.count(disabled) != 1:
            raise ValueError("Unexpected MXU startup elevation guard")

    core = dest / CORE
    if core.resolve() != core or core.stat().st_nlink != 1:
        raise ValueError(f"Expected an independent source file: {core}")
    data = core.read_bytes()
    anchor = b".config(config)"
    replacement = b".config(&maapcr_mumu_config(config))"
    helper = HELPER.read_bytes().strip()
    if data.count(anchor) == 1 and b"maapcr_mumu_config" not in data:
        core.write_bytes(data.replace(anchor, replacement) + bytes([10, 10]) + helper + bytes([10]))
    elif anchor in data or data.count(replacement) != 1 or not data.rstrip().endswith(helper):
        raise ValueError(f"Unexpected .config(config) anchor in {core}")
    if standard_user and guard in startup:
        main.write_bytes(startup.replace(guard, disabled))
    return dest


def build(directory: Path, debug: bool = False, standard_user: bool = False) -> Path:
    work = prepare(directory, standard_user)
    pnpm = shutil.which("pnpm.cmd" if os.name == "nt" else "pnpm")
    if not pnpm:
        raise FileNotFoundError("pnpm")
    target = work / "src-tauri/target"
    env = dict(os.environ, CARGO_TARGET_DIR=str(target), HUSKY="0")
    subprocess.run([pnpm, "install", "--frozen-lockfile"], cwd=work, check=True, env=env)
    cmd = [pnpm, "tauri", "build", "--no-bundle"]
    if debug:
        cmd.append("--debug")
    subprocess.run(cmd, cwd=work, check=True, env=env)
    exe = target / ("debug" if debug else "release") / ("mxu.exe" if os.name == "nt" else "mxu")
    if not exe.is_file() or not exe.stat().st_size:
        raise FileNotFoundError(f"Missing or empty MXU artifact: {exe}")
    return exe


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--debug", action="store_true", help="Build Debug instead of Release")
    parser.add_argument("--standard-user", action="store_true", help="Skip automatic startup elevation")
    args = parser.parse_args()
    output = ROOT / "build"
    output.mkdir(exist_ok=True)
    print(build(Path(tempfile.mkdtemp(prefix="mxu-mumu-", dir=output)), args.debug, args.standard_user))
