"""GPU precompiled driver registry and availability helpers."""

import json
import re

from ocp_release import command, dtk_labels, release_info

PRODUCTION_REGISTRY = 'registry.redhat.io'
GPU_DRIVER_NAMESPACE = 'nvidia'

# Regex to extract the RHEL major version from a kernel string.
# Mirrors the Go pattern in pkg/nvidiagpu/precompiled.go (elMajorRegexp).
EL_MAJOR_RE = re.compile(r'\.el(\d+)')

# Tag format: <driver-version>-<kernel-version>-<rhel>-<arch>
# Example: 550.90.07-5.14.0-427.13.1.el9_4-rhel9.4-amd64
GPU_TAG_RE = re.compile(
    r'^(?P<driver_version>[0-9][A-Za-z0-9._-]*)-'
    r'(?P<kernel>[0-9]+\.[0-9]+\.[0-9]+-[A-Za-z0-9._+-]*\.el[0-9]+_[0-9]+\.'
    r'(?:x86_64|aarch64|ppc64le|s390x))-'
    r'(?P<rhel>rhel[0-9]+\.[0-9]+)-'
    r'(?P<arch>amd64|arm64|ppc64le|s390x)$'
)


def gpu_driver_repo_for_rhel(rhel_major):
    """Return the GPU driver repository name for a RHEL major version.

    Mirrors PrecompiledDriverImageForKernel in pkg/nvidiagpu/precompiled.go.
    """
    return f'{GPU_DRIVER_NAMESPACE}/gpu-driver-rhel{rhel_major}'


def rhel_major_from_kernel(kernel_version):
    """Extract the RHEL major version number from a kernel version string.

    Uses the .el<N> pattern (e.g. '.el9_4.' → '9', '.el10_0.' → '10').
    Returns None if the pattern is not found.
    """
    match = EL_MAJOR_RE.search(kernel_version)
    return match.group(1) if match else None


def rhel_major_from_version(rhel_version):
    """Extract the RHEL major version from a version string like '9.4' or '10.2'.

    Returns the part before the first dot, or None if the string is empty
    or does not contain a dot.
    """
    if rhel_version and '.' in rhel_version:
        return rhel_version.split('.')[0]
    return None


def rhel_major_from_dtk(dtk_info):
    """Extract the RHEL major version from DTK metadata.

    RHEL_VERSION is e.g. '9.4' or '10.2'; returns the part before the dot.
    Returns None if the field is missing or empty.
    """
    return rhel_major_from_version(str(dtk_info.get('RHEL_VERSION', '')))


def find_gpu_drivers(repo, auth_file, *, accept=None):
    """Fetch tags, parse, filter with accept predicate, deduplicate by major.

    Single-pass pipeline: skopeo list-tags → parse each tag with GPU_TAG_RE →
    apply *accept* predicate → keep the longest (most specific) driver version
    per major prefix.

    Args:
        repo: GPU driver repository name (e.g. 'nvidia/gpu-driver-rhel9').
        auth_file: path to a registry auth file for skopeo.
        accept: optional callable(parsed_dict) -> bool.
                parsed_dict has keys: driver_version, tag, kernel, rhel, arch.
                When None, all parseable tags pass.

    Returns:
        (total_tag_count, list[dict]) — deduplicated entries sorted by version.
    """
    output = command(['skopeo', 'list-tags',
                      'docker://' + PRODUCTION_REGISTRY + '/' + repo,
                      '--authfile', str(auth_file)])
    data = json.loads(output)
    tags = data.get('Tags')
    if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
        raise ValueError(f'invalid registry tag response from {repo}')
    total = len(tags)

    best = {}
    for tag in tags:
        match = GPU_TAG_RE.fullmatch(tag)
        if not match:
            continue
        entry = dict(
            driver_version=match['driver_version'],
            tag=tag,
            kernel=match['kernel'],
            rhel=match['rhel'],
            arch=match['arch'],
        )
        if accept is not None and not accept(entry):
            continue
        version = entry['driver_version']
        major = version.split('.')[0] if '.' in version else version
        existing = best.get(major)
        if existing is None or len(version) > len(existing['driver_version']):
            best[major] = entry

    return total, sorted(best.values(), key=lambda e: e['driver_version'])


def check_driver_availability(payload, architecture, auth_file):
    """Check precompiled GPU driver availability for an OCP payload.

    This is the shared high-level lookup used by the GPU Operator and NNO
    workflows.  It intentionally does not catch errors: callers decide whether
    an exception is a workflow failure.
    """
    info = release_info(payload, architecture, auth_file)
    dtk = dtk_labels(info['toolkit'], architecture, auth_file)

    kernel_version = dtk.get('KERNEL_VERSION')
    if not kernel_version:
        raise ValueError(f'DTK metadata missing KERNEL_VERSION for {payload}')

    rhel_version = str(dtk.get('RHEL_VERSION', ''))
    rhel_major = rhel_major_from_version(rhel_version) or rhel_major_from_kernel(kernel_version)
    if not rhel_major:
        raise ValueError(
            f'cannot determine RHEL major version from DTK or kernel {kernel_version}')

    gpu_repo = gpu_driver_repo_for_rhel(rhel_major)
    _, matched = find_gpu_drivers(
        gpu_repo, auth_file,
        accept=lambda entry: entry['kernel'] == kernel_version and entry['arch'] == architecture)
    driver_versions = [entry['driver_version'] for entry in matched]

    return dict(
        release_version=info['version'],
        kernel_version=kernel_version,
        rhel_version=rhel_version,
        gpu_repo=gpu_repo,
        driver_versions=driver_versions,
        available=bool(driver_versions),
    )
