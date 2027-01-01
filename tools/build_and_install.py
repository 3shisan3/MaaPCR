#!/usr/bin/env python3
"""构建 MaaPCR：C++ Agent + Python 工具层 + 多客户端安装目录。

支持产物：
- install/：基础 ProjectInterface 目录，可由 MaaX 手动加载。
- install-mxu/：MXU 单文件客户端目录，双击 MaaPCR.exe 启动 GUI。
- install-cli/：运行库平铺的 MaaPiCli 目录。
- --portable：仅生成 dist/ 下的 Windows x64 MXU 便携目录和 ZIP。
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
INSTALL = ROOT / "install"
INSTALL_MXU = ROOT / "install-mxu"
INSTALL_CLI = ROOT / "install-cli"
MXU_RELEASE_REPO = "MistEO/MXU"
MXU_RELEASE_DOWNLOAD = BUILD / "downloads" / "mxu"


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print("$", " ".join(str(x) for x in cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def copytree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def ensure_clean_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)


def detect_maadeps_triplet() -> str:
    machine = platform.machine().lower()
    if machine in {"arm64", "aarch64"}:
        arch = "arm64"
    elif machine in {"x86", "i386", "i686"}:
        arch = "x86"
    else:
        arch = "x64"

    system = platform.system().lower()
    if system == "windows":
        os_name = "windows"
    elif system == "darwin":
        os_name = "osx"
    elif system == "linux":
        os_name = "linux"
    else:
        os_name = system

    return f"maa-{arch}-{os_name}"


def detect_maadeps_prefix() -> Path | None:
    installed = ROOT / "third_party" / "MaaFramework" / "source" / "MaaUtils" / "MaaDeps" / "vcpkg" / "installed"
    if not installed.exists():
        return None
    preferred = installed / detect_maadeps_triplet()
    if preferred.exists():
        return preferred
    candidates = [p for p in installed.iterdir() if p.is_dir()]
    return candidates[0] if candidates else None


def build_cpp_agent(maafw_install: Path, generator: str | None, config: str) -> Path:
    build_dir = BUILD / "cpp-agent"
    build_dir.mkdir(parents=True, exist_ok=True)
    configure = [
        "cmake",
        "-S",
        str(ROOT),
        "-B",
        str(build_dir),
        f"-DMAAPCR_MAAFW_INSTALL={maafw_install}",
        "-DMAAPCR_BUILD_MAAFW=OFF",
    ]
    maadeps_prefix = detect_maadeps_prefix()
    if maadeps_prefix:
        configure.append(f"-DCMAKE_PREFIX_PATH={maadeps_prefix};{maafw_install}")
    if generator:
        configure.extend(["-G", generator])
    run(configure)
    run(["cmake", "--build", str(build_dir), "--config", config])

    exe_name = "cpp-agent.exe" if os.name == "nt" else "cpp-agent"
    candidates = list(build_dir.rglob(exe_name))
    if not candidates:
        raise FileNotFoundError(f"cpp-agent build output not found under {build_dir}")
    return next((p for p in candidates if p.parent.name == config), candidates[0])


PI_FRAGMENT_KEYS = {"task", "option", "preset", "group", "pretask", "global_option", "setting"}


def sync_tasks_and_pipelines(assets_tasks: Path, dst_tasks: Path, dst_pipeline: Path) -> None:
    """将 assets/tasks/*.json 拆分为：
    1) dst/tasks/<rel>.json：纯净 ProjectInterface v2 import 片段（只含 task/option 等 PI 字段）；
    2) dst/resource/pipeline/tasks_<flat>.json：纯净 MaaFramework pipeline 节点。
    """
    if dst_tasks.exists():
        shutil.rmtree(dst_tasks)
    dst_tasks.mkdir(parents=True, exist_ok=True)
    dst_pipeline.mkdir(parents=True, exist_ok=True)

    for src in sorted(assets_tasks.rglob("*.json")):
        rel = src.relative_to(assets_tasks)
        raw = json.loads(src.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            continue

        pi_part: dict = {}
        pipe_part: dict = {}
        for k, v in raw.items():
            if k in PI_FRAGMENT_KEYS:
                pi_part[k] = v
            elif isinstance(v, dict) and ("recognition" in v or "action" in v or "next" in v):
                pipe_part[k] = v

        out_task = dst_tasks / rel
        out_task.parent.mkdir(parents=True, exist_ok=True)
        out_task.write_text(json.dumps(pi_part, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")

        if pipe_part:
            flat_name = "tasks_" + "_".join(rel.with_suffix("").parts) + ".json"
            out_pipe = dst_pipeline / flat_name
            out_pipe.write_text(json.dumps(pipe_part, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")


CONFIG_FILES = ("accounts/example.json", "battle/axis.schema.json", "battle/example.json")


def copy_common_project_files(dst: Path, portable: bool = False) -> None:
    assets = ROOT / "assets"
    shutil.copy2(assets / "interface.json", dst / "interface.json")
    copytree(assets / "resource", dst / "resource")
    sync_tasks_and_pipelines(assets / "tasks", dst / "tasks", dst / "resource" / "pipeline")
    if (assets / "logo.png").exists():
        shutil.copy2(assets / "logo.png", dst / "logo.png")
    if portable:
        shutil.copy2(ROOT / "docs/QUICKSTART.md", dst / "README.md")
    elif (ROOT / "README.md").exists():
        shutil.copy2(ROOT / "README.md", dst / "README.md")
    if (ROOT / "LICENSE").exists():
        shutil.copy2(ROOT / "LICENSE", dst / "LICENSE")
    for rel in CONFIG_FILES:
        target = dst / "config" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / "config" / rel, target)
    if portable:
        return
    python_tools = ROOT / "agent" / "python-tools"
    if python_tools.exists():
        copytree(python_tools, dst / "python-tools")


def update_interface_for_build(dst: Path, version: str, title: str | None = None, mirrorchyan_rid: str | None = None) -> None:
    interface_path = dst / "interface.json"
    data = json.loads(interface_path.read_text(encoding="utf-8"))
    data["version"] = version
    if title:
        data["title"] = title
    if mirrorchyan_rid:
        data["mirrorchyan_rid"] = mirrorchyan_rid
    normalize_agent_exec(data)
    # Windows 子进程优先从自身所在目录解析 DLL，不依赖 MXU 修改 PATH。
    if (dst / "maafw/cpp-agent.exe").is_file():
        data["agent"][0]["child_exec"] = "maafw/cpp-agent.exe"
    interface_path.write_text(json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")


def normalize_agent_exec(data: dict) -> None:
    """给 agent child_exec 补上平台可执行文件后缀。

    PI 协议只要求 child_exec 是可执行文件路径，MaaPiCli 用 boost::process 启动它，
    Windows 下不会自动补 `.exe`，缺后缀会让子进程启动失败。
    """
    ext = ".exe" if os.name == "nt" else ""
    if not ext:
        return

    agents = data.get("agent")
    if isinstance(agents, dict):
        agents = [agents]
    if not isinstance(agents, list):
        return

    for agent in agents:
        if isinstance(agent, dict) and agent.get("child_exec"):
            exec_path = str(agent["child_exec"])
            if not exec_path.lower().endswith(ext):
                agent["child_exec"] = exec_path + ext


def detect_deps_maafw() -> Path | None:
    deps = ROOT / "deps"
    if (deps / "bin").exists() and (deps / "share" / "MaaAgentBinary").exists():
        return deps
    return None


def copy_maafw_bin(dst: Path, maafw_install: Path, flatten: bool = False) -> None:
    bin_dir = maafw_install / "bin"
    share_agent = maafw_install / "share" / "MaaAgentBinary"
    if not bin_dir.exists():
        raise FileNotFoundError(f"MaaFramework bin directory not found: {bin_dir}")

    target_dir = dst if flatten else dst / "maafw"
    target_dir.mkdir(parents=True, exist_ok=True)

    for item in bin_dir.iterdir():
        # msvc-debug 只放调试版 DLL，Release 运行不需要
        if flatten and item.name == "msvc-debug":
            continue
        target = target_dir / item.name
        if item.is_dir():
            copytree(item, target)
        else:
            shutil.copy2(item, target)
    if share_agent.exists():
        copytree(share_agent, target_dir / "MaaAgentBinary")
    # v5.12.2 会把不存在的 plugins 路径当成待加载的 DLL。
    (target_dir / "plugins").mkdir(exist_ok=True)


def install_maafw_to(dst: Path, maafw_install: Path) -> None:
    copy_maafw_bin(dst, maafw_install)


def detect_deps_mxu() -> Path | None:
    mxu_dir = ROOT / "deps" / "mxu"
    if os.name == "nt" and (mxu_dir / "mxu.exe").exists():
        return mxu_dir
    if os.name != "nt" and (mxu_dir / "mxu").exists():
        return mxu_dir
    return None


def mxu_exe_name() -> str:
    return "mxu.exe" if os.name == "nt" else "mxu"


def detect_mxu_release_asset() -> tuple[str, str]:
    machine = platform.machine().lower()
    if machine in {"arm64", "aarch64"}:
        arch = "aarch64"
    elif machine in {"amd64", "x86_64", "x64"}:
        arch = "x86_64"
    else:
        raise RuntimeError(f"Unsupported MXU release architecture: {machine}")

    system = platform.system().lower()
    if system == "windows":
        os_name = "win"
        suffix = ".zip"
    elif system == "darwin":
        os_name = "macos"
        suffix = ".tar.gz"
    elif system == "linux":
        os_name = "linux"
        suffix = ".tar.gz"
    else:
        raise RuntimeError(f"Unsupported MXU release system: {system}")

    return f"MXU-{os_name}-{arch}-", suffix


def download_file(url: str, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        print("Reusing downloaded MXU release:", dst)
        return
    print("Downloading MXU release:", url)
    urllib.request.urlretrieve(url, dst)


def extract_archive(src: Path, dst: Path) -> None:
    ensure_clean_dir(dst)
    if src.suffix == ".zip":
        with zipfile.ZipFile(src) as archive:
            archive.extractall(dst)
    elif src.name.endswith(".tar.gz"):
        with tarfile.open(src, "r:gz") as archive:
            archive.extractall(dst)
    else:
        raise RuntimeError(f"Unsupported MXU release archive: {src}")


def download_mxu_release() -> Path | None:
    prefix, suffix = detect_mxu_release_asset()
    api_url = f"https://api.github.com/repos/{MXU_RELEASE_REPO}/releases/latest"
    print("Fetching latest MXU release:", api_url)
    with urllib.request.urlopen(api_url) as response:
        release = json.loads(response.read().decode("utf-8"))

    asset = next(
        (
            item
            for item in release.get("assets", [])
            if item.get("name", "").startswith(prefix) and item.get("name", "").endswith(suffix)
        ),
        None,
    )
    if not asset:
        names = ", ".join(item.get("name", "") for item in release.get("assets", []))
        raise FileNotFoundError(f"No MXU release asset matching {prefix}*{suffix}. Available assets: {names}")

    archive_path = MXU_RELEASE_DOWNLOAD / asset["name"]
    download_file(asset["browser_download_url"], archive_path)
    extract_dir = MXU_RELEASE_DOWNLOAD / archive_path.stem.replace(".tar", "")
    extract_archive(archive_path, extract_dir)

    candidates = list(extract_dir.rglob(mxu_exe_name()))
    if not candidates:
        raise FileNotFoundError(f"MXU executable not found in downloaded release: {archive_path}")
    return candidates[0]


def mxu_source_toolchain_available() -> bool:
    for tool in ["pnpm", "cargo"]:
        if shutil.which(tool) is None:
            print(f"MXU source build tool not found: {tool}")
            return False
    return True


def build_mxu_from_source(config: str) -> Path | None:
    mxu_root = ROOT / "third_party" / "MXU"
    if not (mxu_root / "package.json").exists():
        return None
    if not mxu_source_toolchain_available():
        return None
    if config == "Debug":
        # MXU 调试版不主动请求提升权限。绝不能从旧 release 目录兜底。
        run(["pnpm", "install", "--frozen-lockfile"], cwd=mxu_root)
        run(["pnpm", "tauri", "build", "--debug", "--no-bundle"], cwd=mxu_root)
        executable = mxu_root / "src-tauri" / "target" / "debug" / mxu_exe_name()
        if not executable.is_file():
            raise FileNotFoundError(f"MXU debug build output not found: {executable}")
        return executable
    run(["pnpm", "install"], cwd=mxu_root)
    run(["pnpm", "tauri", "build"], cwd=mxu_root)
    candidates = [p for p in (mxu_root / "src-tauri" / "target").rglob(mxu_exe_name())
                  if p.parent.name == "release"]
    if not candidates:
        raise FileNotFoundError("MXU build output not found")
    return candidates[0]


def install_mxu_executable(
    dst: Path,
    mxu_path: Path | None,
    build_from_source: bool,
    download_release: bool,
    config: str,
) -> bool:
    executable = mxu_path
    if executable is None:
        deps = detect_deps_mxu()
        if deps:
            executable = deps / mxu_exe_name()
    if executable is None and build_from_source:
        executable = build_mxu_from_source(config)
    if executable is None and download_release:
        executable = download_mxu_release()
    if executable is None or not executable.exists():
        return False
    target = dst / ("MaaPCR.exe" if os.name == "nt" else "MaaPCR")
    shutil.copy2(executable, target)
    return True


def install_basic(cpp_agent: Path, maafw_install: Path, version: str) -> None:
    ensure_clean_dir(INSTALL)
    (INSTALL / "agent").mkdir()
    copy_common_project_files(INSTALL)
    shutil.copy2(cpp_agent, INSTALL / "agent" / cpp_agent.name)
    install_maafw_to(INSTALL, maafw_install)
    update_interface_for_build(INSTALL, version, title=f"MaaPCR {version}")


def install_mxu(
    cpp_agent: Path,
    maafw_install: Path,
    version: str,
    mxu_path: Path | None,
    build_mxu: bool,
    download_mxu: bool,
    config: str,
) -> bool:
    # Preserve existing MaaPCR.exe / user MXU config if rebuilding in place without explicit mxu_path.
    preserved_exe: Path | None = None
    existing_target = INSTALL_MXU / ("MaaPCR.exe" if os.name == "nt" else "MaaPCR")
    if mxu_path is None and detect_deps_mxu() is None and existing_target.exists():
        cache_dir = ROOT / "deps" / "mxu"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached = cache_dir / mxu_exe_name()
        shutil.copy2(existing_target, cached)
        preserved_exe = cached
    existing_mxu_cfg = INSTALL_MXU / "config" / "mxu-MaaPCR.json"
    saved_mxu_cfg = existing_mxu_cfg.read_bytes() if existing_mxu_cfg.exists() else None

    ensure_clean_dir(INSTALL_MXU)
    copy_common_project_files(INSTALL_MXU)
    install_maafw_to(INSTALL_MXU, maafw_install)
    agent_dir = INSTALL_MXU / ("maafw" if os.name == "nt" else "agent")
    agent_dir.mkdir(exist_ok=True)
    shutil.copy2(cpp_agent, agent_dir / cpp_agent.name)
    update_interface_for_build(INSTALL_MXU, version, title=f"MaaPCR {version}", mirrorchyan_rid="MaaPCR-MXU")
    if saved_mxu_cfg is not None:
        (INSTALL_MXU / "config").mkdir(parents=True, exist_ok=True)
        (INSTALL_MXU / "config" / "mxu-MaaPCR.json").write_bytes(saved_mxu_cfg)
    return install_mxu_executable(INSTALL_MXU, mxu_path or preserved_exe, build_mxu, download_mxu, config)


def install_cli(cpp_agent: Path, maafw_install: Path, version: str) -> None:
    ensure_clean_dir(INSTALL_CLI)
    (INSTALL_CLI / "agent").mkdir()
    copy_common_project_files(INSTALL_CLI)
    shutil.copy2(cpp_agent, INSTALL_CLI / "agent" / cpp_agent.name)
    # MaaPiCli 以 MaaUtils.dll 所在目录作为项目根，因此运行时事实上要平铺在
    # install-cli/ 根目录，与 interface.json 同级，而不是放到 maafw/ 子目录。
    copy_maafw_bin(INSTALL_CLI, maafw_install, flatten=True)
    update_interface_for_build(INSTALL_CLI, version, title=f"MaaPCR {version} CLI")


def explain_maafw_source(maafw_source: Path) -> None:
    if not (maafw_source / "CMakeLists.txt").exists():
        raise FileNotFoundError(f"MaaFramework source root invalid: {maafw_source}")
    print("MaaFramework source detected:", maafw_source)
    print("Build MaaFramework first, then rerun this script with --maafw-install <install-dir> or populate deps/.")
    print("Expected MaaFramework install shape: <install-dir>/bin, <install-dir>/lib and <install-dir>/share/MaaAgentBinary")
    print("Platform:", platform.platform())


PORTABLE_DLLS = (
    "MaaFramework", "MaaUtils", "MaaToolkit", "MaaAgentClient", "MaaAgentServer",
    "MaaAdbControlUnit", "MaaWin32ControlUnit", "MaaCustomControlUnit",
    "MaaGamepadControlUnit", "MaaRecordControlUnit", "MaaReplayControlUnit",
    "DirectML", "fastdeploy_ppocr_maa", "onnxruntime_maa", "opencv_world4_maa", "ViGEmClient",
)


def portable_target(version: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", version) or ".." in version:
        raise ValueError("Invalid portable version")
    dst = ROOT / "dist" / f"MaaPCR-win-x86_64-{version}-MXU"
    for path in (dst, Path(f"{dst}.zip")):
        if os.path.lexists(path):
            raise FileExistsError(path)
    return dst


def package_portable(dst: Path, cpp: Path, fw: Path, mxu: Path | None, args: argparse.Namespace) -> None:
    dst.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as temp:
        stage = Path(temp) / dst.name
        stage.mkdir()
        if not install_mxu_executable(stage, mxu, args.build_mxu, args.download_mxu, args.config):
            raise FileNotFoundError("MXU required for --portable")
        copy_common_project_files(stage, portable=True)
        runtime = stage / "maafw"
        (runtime / "plugins").mkdir(parents=True)
        shutil.copy2(cpp, runtime / "cpp-agent.exe")
        update_interface_for_build(stage, args.version, title=f"MaaPCR {args.version}")
        for name in PORTABLE_DLLS:
            shutil.copy2(fw / "bin" / f"{name}.dll", runtime)
        binary = fw / "share/MaaAgentBinary"
        for rel in ("LICENSE", "maatouch/universal/maatouch", *binary.glob("minitouch/*/minitouch")):
            source = binary / rel
            target = runtime / "MaaAgentBinary" / source.relative_to(binary)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        for name, license_name in (("MXU", "LICENSE"), ("MaaFramework", "LICENSE.md")):
            folder = Path("third_party") / name
            (stage / folder).mkdir(parents=True)
            shutil.copy2(ROOT / folder / license_name, stage / folder / "LICENSE")

        data = json.loads((stage / "interface.json").read_text(encoding="utf-8"))
        required = ["logo.png", "LICENSE", "MaaPCR.exe", data["agent"][0]["child_exec"], *data["import"]]
        required.extend(f"resource/model/ocr/{name}" for name in ("det.onnx", "rec.onnx", "keys.txt"))
        for rel in required:
            path = stage / rel
            if not path.resolve().is_relative_to(stage.resolve()) or not path.is_file() or not path.stat().st_size:
                raise FileNotFoundError(path)
        if not any((stage / "resource/pipeline").glob("tasks_*.json")):
            raise FileNotFoundError("Missing task pipelines")

        archive = Path(temp) / f"{dst.name}.zip"
        with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as output:
            output.write(runtime / "plugins", f"{dst.name}/maafw/plugins/")
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    output.write(path, path.relative_to(temp))
        # Windows rename refuses existing targets.
        stage.rename(dst)
        archive.rename(f"{dst}.zip")
    print("Portable MXU generated:", dst)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--maafw-install", type=Path, help="Built MaaFramework install directory containing bin/, lib/ and share/")
    parser.add_argument("--maafw-source", type=Path, default=ROOT / "third_party" / "MaaFramework")
    parser.add_argument("--mxu-install", type=Path, help="MXU executable or directory containing mxu(.exe)")
    parser.add_argument("--build-mxu", action="store_true", help="Build MXU from third_party/MXU source if deps/mxu is not available")
    parser.add_argument("--download-mxu", action="store_true", help="Download the latest MXU release if no local executable is available")
    parser.add_argument("--no-download-mxu", action="store_true", help="Do not download MXU release as a fallback")
    parser.add_argument("--generator", help="CMake generator, e.g. Ninja or Visual Studio 17 2022")
    parser.add_argument("--config", default="Release")
    parser.add_argument("--version", default="v0.1.0-dev")
    parser.add_argument("--skip-build", action="store_true", help="Reuse existing cpp-agent executable without invoking CMake")
    parser.add_argument("--skip-mxu", action="store_true")
    parser.add_argument("--skip-cli", action="store_true")
    parser.add_argument("--portable", action="store_true", help="Only create Windows x64 MXU folder and zip in dist/")
    parser.add_argument("--debug-mxu", action="store_true",
                        help="Build the portable GUI from MXU debug sources; never reuse or download a release")
    args = parser.parse_args()
    if args.debug_mxu and (not args.portable or args.mxu_install or args.build_mxu or args.download_mxu or args.skip_mxu):
        parser.error("--debug-mxu requires --portable and excludes other MXU sources and --skip-mxu")
    if args.portable:
        if detect_mxu_release_asset()[0] != "MXU-win-x86_64-" or args.skip_mxu or args.config != "Release":
            parser.error("--portable requires Windows x64, Release and MXU")
        dst = portable_target(args.version)
        for path in (args.mxu_install, args.maafw_install):
            if path and path.resolve().is_relative_to(ROOT) and path.resolve() != ROOT:
                if path.resolve().relative_to(ROOT).parts[0].lower().startswith("install"):
                    parser.error("--portable cannot use install* inputs")

    maafw_install = args.maafw_install.resolve() if args.maafw_install else detect_deps_maafw()
    if not maafw_install:
        if args.maafw_source.exists():
            explain_maafw_source(args.maafw_source.resolve())
        else:
            print("No MaaFramework runtime installed. Put MaaFramework release files into deps/ or pass --maafw-install.")
        raise SystemExit(2)

    mxu_path = None
    if args.debug_mxu:
        mxu_path = build_mxu_from_source("Debug")
        if mxu_path is None:
            parser.error("--debug-mxu requires third_party/MXU, pnpm and Rust (cargo); no release fallback")
    elif args.mxu_install:
        mxu_candidate = args.mxu_install.resolve()
        if mxu_candidate.is_dir():
            mxu_path = mxu_candidate / mxu_exe_name()
        else:
            mxu_path = mxu_candidate
    download_mxu = args.download_mxu or (args.build_mxu and not args.no_download_mxu)

    if args.skip_build:
        exe_name = "cpp-agent.exe" if os.name == "nt" else "cpp-agent"
        candidates = list((BUILD / "cpp-agent").rglob(exe_name))
        if not candidates:
            raise FileNotFoundError(f"--skip-build specified but {exe_name} not found under {BUILD / 'cpp-agent'}")
        cpp_agent = next((p for p in candidates if p.parent.name == args.config), candidates[0])
    else:
        cpp_agent = build_cpp_agent(maafw_install, args.generator, args.config)
    if args.portable:
        if "Debug" in cpp_agent.parts:
            parser.error("--portable requires a Release agent")
        package_portable(dst, cpp_agent, maafw_install, mxu_path, args)
        return
    install_basic(cpp_agent, maafw_install, args.version)

    if not args.skip_mxu:
        installed = install_mxu(cpp_agent, maafw_install, args.version, mxu_path, args.build_mxu, download_mxu, args.config)
        if installed:
            print("MXU layout generated:", INSTALL_MXU)
        else:
            print("MXU executable not found. Put it in deps/mxu, pass --mxu-install, use --build-mxu, or use --download-mxu.")

    if not args.skip_cli:
        install_cli(cpp_agent, maafw_install, args.version)
        print("CLI layout generated:", INSTALL_CLI)

    print("Basic layout generated:", INSTALL)


if __name__ == "__main__":
    main()
