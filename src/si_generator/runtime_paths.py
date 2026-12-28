from __future__ import annotations

import os
import sys
from pathlib import Path


APP_DIR_NAME = "AutoSupportGenerator"


def local_app_data_dir(*, environ: dict[str, str] | None = None) -> Path:
    env = environ if environ is not None else os.environ
    return Path(env.get("LOCALAPPDATA", str(Path.home()))) / APP_DIR_NAME


def app_base_dir(
    *,
    package_file: str | Path | None = None,
    frozen: bool | None = None,
    executable: str | Path | None = None,
) -> Path:
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if is_frozen:
        return Path(executable or sys.executable).resolve().parent
    return Path(package_file or __file__).resolve().parents[2]


def bundled_resource_path(
    relative_path: str | Path,
    *,
    package_file: str | Path | None = None,
    bundle_root: str | Path | None = None,
) -> Path:
    relative_path = Path(relative_path)
    root = bundle_root if bundle_root is not None else getattr(sys, "_MEIPASS", None)
    if root:
        return Path(root) / relative_path
    source_layout_path = app_base_dir(package_file=package_file) / relative_path
    if source_layout_path.exists():
        return source_layout_path
    package_resource_path = Path(package_file or __file__).resolve().parent / "resources" / relative_path
    if package_resource_path.exists():
        return package_resource_path
    return source_layout_path


def examples_dir() -> Path:
    return app_base_dir() / "examples"


def chemdraw_names_command() -> list[str]:
    if not getattr(sys, "frozen", False):
        return [sys.executable, "-m", "si_generator.chemdraw_names"]
    agent = Path(sys.executable).with_name("AutoSupportGeneratorAgent.exe")
    executable = agent if agent.is_file() else Path(sys.executable)
    return [str(executable), "--si-generator-chemdraw-names"]


def chemdraw_names_environment() -> dict[str, str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def is_temporary_bundle_path(value: str) -> bool:
    if not value:
        return False
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle and Path(value).is_relative_to(Path(bundle)):
        return True
    path = Path(value)
    return any(part.upper().startswith("_MEI") and part[4:].isalnum() for part in path.parts) and not path.exists()


def default_output_path(*, frozen: bool | None = None, environ: dict[str, str] | None = None) -> Path:
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if is_frozen:
        return local_app_data_dir(environ=environ) / "output" / "support_information.docx"
    return Path.cwd() / "output" / "support_information.docx"


def gui_settings_path(*, environ: dict[str, str] | None = None) -> Path:
    return local_app_data_dir(environ=environ) / "gui_settings.json"
