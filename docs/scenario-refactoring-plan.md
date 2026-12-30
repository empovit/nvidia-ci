# Scenario refactoring plan

## Goal and boundary

Keep Ginkgo as the runner for now. Make smoke, MIG, MPS, time-slicing, network,
and DRA scenarios explicit compositions of reusable operations. Each operation
owns its verification criteria, reports the exact failing phase, and exposes
the state needed to clean up only what it created. Parse external parameters
at the suite boundary and pass typed options to reusable code; replace old
env names or flags at a coordinated cutover rather than maintaining two
configuration surfaces. A future runner should be able to call the
operations without importing Ginkgo or reading process-wide test state.

## Audit: current design

What this repo does: It runs NVIDIA GPU and Network Operator integration
checks against a preinstalled OpenShift cluster. The expected load is one
expensive cluster workflow at a time, selected by `TEST_FEATURES` and Ginkgo
`TEST_LABELS`; correctness, cleanup, and failure diagnosis matter more than
throughput. This review followed the GPU/NFD/MIG/MPS setup paths and sampled
Network Operator and DRA; it did not inspect every test or run a cluster.

### Must fix as the affected paths are refactored

1. **Config errors can become setup panics**
   ([config.go](../internal/nvidiagpuconfig/config.go),
   [clusterpolicy_test.go](../tests/nvidiagpu/clusterpolicy_test.go)).
   The GPU config constructor returns `nil` after an invalid env value, while
   GPU `BeforeAll` immediately reads fields from that pointer; the NFD config
   error is also discarded there. An invalid `NVIDIAGPU_CLEANUP` value can
   therefore hide the actual configuration error behind a panic. Return and
   assert parsing errors at the suite boundary before using either config.

2. **Label text controls teardown**
   ([mig.go](../pkg/mig/mig.go),
   [clusterpolicy_test.go](../tests/nvidiagpu/clusterpolicy_test.go)).
   `ShouldKeepOperator` checks `strings.Contains` for follow-on labels.
   A filter such as `gpu && !single-mig` contains `single-mig` text even though
   it excludes that spec, so local teardown can be skipped unexpectedly. Choose
   retention from the explicit scenario cleanup policy and ownership; update
   affected jobs and scenarios together when the behavior changes.

### Should fix

3. **One spec does setup for other selected specs**
   ([clusterpolicy_test.go](../tests/nvidiagpu/clusterpolicy_test.go),
   [mig_test.go](../tests/mig/mig_test.go)).
   The GPU Ordered suite puts operator deployment in one `It` and MIG checks
   in later `It` blocks; the separate MIG suite assumes an operator exists.
   A label filter can select a dependent check without selecting its setup.
   Make prerequisites explicit in each scenario or require and verify an
   external setup before the first dependent step.

4. **Reusable packages invoke the test runner**
   ([utils.go](../pkg/nfd/utils.go), [mig.go](../pkg/mig/mig.go)).
   NFD and MIG helpers call `By`, `Expect`, and `Skip` from `pkg/`, and MIG also
   reads Ginkgo's label filter. These operations cannot be called cleanly by
   another runner or small unit checks, and failures can point into helper
   code. Keep resource checks in reusable code, return phase-specific errors,
   and let a thin Ginkgo scenario assert them. Mark any transitional assertion
   helper with `GinkgoHelper` or an appropriate offset.

5. **Cleanup has multiple overlapping owners**
   ([clusterpolicy_test.go](../tests/nvidiagpu/clusterpolicy_test.go),
   [mig.go](../pkg/mig/mig.go), [mps_test.go](../tests/mps/mps_test.go)).
   The GPU suite mixes local defers, `AfterAll`, and `DeferCleanup` with global
   cleanup flags and label checks; MIG and MPS add their own teardown. Partial
   setup and reusable operators make it difficult to tell which path owns a
   resource. Record ownership on creation, register teardown immediately,
   and make per-workload versus retained setup policy explicit.

6. **Parameters are spread across process state**
   ([config.go](../internal/nvidiagpuconfig/config.go),
   [config.go](../internal/nvidianetworkconfig/config.go),
   [inittools.go](../internal/inittools/inittools.go)).
   Env parsing, CLI flags, and cluster-client initialization happen in
   different packages, including import-time initialization. A block's inputs
   are difficult to enumerate and reuse. Parse once at the suite boundary,
   validate combinations, then pass block-specific typed options and client
   dependencies. Namespaced options avoid collisions; retire old env names
   when the scenario and its Prow job switch to the new inputs together.

