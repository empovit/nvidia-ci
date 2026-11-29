"""NNO-specific signed image metadata and discovery helpers."""

import json
import os
from pathlib import Path
import re

from ocp_release import (
    architecture_re,
    command,
    config_digest,
    digest,
    digest_re,
    error_message,
    image_info,
    release_info,
    release_stream_urls,
    rpm_info,
    strip_installer_suffix,
    toolkit_info,
    version_re,
)

image_re = re.compile(
    r"^registry\.stage\.redhat\.io/nvidia/"
    r"(?P<image>doca-driver-rhel9|doca-driver-rhel10):(?P<tag>[A-Za-z0-9][A-Za-z0-9._-]*)$"
)
tag_re = re.compile(
    r"^(?P<version>[A-Za-z0-9][A-Za-z0-9._-]*)-"
    r"(?P<kernel>[0-9]+\.[0-9]+\.[0-9]+-[A-Za-z0-9._+-]*\.el[0-9]+_[0-9]+\."
    r"(?:x86_64|aarch64(?:_64k)?|ppc64le|s390x))-"
    r"(?P<os_tag>[A-Za-z0-9][A-Za-z0-9._-]*)-"
    r"(?P<architecture>amd64|arm64|ppc64le|s390x)$"
)
pair_id_re = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def metadata(image):
    match = image_re.fullmatch(image)
    tag = tag_re.fullmatch(match['tag']) if match else None
    if not tag:
        raise ValueError(f"unsupported staging driver tag: {image}")
    return dict(image=image, repository=image.rsplit(':', 1)[0], kernel=tag['kernel'],
                os_tag=tag['os_tag'], architecture=tag['architecture'],
                rhel_major=match['image'].removeprefix('doca-driver-rhel'))


def nno_channel(image):
    """CI policy: test a signed driver with its matching quarterly NNO channel."""
    match = image_re.fullmatch(image)
    tag = tag_re.fullmatch(match['tag']) if match else None
    release = re.fullmatch(r'(?:doca[0-9]+\.[0-9]+\.[0-9]+-)?([0-9]{2})\.(01|04|07|10)-.+',
                           tag['version']) if tag else None
    if not release:
        raise ValueError(f'cannot derive an NNO release channel from staging driver image: {image}')
    return f'v{int(release[1])}.{int(release[2])}'


def latest_ga(channels):
    """Select a versioned GA channel by normalized family, retaining its catalog spelling."""
    eligible = []
    for channel in channels:
        family = re.fullmatch(r'v([0-9]{2})\.(0?[147]|10)', channel.get('name', ''))
        version = re.fullmatch(r'([0-9]{2})\.(0?[147]|10)\.[0-9]+(?:-[0-9]+(?:\.[0-9]+)*(?:\.p)?)?(?:\+[A-Za-z0-9.-]+)?',
                               channel.get('currentCSVDesc', {}).get('version', ''))
        if family and version and channel.get('deprecation') is None and channel.get('currentCSV'):
            key = tuple(map(int, family.groups()))
            if key == tuple(map(int, version.groups())):
                eligible.append((key, channel['name']))
    if not eligible:
        raise ValueError('no quarterly GA NNO channel is available in the selected catalog')
    return max(eligible)[1]


def resolve_nno_channel():
    """Resolve once per job; the handoff records a channel choice, not installation state."""
    shared = os.environ.get('SHARED_DIR')
    handoff = Path(shared) / 'nno-channel' if shared else None
    if handoff and handoff.exists():
        channel = handoff.read_text().strip()
        if re.fullmatch(r'v[0-9]{2}\.(0?[147]|10)', channel) is None:
            raise ValueError('invalid saved NNO channel')
        return channel
    namespace = 'openshift-marketplace'
    catalog = os.environ.get('NVIDIANETWORK_CATALOGSOURCE') or 'certified-operators'
    manifests = json.loads(command(['oc', 'get', 'packagemanifests', '-n', namespace,
                                    '--field-selector=metadata.name=nvidia-network-operator', '-o', 'json']))
    matches = [item['status'] for item in manifests['items'] if item['status'].get('catalogSource') == catalog]
    if len(matches) != 1:
        raise ValueError(f'cannot identify one NNO PackageManifest from {catalog}')
    channel = latest_ga(matches[0]['channels'])
    if handoff:
        handoff.write_text(channel + '\n')
    return channel


def nno_version_matches(channel, version):
    """Match a complete CSV version, retaining its patch and packaging suffix."""
    return (isinstance(channel, str) and re.fullmatch(r'v[0-9]+\.[0-9]+', channel) is not None
            and isinstance(version, str)
            and re.fullmatch(re.escape(channel[1:]) + r'\.[0-9]+(?:-[A-Za-z0-9][A-Za-z0-9.-]*)?(?:\+[A-Za-z0-9.-]+)?', version) is not None)


def identity(image):
    parsed = metadata(image['image'])
    repository = image['repository']
    if repository != parsed['repository'] or image['architecture'] != parsed['architecture']:
        raise ValueError('image identity disagrees with its pullspec')
    return repository, image['architecture'], digest(image['manifest_digest'])


def runtime_digests(image):
    return {digest(image[field]) for field in ('manifest_digest', 'config_digest', 'index_digest') if image.get(field)}
