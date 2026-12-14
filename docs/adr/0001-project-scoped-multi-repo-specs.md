# ADR 0001 — Specs are scoped to the Project and can target several Repositories

- Status: accepted
- Date: 2026-05-16

## Context

`../../ARCHITECTURE.md` tied each spec to a single repository: the spec was committed to that repository's working branch, and `depends_on` only worked within the same repository. Later we decided that a Project holds one or more Repositories (see `CONTEXT.md`). Features often change several of them at once, for example backend and frontend.

## Decision

- A **Spec** lives in the Specs & Tickets module, under the same structure as the core: Organization > Project. It belongs to a Project, not to a Repository.
- A Spec is **not** part of the Project's Document space.
- A Spec can target **one or more Repositories** of its Project. When implementation starts, it is committed to the working branch of each targeted Repository, then reviewed and merged in each one.

## Consequences

- The "same repository only" rule on `depends_on` is lifted. Dependencies may cross Repositories within the same Project.
- One implementation of a Spec now produces several branches, one per targeted Repository. Progress is tracked per **Spec target**, which is a (Spec, Repository) pair with its own status. *(Superseded by ADR 0003: the statuses and merge flow are now defined there, through Suites.)*
  - The Spec is `implemented` only when every Spec target is `merged`.
  - There is no cross-repo atomic merge: SCMs can't provide one. Human review of each PR is the safeguard.
- The drift check must compare the database version with the copy in **each** targeted Repository.
- `../../ARCHITECTURE.md` must be updated: the spec lifecycle, the dependencies section and the run engine steps 3 and 6.
