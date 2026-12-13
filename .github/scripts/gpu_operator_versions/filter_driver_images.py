"""Select raw OCP minors whose latest patch has precompiled signed drivers."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from common.utils import logger
from gpu_operator_versions.driver_images import check_driver_availability
from gpu_operator_versions.openshift import fetch_ocp_versions
from gpu_operator_versions.pipeline_state import (
    EFFECTIVE_OCP_VERSIONS,
    RAW_OCP_VERSIONS,
    load_ocp_state,
    raw_state_path,
    write_delayed_state,
    write_ocp_state,
)
from gpu_operator_versions.settings import Settings

AvailabilityChecker = Callable[[str, str], dict[str, Any]]


def project_ocp_versions(
    raw_ocp_versions: dict[str, str],
    architecture: str,
    checker: AvailabilityChecker = check_driver_availability,
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Return testable OCP versions and delayed raw patches.

    A minor is testable only when its raw patch has a matching driver image on
    the default supported RHCOS stream. A successful lookup with no matching
    images makes the patch ineligible and omits the minor from the effective
    map. Public API, OpenShift metadata, and parsing errors propagate so the
    workflow fails.
    """
    effective: dict[str, str] = {}
    delayed: list[dict[str, Any]] = []

    for minor in sorted(raw_ocp_versions):
        raw_patch = raw_ocp_versions[minor]
        raw_result = checker(raw_patch, architecture)

        if raw_result["available"]:
            effective[minor] = raw_patch
            continue

        delayed.append({
            "ocp_minor": minor,
            "raw_ocp_patch": raw_patch,
            "kernel_version": raw_result["kernel_version"],
            "rhel_version": raw_result["rhel_version"],
            "os_stream": raw_result.get("os_stream"),
            "gpu_repository": raw_result["gpu_repository"],
            "driver_versions": raw_result["driver_versions"],
        })

    return effective, delayed


def detect_raw_ocp_versions(settings: Settings, path: Path) -> dict[str, str]:
    """Fetch the latest raw OCP map and persist it as pipeline state."""
    raw_ocp_versions = fetch_ocp_versions(settings)
    write_ocp_state(path, RAW_OCP_VERSIONS, raw_ocp_versions)
    return raw_ocp_versions


def main() -> None:
    effective_path = Path(
        os.environ.get("EFFECTIVE_OCP_VERSIONS_FILE", "effective_ocp_versions.json")
    )
    delayed_path = Path(
        os.environ.get("DELAYED_DRIVER_IMAGES_FILE", "delayed_driver_images.json")
    )
    architecture = os.environ.get("GPU_DRIVER_ARCHITECTURE", "amd64")

    settings = Settings()
    raw_path = raw_state_path(effective_path)
    detect_raw_ocp_versions(settings, raw_path)
    raw_ocp_versions = load_ocp_state(raw_path, RAW_OCP_VERSIONS)
    effective, delayed = project_ocp_versions(
        raw_ocp_versions,
        architecture,
    )

    write_ocp_state(effective_path, EFFECTIVE_OCP_VERSIONS, effective)
    write_delayed_state(delayed_path, architecture, delayed)
    logger.info(
        "Signed OCP projection: %d raw minor(s), %d effective minor(s), "
        "%d delayed raw patch(es)",
        len(raw_ocp_versions),
        len(effective),
        len(delayed),
    )


if __name__ == "__main__":
    main()