7. **Large suites combine unrelated jobs**
   ([clusterpolicy_test.go](../tests/nvidiagpu/clusterpolicy_test.go),
   [deploynno_test.go](../tests/nvidianetwork/deploynno_test.go),
   [mig.go](../pkg/mig/mig.go)).
   These files contain roughly 1,610, 2,000, and more than 2,000 lines
   respectively. Setup, resource configuration, waiting, workloads, policy
   variants, and cleanup change together. Extract by capability and scenario
   dependency, retaining existing builders; do not split merely by line count.

Useful starting points already exist: `internal/deploy.InstallOperator`
accepts typed OLM installation parameters and returns created or observed
builders; `internal/testworkloads` separates pod creation, waiting, success
criteria, and deletion; `tests/dra/shared` has focused verification functions.
The extraction should improve their error and ownership contracts where needed
instead of introducing a second general test framework.

Verdict: Start with explicit ownership, configuration errors, and one complete
smoke path; these let later variants share setup safely. No credible line or
dependency reduction estimate exists before the paths are separated.

## Target contracts

| Concern | Contract for a reusable block | Ginkgo scenario responsibility |
| --- | --- | --- |
| Input | Typed, validated options and explicit client/dependencies | Parse the selected external inputs, apply defaults, select variant; remove obsolete names at cutover |
| Lifecycle | Expose only needed create, wait, verify, restore, or delete operations | Order required operations; stop after first required failure |
| Verification | Check the resource-specific outcome; return the operation and relevant object, observed state, and wrapped cause where available | Emit `By`, assert the failure with Gomega, preserve a useful call site |
| State | Return a handle or result even after partial creation, with created/borrowed ownership | Register cleanup as soon as ownership is acquired |
| Teardown | Delete or restore only owned state; report failures | Choose per-workload, end-of-scenario, or retained-operator policy; continue teardown after failure |
| Reuse | Verify borrowed setup before using it; do not assume another `It` ran | Declare the starting state and shared setup scope |

Avoid a mandatory `Step` interface for every operation. Some checks only
verify; a workload may create, wait, verify success, and delete; OLM setup
may create several resources and return a partial result after failure. Use
small interfaces at real alternate implementations or test seams. Keep
resource-specific policy transformations, such as MIG customization, separate
from OLM installation and from workload execution.

## Scenario composition to reach

| Scenario | Ordered capabilities | Cleanup choice |
| --- | --- | --- |
| Smoke | NFD operator ensure/verify; NFD CR create/ready; GPU Operator install/verify; ClusterPolicy create/ready; GPU burn create/run/verify | Remove owned workload and policy; uninstall owned operators only when selected |
| MIG | Same shared prerequisites; MIG policy/node configuration and readiness; MIG workload/verification | Restore changed policy/node state and workload; operator retention explicit |
| MPS and time-slicing | Same prerequisites; variant-specific policy or plugin configuration; workload/verification | Restore variant state; select setup reuse explicitly |
| Network Operator | NFD and NNO prerequisites; NicClusterPolicy; selected RDMA/network workload | Respect external network resources and borrowed operator state |
| GPUCluster/DRA | Existing GPUCluster and DRA prerequisites; claims and workloads | Keep their current early `DeferCleanup` behavior while moving verification into blocks |

The cleanup choice distinguishes an expensive shared installation from a
per-test workload. A disposable AWS cluster may intentionally keep the
operator, but owned workload resources can still need cleanup so later checks
are not contaminated. The selected Ginkgo label does not grant ownership.

## Cutover rule

Internal extraction can happen in phases while existing jobs still use the
current entry points and old env names remain the sole external inputs. Do
not introduce replacement env parsing until its cutover. When a phase changes
an external input or selector, prepare the scenario, suite boundary, runner,
affected Prow source and
generated jobs, direct callers, checks, and user-facing parameter guidance as
one coordinated cutover. Review the paired repository changes together and
do not treat either side alone as a finished delivery. Delete the retired env
names, flags, and scenario paths in that phase; do not add compatibility
aliases solely to bridge the refactor. Record intentional behavior changes
instead of requiring parity with a design being replaced. If a legacy path
serves several scenarios, cut over all its consumers together; merge planned
phases rather than leave one consumer on a retired contract.

