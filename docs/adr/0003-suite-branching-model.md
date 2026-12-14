# ADR 0003 — Specs are executed in Suites, through a Suite branch

- Status: accepted
- Date: 2026-05-16
- Amends: ADR 0001 (Spec target statuses), `../../ARCHITECTURE.md` (run engine, spec lifecycle, end-to-end flow)

## Context

Specs are never implemented one at a time: they are always executed as a group, called a **Suite**. `../../ARCHITECTURE.md` assumed one Spec → one branch → one code PR reviewed by a human. That model produces too many PRs for a group of related Specs. It also can't express a dependency between two Specs that are implemented together.

## Decision

Branch layout, in each Repository targeted by at least one Spec of the Suite:

```
main
 └─ suite/<name>          created by the run engine when the Suite starts
     ├─ spec/<id>         first commit = the Spec, under the service account
     └─ spec/<id>
```

1. A **Run** is one implementation attempt of a Suite.
2. Each Spec target works on its `spec/<id>` branch, which starts from the Suite branch. Once its Tasks are done and CI passes, the branch merges **automatically** into the Suite branch, with no human review. The Spec target becomes `awaiting_review`.
3. When every Spec target of the Suite is `awaiting_review`, the run engine opens **one PR per Repository** from `suite/<name>` to main. **These PRs are the only human code-review point.** When they merge, the Spec targets become `merged`, and each Spec becomes `implemented` once all its targets are merged.
4. Dependencies:
   - A dependency **inside the Suite** counts as met once it is `awaiting_review`. The dependent Spec branches from the Suite branch after that merge.
   - A dependency **outside the Suite** must already be `implemented`.

Spec target status: `pending → in_progress → awaiting_review → merged | rejected`.

A Suite has no lifecycle of its own. It represents a group of Specs being built together, and any state shown for it is computed from the statuses of its Specs.

## Consequences

- Human review happens on bigger PRs, one per Repository per Suite, instead of one per Spec. That means fewer PRs, but each one is larger.
- The automatic merges into the Suite branch rely on CI and pass no human checkpoint. The safeguard moves to the Suite PR.
- Merge conflicts between Spec branches show up in the Suite branch, and the run engine has to handle them.
- When a Suite PR is closed without merging, every Spec target in **that Repository** becomes `rejected`. Other Repositories are not affected, so a Spec can end up partially merged.
- To retry, start a new Run on the **same Suite**, limited to the `rejected` Spec targets. It deletes and recreates `suite/<name>` from main in the affected Repositories and sets those targets back to `pending`.
- If the fix requires changing a Spec, a new Spec that `supersedes` it is written. Because validated Specs never change, that new Spec goes into a **new Suite**.
