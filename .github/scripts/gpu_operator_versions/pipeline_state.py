"""Versioned JSON state contract for the version-update pipeline."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

STATE_SCHEMA_VERSION = 1
STATE_TYPE = "state_type"
OCP_VERSIONS = "ocp_versions"
ARCHITECTURE = "architecture"
DELAYED = "delayed"

RAW_OCP_VERSIONS = "raw-ocp-versions"
EFFECTIVE_OCP_VERSIONS = "effective-ocp-versions"
DELAYED_DRIVER_IMAGES = "delayed-driver-images"
DELAYED_ITEM_FIELDS = (
    "ocp_minor",
    "raw_ocp_patch",
    "kernel_version",
    "rhel_version",
    "os_stream",
    "gpu_repository",
    "driver_versions",
)


def raw_state_path(effective_state_path: Path | str) -> Path:
    """Return the raw state path paired with the workflow's effective path."""
    return Path(effective_state_path).with_name("raw_ocp_versions.json")


def _atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    os.replace(temporary, path)


def _validate_ocp_map(value: Any, path: Path) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError(f"ocp_versions must be an object: {path}")
    if not all(isinstance(key, str) and isinstance(patch, str) for key, patch in value.items()):
        raise ValueError(f"ocp_versions must map minor strings to patch strings: {path}")
    return value


def _load_state(path: Path, state_type: str) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)

    if not isinstance(value, dict):
        raise ValueError(f"state must be an object: {path}")
    if value.get("schema_version") != STATE_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported state schema_version {value.get('schema_version')!r}: {path}"
        )
    if value.get(STATE_TYPE) != state_type:
        raise ValueError(f"state must have state_type {state_type!r}: {path}")
    return value


def _validate_delayed(value: Any, path: Path) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError(f"delayed must be a list of objects: {path}")
    for item in value:
        missing = [field for field in DELAYED_ITEM_FIELDS if field not in item]
        if missing:
            raise ValueError(f"delayed item missing required fields {missing}: {path}")
    return value


def write_ocp_state(path: Path | str, state_type: str, ocp_versions: dict[str, str]) -> dict[str, Any]:
    if state_type not in (RAW_OCP_VERSIONS, EFFECTIVE_OCP_VERSIONS):
        raise ValueError(f"invalid OCP state_type: {state_type!r}")
    _validate_ocp_map(ocp_versions, Path(path))
    value = {
        "schema_version": STATE_SCHEMA_VERSION,
        STATE_TYPE: state_type,
        OCP_VERSIONS: ocp_versions,
    }
    _atomic_write_json(Path(path), value)
    return value


def load_ocp_state(path: Path | str, state_type: str = EFFECTIVE_OCP_VERSIONS) -> dict[str, str]:
    state_path = Path(path)
    state = _load_state(state_path, state_type)
    if OCP_VERSIONS not in state:
        raise ValueError(f"state is missing required ocp_versions: {state_path}")
    return _validate_ocp_map(state[OCP_VERSIONS], state_path)


def write_delayed_state(
    path: Path | str,
    architecture: str,
    delayed: list[dict[str, Any]],
) -> dict[str, Any]:
    if not isinstance(architecture, str) or not architecture:
        raise ValueError("architecture must be a non-empty string")
    _validate_delayed(delayed, Path(path))
    value = {
        "schema_version": STATE_SCHEMA_VERSION,
        STATE_TYPE: DELAYED_DRIVER_IMAGES,
        ARCHITECTURE: architecture,
        DELAYED: delayed,
    }
    _atomic_write_json(Path(path), value)
    return value


def load_delayed_state(path: Path | str) -> tuple[str, list[dict[str, Any]]]:
    state_path = Path(path)
    state = _load_state(state_path, DELAYED_DRIVER_IMAGES)
    if ARCHITECTURE not in state or DELAYED not in state:
        raise ValueError(f"delayed state is missing required fields: {state_path}")
    architecture = state[ARCHITECTURE]
    if not isinstance(architecture, str) or not architecture:
        raise ValueError(f"architecture must be a non-empty string: {state_path}")
    return architecture, _validate_delayed(state[DELAYED], state_path)
