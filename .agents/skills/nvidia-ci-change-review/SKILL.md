---
name: nvidia-ci-change-review
description: Review a nvidia-ci test automation diff or draft PR for scenario selection, failure reporting, cleanup ownership, parameters, and design quality. Use for pre-PR review or code review; it does not implement the change.
---

# Review NVIDIA CI test changes

Review the requested diff and its affected callers, suites, and CI selection
contract. Follow the repository `AGENTS.md`. For changes to selectors, runner
commands, or jobs, follow its companion repository process before claiming CI
selection is correct. Do not mutate the repository during a review.

Check concrete failure cases, in this order:

1. **Selection and prerequisites:** For affected job and documented
   `TEST_FEATURES`/`TEST_LABELS` combinations, can the selected scenario run
   from its declared starting state? Does a selected `It` rely on an unselected
   sibling? Does the Prow invocation select the intended new flow?
2. **Failure visibility:** Do create, wait, verify, and workload checks identify
   the failing phase and relevant object or observed state? Does a required
   failure stop the scenario? If Gomega is called in a helper, does the failure
   point to a useful call site with `GinkgoHelper` or a correct offset?
3. **Lifecycle and ownership:** What is created, reused, restored, or deleted
   after success, partial setup, failure, and retained-operator runs? Are
   cleanup callbacks registered before later fallible work? Can one cleanup
   failure hide another or the primary failure? Does any path delete a borrowed
   resource?
4. **Parameters and design:** Are options validated, typed, and scoped to the
   block, with env/CLI parsing at the suite boundary? Does the change reuse an
   existing builder or operation? Identify concrete duplication or coupling;
   do not demand an interface or pattern without a real use.
   If the external contract changed, did the same phase switch every caller
   and remove retired env names, defaults, labels, and paths without leaving
   an unrequested compatibility layer?
5. **Evidence:** Check the narrow automated validation and, when the change
   needs cluster behavior, the available integration result. State exactly what
   remains unverified. Do not run a live cluster test without authorization.

Report actionable findings first, each with severity, file/line, a concrete
trigger and outcome, and the smallest fix. Then give a brief verdict on PR
readiness and the checks inspected. If there are no findings, say so; do not
invent style findings or a line-count target.
