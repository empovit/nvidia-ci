# NVIDIA-1772 work handoff

## Current state

This branch preserves the exploratory implementation from PR #893 before it is split into smaller, focused stages.

The current implementation already contains:

- Reusable version-update phases:
  - `detect-versions`
  - `filter-driver-images`
  - `create-test-commands`
  - `create-version-pr`
- Raw-to-effective OCP projection for signed driver images.
- PEP 440-aware OCP patch candidate handling.
- Signed-driver availability checks using:
  - OCP release payload lookup
  - Driver Toolkit metadata
  - Precompiled GPU driver tag lookup
- Effective-version tracking in `signed_versions.json`.
- Structured issue synchronization through a generic `sync-issues` action.
- Broad migration of several issue-creating workflows to the generic action.
- Focused tests for the projection and version-selection behavior.

## Why this work is being staged

The current branch mixes several concerns:

1. Version-update workflow decomposition.
2. Signed-driver OCP projection.
3. Driver-image lookup.
4. Issue-creation standardization.
5. Broader workflow cleanup.

Those should be delivered as small, independently reviewable PRs.

## Recommended staged plan

### Stage 1 — Driver image filtering

Goal:
- Introduce a signed-only driver-image filtering step.
- Keep the existing version-update workflow structure intact.
- Enable the step only for the signed workflow.

Scope:
- Add a reusable filtering step.
- Invoke it conditionally from the signed workflow.
- Do not yet refactor unrelated workflows.
- Do not yet standardize issue creation.

### Stage 2 — Reusable building blocks

Goal:
- Split the unified version-update workflow into smaller reusable building blocks.
- Compose standard and signed workflows from those blocks.
- Remove the conditional driver-filter flag once composition is in place.

Scope:
- `detect-versions`
- `filter-driver-images`
- `create-test-commands`
- `create-version-pr`

### Stage 3 — Cleanup and reuse

Goal:
- Refactor other workflows that can benefit from the reusable building blocks.
- Standardize issue creation behind a single reusable action.
- Avoid coupling this cleanup to the signed-driver feature.

## Suggested next implementation

Start from `upstream/main`.

For Stage 1:

1. Add a small reusable workflow or action for driver-image filtering.
2. Invoke it only from the signed version-update workflow.
3. Keep the standard workflow unchanged.
4. Use a simple input such as `enable-driver-filtering`.
5. Ensure the filtering step fails on lookup errors.
6. Do not create per-image issues.
7. If needed, emit one aggregate delayed-driver notification.

For Stage 2:

1. Split the unified workflow into separate reusable phases.
2. Compose the standard and signed workflows explicitly.
3. Remove the flag-based branching.
4. Reuse the same command-generation code for both flows.

For Stage 3:

1. Generalize issue synchronization.
2. Migrate workflows incrementally.
3. Preserve `notify-failure` as a workflow-failure-specific wrapper.

## Key files from the exploratory work

- `.github/scripts/gpu_operator_versions/detect_versions.py`
- `.github/scripts/gpu_operator_versions/filter_driver_images.py`
- `.github/scripts/gpu_operator_versions/create_test_commands.py`
- `.github/scripts/gpu_operator_versions/version_pipeline.py`
- `.github/scripts/gpu_operator_versions/driver_images.py`
- `.github/workflows/detect-versions.reusable.yaml`
- `.github/workflows/filter-driver-images.reusable.yaml`
- `.github/workflows/create-test-commands.reusable.yaml`
- `.github/workflows/create-version-pr.reusable.yaml`
- `.github/actions/sync-issues/action.yaml`

## Important design decisions to preserve

- A successful lookup with no matching tags is a normal “not available” result.
- Registry, tool, OCP metadata, DTK metadata, or parsing failures must fail the workflow.
- The signed workflow should use an effective OCP map, not post-filter planned tests.
- `signed_versions.json` should track effective OCP versions.
- Avoid creating one issue per missing driver image.
- Use one aggregate delayed-driver notification if maintainer notification is needed.
- Keep workflow failure notifications separate from expected delay notifications.

## New-session kickoff

Use this prompt to continue the work in a fresh session:

```text
Please continue the NVIDIA-1772 staged implementation from the handoff file at
.github/NVIDIA-1772-handoff.md.

Start with Stage 1 only: create a small, focused PR from upstream/main that adds
a signed-driver image filtering step to the current version-update workflow and
invokes it only from the signed-driver workflow. Leave the regular workflow
unchanged. Do not split the workflow into reusable building blocks in this PR,
and do not migrate unrelated workflows or issue creation.

For Stage 1:
- A successful registry lookup with no matching driver tags is a normal
  “not available” result, not an error.
- Registry authentication, tool, OCP metadata, DTK metadata, and parsing
  failures must fail the workflow.
- Maintainers must be notified when the newest raw OCP patch is delayed because
  no matching precompiled driver image exists.
- Use one aggregate GitHub issue for delayed driver-image releases; do not
  create one issue per missing image or per OCP patch.
- Update the existing aggregate issue when the delayed set changes, and close it
  when all expected images are available.
- Keep workflow-failure notifications separate from expected delay
  notifications.

After Stage 1 is complete, stop and report the branch, commit, validation, and
remaining unverified items. Do not start Stage 2 until I review Stage 1.

Stage 2 will split the unified workflow into reusable building blocks and
replace flag-based branching with explicit workflow composition. Stage 3 will
clean up and reuse issue creation across other workflows.
```

## Current branch state

- Exploratory PR: https://github.com/rh-ecosystem-edge/nvidia-ci/pull/893
- Backup branch: `codex/nvidia-1772-work-backup`
- Handoff file: `.github/NVIDIA-1772-handoff.md`
- The exploratory PR is intentionally broad and should not be extended further.
- Start Stage 1 from `upstream/main`, not from the exploratory PR branch.