## Incremental delivery

1. **Record selection and state baselines.** For each existing GPU smoke,
   single/mixed MIG, MPS, time-slicing, Network Operator, and DRA path, record
   the `TEST_FEATURES`, label expression, required preinstalled state, env/CLI
   inputs, resources created or borrowed, cleanup flags, and reporter output.
   Use the companion `openshift/release` source configuration to map actual
   Prow invocations before any selector change. Capture at least default GPU,
   explicit MIG, and cleanup-disabled behavior as the change baseline.
   Completion: a reviewer can tell which scenario each current job runs and
   who owns each cluster object.

2. **Prove the block contract on one small workload.** Adapt GPU burn or
   VectorAdd through the existing `internal/testworkloads` pattern. Keep pod
   creation, scheduling/start wait, completion, and application success as
   distinguishable failures. Return a cleanup handle immediately after pod
   creation and prove partial setup teardown. Completion: a focused unit check
   shows the failing phase and owned resource cleanup; the Ginkgo report
   points to the scenario call site and names the failed phase.

3. **Extract shared prerequisites.** Separate NFD operator ensure/verify,
   NFD CR create/ready, GPU Operator install/verify, and ClusterPolicy
   customization/create/ready. Reuse `InstallOperator` and existing builders.
   Let each operation return its ownership and partial result; do not fold all
   prerequisites into one opaque `InstallEverything` call. Completion: each
   operation can be checked with explicit options and a supplied client, and
   failure in any prerequisite stops the scenario while cleanup still runs.

4. **Compose the smoke scenario.** Make one selected scenario execute the
   prerequisite blocks and GPU burn in order. Update its job invocation,
   selector, and external parameters in the same cutover if they change;
   remove the old smoke path and retired inputs in that phase. If its current
   setup `It` serves MIG or another variant, combine this cutover with stage 5
   so those consumers move together. Compare failure messages and artifact
   collection, identifying deliberate changes. Make the current whole-GPU
   preparation explicit: the existing path disables active MIG before GPU
   burn, so decide and verify the required
   starting state and restore any owned change when cleanup applies.
   Completion: the selected smoke path verifies NFD, GPU Operator,
   ClusterPolicy, and GPU burn, with no dependency on a sibling `It`;
   retained-operator and full-cleanup runs both honor ownership.

5. **Compose MIG variants, then MPS and time-slicing.** Reuse prerequisite
   blocks; move MIG/MPS policy changes and workload checks into separate
   blocks with typed options. Record the prior ClusterPolicy and node-label
   state before mutation, and restore owned changes where cleanup is enabled.
   Support shared setup by an explicit scenario scope or verified borrowed
   setup. Switch affected Prow jobs and remove obsolete variant inputs or
   paths with each scenario cutover. Completion: selecting each variant runs
   its complete declared flow, and failure of customization or readiness does
   not start its workload.

6. **Apply the pattern to Network Operator and GPUCluster/DRA.** Split the
   large NNO deployment scenario by OLM install, NicClusterPolicy readiness,
   network objects, and RDMA workload. Keep the focused DRA verification
   helpers, adding ownership and typed options where their callers need them.
   Coordinate any changed job inputs with the scenario that consumes them.
   Completion: each selected scenario states its external cluster
   prerequisites and does not silently change another scenario's resources.

7. **Finish the shared-code cleanup.** Once the last direct caller has moved,
   remove unused global state, duplicate setup, label-filter string inspection
   for ownership, and obsolete cleanup in the same delivery as that caller's
   cutover. Do not defer removal of legacy env aliases to a later phase. For
   changed selectors or commands, update companion source and generated jobs
   together, following its repository rules and using a writable fork.
   Completion: the job matrix selects the intended new scenarios, no path
   relies on another `It` to have run, and each PR records focused validation
   plus any cluster path awaiting a real run.

Each delivery slice should change one scenario or shared capability and its
direct callers. Use focused checks for configuration errors, phase failures,
selection, and cleanup ownership. Run a relevant cluster path only when an
authorized testbed is available; report any unverified path in the PR. Save
the framework migration for later, after reusable operations no longer depend
on Ginkgo selection or global process state.

Not checked: the full Network Operator and DRA implementations, real OpenShift
behavior, and current Prow job mapping. The local companion checkout was clean
on `main` at `53e8d955`, but upstream currentness could not be verified because
the read-only remote query could not resolve `github.com`.
