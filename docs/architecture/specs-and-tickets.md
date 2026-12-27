# Specs & tickets module

[← Architecture overview](../../ARCHITECTURE.md)

The Specs & tickets module is the most differentiating: it can run standalone (internal tracker) or sync with Jira, Linear, GitLab Issues or GitHub Issues through plugins that implement `TrackerProvider`: tickets sync both ways, while draft specs are only published, one way, from LEAF (see the optional draft sync below).

## Tickets and epics

Every ticket has a type, such as `Epic`, `UserStory`, `Enabler`, `Spike` or `Bug`. An epic is a ticket like any other, except that it only groups other tickets, its children:

- **No spec**: a spec can never name an epic as its `ticket`. The work of an epic is specified in its children's specs.
- **No effect on execution**: a child is implemented on its own, without waiting for the rest of its epic. Only its direct dependencies must be implemented first (see [Dependencies between specs](#dependencies-between-specs)); belonging to the same epic creates none.
- **Computed status**: an epic's status is computed from the statuses of its children, never set by hand.

## Spec lifecycle: validated in LEAF, committed with its implementation

A spec belongs to a project and targets one or more of its repositories. It is validated in the Specs & tickets module, and only enters each targeted repository when its implementation starts, in the same branch as the code.

1. **Draft (`draft`)**: the spec lives in the Specs & tickets module: all its files, `SPEC.md`, other Markdown files and images alike, with their history and comments. The UI editor saves them there, and an agent in a [conversation](conversations.md) can create a draft spec too. Nothing is written to the repository.
2. **Optional draft sync**: a per-project option publishes draft specs to one tracker chosen for the project (GitHub Issues, GitLab Issues, Jira, Linear…), through its `TrackerProvider` plugin. All the project's draft specs go to that tracker, whichever repositories they target and whichever SCMs those repositories use. The body of `SPEC.md` becomes the issue's description, and every other file of the spec's directory (other Markdown files, images…) is uploaded as an attachment of the issue, whether `SPEC.md` links to it directly or not. Links to those files, in the description, are rewritten to point to the attachments. Attachments follow the tracker's own rules (maximum file size, allowed file types…), which each `TrackerProvider` plugin reports: a file the tracker refuses is left out, the description says so in its place, and the spec is flagged in the UI as partially synced. The sync never blocks the draft. The sync is one-way, from LEAF to the tracker: LEAF remains the owner of the content, and nothing is re-imported from the issue.
3. **Validation (`validated`)**: an explicit human action in the module, restricted to authorized roles. It is blocked as long as the frontmatter is invalid, a relative link in one of the spec's Markdown files points to a file missing from the spec's directory (or outside it), the spec's directory exceeds its size limit, unresolved comments remain, the spec's `ticket` is an epic, a declared dependency does not exist, or the dependencies form a cycle. This is the first checkpoint of the flow, and the only validation of the spec: no spec PR is opened. After validation, the spec no longer changes: none of its files can be added, edited or removed.
4. **Implementation start (`in_progress`)**: when a run of a suite that contains the spec passes its entry check. In each targeted repository, the run engine commits the spec's whole directory (`specs/<id>/`, with `SPEC.md` and every other file) as the first commit of the spec branch, under the service account and before any agent action. The agent thus finds it in its workspace, and the spec reaches the main branch with the suite PR. Progress is tracked per **spec target**, a (spec, repository) pair: `pending → in_progress → awaiting_review → merged | rejected`.
5. **Implemented (`implemented`)**: every spec target is `merged`, meaning the suite PRs have reached the main branch of every targeted repository. The spec also stays in the module on the editor side, with the path and commit of its version in each repository. There is no cross-repository atomic merge: a suite PR closed without merging rejects only the spec targets of that repository, and a new run of the same suite in that repository retries them.
6. **Consistency check**: a scheduled job (cron) in the module regularly checks that each implemented spec in the module is identical to its version in the main branch of each targeted repository, file by file: a file added, changed or removed in `specs/<id>/` counts as a mismatch. No webhook: the cron alone is enough. On a mismatch, nothing is overwritten automatically: the spec is flagged as drifted in the UI, a `spec.drifted` event is emitted (and audited), and new runs on this spec or its dependents are blocked until a human chooses which version to keep.
7. **Evolution**: a validated spec no longer changes. Evolving a feature means writing a new spec that replaces the old one (`supersedes: <id>`), as with ADRs; it follows the same lifecycle. The decision history stays readable in the repository.

The tracking status (`in_progress`, `implemented`, `superseded`) lives only in the database: the committed `SPEC.md` keeps `status: validated`, which avoids modifying the spec in the repository at every step.

## Dependencies between specs

A spec declares the specs that must be implemented before it (`depends_on`). The module builds the project's dependency graph:

- **At validation**: each dependency must exist, and the graph must not contain a cycle.
- **At start**: a dependency outside the suite must already be `implemented`, or the run engine refuses to start. A dependency inside the same suite orders spec targets only in a repository that both specs target, where it is met once it has merged into that run's suite branch; between specs that share no repository it orders nothing, since the validated spec is the contract. Specs with no dependency between them can be implemented in parallel.
- **In the UI**: the graph is visible, with blocked specs and what blocks them.
- **Within the project**: a spec can depend on any spec of the same project, whatever repositories they target.
- **Superseded dependency**: if a dependency X is superseded by X′ (`supersedes`), the dependency remains satisfied by X's implementation; it is not automatically carried over to X′. The spec-writing agent decides case by case whether to depend on X′ and adds it if needed.

## Spec format

A spec is a directory. Only `SPEC.md` is mandatory: it is the entry point, and it references the spec's other files by relative links. Those files can be of any format and are named and arranged freely, for example more detailed Markdown (`technical.md`, `design.md`) or images (screenshots of a prototype, mockups). They all belong to the spec: they are drafted, commented on, validated and frozen with it; the editor lets users add, rename and remove them. Files of a spec are not documents, and documents from the document space are linked by path, never copied into a spec. A relative link to a file outside the spec's directory blocks validation, whereas a broken link to a document is only flagged: the spec is self-contained and cannot change after validation.

```
specs/SPEC-042/
├── SPEC.md              # mandatory: frontmatter + entry point
├── technical.md
├── design.md
└── img/
    └── prototype.png
```

In `SPEC.md`, only the YAML frontmatter is mandatory; it is validated on save and on validation. The other files have no frontmatter. The body is free-form Markdown: the module offers templates (EARS, acceptance criteria…) without imposing any.

```markdown
---
id: SPEC-042             # format customizable per project
title: CSV export of runs
status: validated        # draft | validated (tracking beyond that lives in the database)
ticket: LEAF-118         # never an epic
depends_on: [SPEC-031, SPEC-038]   # mandatory, empty list if none
supersedes: SPEC-017     # optional
---

(free-form body, linking for example to [the technical design](technical.md)
and ![the prototype](img/prototype.png))
```

A spec's directory is limited in size: the total of all its files must not exceed **5 MB by default**, configurable per project, which bounds the growth images bring to repositories. The editor refuses a file that would go over the limit. Image descriptions are not required: an agent whose model cannot read images works from the spec's text alone, so the text should carry what the agent must not miss.

Identifiers are customizable: the spec `id` format is configured per project, and any internal identifiers (requirements, criteria) are up to the team, with no platform enforcement.

This split gives:

- **For the implementation agent**: the whole spec, images included, is in the workspace from the branch's first commit, with no extra API call; the specs it depends on are already in the suite branch or the main branch when they target the same repository, and readable through the read-only MCP tool otherwise.
- **For the repository**: only specs that are actually implemented enter it, together with the code that realizes them, in the same PR.
- **For traceability**: from a line of code to the spec via git (commit → PR → spec), down to the requirement when the team uses identifiers, and from the ticket to the drafting history in the database.
- **For the editor**: all specs, whatever their status, remain viewable in the UI without reading the repository.
