"""GitHub issue alerting for precompiled GPU driver availability."""

import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from gpu_drivers import PRODUCTION_REGISTRY

ALERT_LABEL = 'missing-precompiled-driver'


def _gh_api(method, url, token, body=None):
    """Make a GitHub API request and return its parsed JSON response."""
    data = json.dumps(body).encode() if body else None
    request = Request(url, data=data, method=method, headers={
        'Authorization': f'token {token}',
        'Accept': 'application/vnd.github+json',
        'Content-Type': 'application/json',
    })
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def _issue_title(ocp_version, architecture):
    return f'Missing precompiled GPU driver: OCP {ocp_version} ({architecture})'


def _find_open_issue(token, github_repo, ocp_version, architecture):
    """Search for an open issue with the alert label matching this OCP version."""
    title = _issue_title(ocp_version, architecture)
    query = f'repo:{github_repo} is:issue is:open label:{ALERT_LABEL} "{title}" in:title'
    url = 'https://api.github.com/search/issues?' + urlencode({'q': query, 'per_page': '5'})
    result = _gh_api('GET', url, token)
    items = result.get('items')
    if not isinstance(items, list):
        raise ValueError('invalid GitHub issue search response')
    return items[0] if items else None


def alert_missing_driver(token, github_repo, ocp_version, architecture,
                         kernel_version, gpu_repo, timestamp):
    """Create or update a GitHub issue for a missing precompiled driver."""
    if not token:
        return
    existing = _find_open_issue(token, github_repo, ocp_version, architecture)
    if existing:
        comment = (f'### Pre-flight check update\n\n'
                   f'- **Timestamp:** {timestamp}\n'
                   f'- **Kernel:** `{kernel_version}`\n'
                   f'- **Registry:** `{PRODUCTION_REGISTRY}/{gpu_repo}`\n'
                   f'- **Status:** Still no matching driver tags found.\n')
        _gh_api('POST', existing['comments_url'], token, {'body': comment})
        print(f'GPU driver alert: updated existing GitHub issue #{existing["number"]}')
        return

    title = _issue_title(ocp_version, architecture)
    body = (f'The GPU precompiled driver pre-flight check found no matching driver images.\n\n'
            f'- **OCP version:** {ocp_version}\n'
            f'- **Architecture:** {architecture}\n'
            f'- **Kernel:** `{kernel_version}`\n'
            f'- **Registry:** `{PRODUCTION_REGISTRY}/{gpu_repo}`\n'
            f'- **Checked at:** {timestamp}\n\n'
            f'This issue will be automatically closed when matching driver tags become available.\n')
    issue = _gh_api('POST', f'https://api.github.com/repos/{github_repo}/issues', token,
                    {'title': title, 'body': body, 'labels': [ALERT_LABEL]})
    print(f'GPU driver alert: created GitHub issue #{issue["number"]}')


def alert_driver_found(token, github_repo, ocp_version, architecture,
                       driver_versions, timestamp):
    """Close any open missing-driver issue now that tags are available."""
    if not token:
        return
    existing = _find_open_issue(token, github_repo, ocp_version, architecture)
    if not existing:
        return
    comment = (f'### Resolved\n\n'
               f'Pre-flight check found matching driver versions: {", ".join(driver_versions)}\n'
               f'- **Timestamp:** {timestamp}\n')
    _gh_api('POST', existing['comments_url'], token, {'body': comment})
    _gh_api('PATCH', existing['url'], token, {'state': 'closed'})
    print(f'GPU driver alert: closed GitHub issue #{existing["number"]}')
