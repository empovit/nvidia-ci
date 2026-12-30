---
name: nvidia-ci-scenario-refactor
description: Plan or implement an incremental extraction of nvidia-ci Ginkgo scenario code into reusable lifecycle blocks. Use for NFD, GPU Operator, ClusterPolicy, workload, MIG, MPS, or similar scenario refactoring; not for ordinary feature fixes.
---

# Refactor test scenarios incrementally

Read the root `AGENTS.md` and the relevant stages of
[scenario-refactoring-plan.md](../../../docs/scenario-refactoring-plan.md).
Inspect the requested scenario, its callers and resource builders, current
labels/feature selection, parameters, reporting, and cleanup before editing.
Treat the plan's sequence as a starting point; scope each change to one
reviewable behavior slice. Keep Ginkgo as the runner until a separate framework
migration; selectors and external parameters may change in a coordinated
scenario-and-Prow cutover.

Design each reusable block around one capability and the operations that
capability actually needs. Give it validated, typed options; explicit client
or other dependencies; phase-specific verification; and a result that records
created versus borrowed resources. A block may create, wait, verify, or
destroy, but need not expose a universal lifecycle interface. Reuse
`internal/deploy.InstallOperator`, resource builders, and
`internal/testworkloads` when they already satisfy the contract. Add a small
interface only for a real variant or test seam.

Apply SOLID to actual seams: give a block one reason to change; add a variant
through a typed customization point when it changes behavior; keep error and
ownership behavior consistent for interchangeable variants; expose only the
operations a caller uses; and inject clients instead of reading globals. Use
DRY for behavior that must change together, not for superficially similar
lines. A strategy for policy customization or an owned-resource cleanup
handle is useful when it removes real branching or ownership ambiguity.

Keep Ginkgo composition thin: scenario code orders blocks, reports each phase
with `By`, asserts rich failures with Gomega, and stops after a required
failure. The block owns its verification criteria and returns the failed
operation and relevant object, observed state, and cause where available; do
not replace verification with
a bare success boolean or a log message. Where existing helper assertions
cannot yet be moved to the scenario boundary, mark helpers with
`GinkgoHelper` or use the correct Gomega offset and verify the rendered
failure location. Keep new reusable operations free of hidden env reads,
package-global cluster state, and Ginkgo label-filter decisions so another
runner can call them later.

Register teardown immediately after each owned resource exists, including
partial creation. A borrowed resource is verified before use and left in
place. The scenario chooses cleanup scope explicitly: per workload, after
shared setup, or retained for a disposable cluster. Continue cleanup after a
step failure and report cleanup failures without masking the primary one.

For each slice, state intended selection and result behavior, including
deliberate changes, exercise failure/partial-setup and cleanup ownership with
a focused check, and record which real-cluster path was or was not run. Before
changing env names, selectors, or commands, map all direct consumers and
inspect companion Prow source configuration. Prepare the scenario and Prow
changes together; switch callers and remove retired names and code in the same
cutover phase. Do not maintain parallel legacy configuration unless explicitly
required, and do not bundle a framework migration into this refactor.
