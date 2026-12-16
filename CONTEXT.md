# LEAF — Domain Context

Glossary of the domain terms used across LEAF. When a term here conflicts with `ARCHITECTURE.md`, this file is the newer decision.

## Organization structure

- **Organization**: The top-level tenant. It owns Projects.
- **Project**: A unit of work inside an Organization. It has at least one Repository and exactly one Document space, which all its Repositories share.
- **Repository**: One SCM repository (GitHub, GitLab, …) linked to a Project through `ScmProvider`. A Repository belongs to exactly one Project. It sets the default Sandbox image for the Sessions that work on it.
- **Document space**: The shared folder of a Project that holds its Documents in a tree of sub-folders, shared by all its Repositories. There is one per Project. It holds only the current Documents, with no version history. It does not contain Specs.
- **Document**: A file of any format in a Document space (Markdown, text, PDF, Word, spreadsheet, …), such as context, guides or ADRs. It is named by its path in the space's folder tree, and carries no metadata of its own beyond that. It replaces the term "knowledge page". It is written by the *Documents* module (`DocumentStore`), or by a sync from an outside system such as Confluence; an update overwrites it and a delete removes it. Agents discover and read Documents as read-only files, by listing and opening the folders of the Document space, which is shared live into their sandbox, outside the Workspace. A Document added, changed or removed is visible to running Sessions straight away. Documents never appear as files in a Workspace. Agents write Documents only through the public API, with an explicit permission. A Spec can link to a Document by its path but never embeds it; the link breaks if the Document is moved or removed. See ADR 0004 and ADR 0008.

## Specs & Tickets

This module follows the same structure as the core: Organization > Project.

- **Spec**: A specification owned by a Project in the Specs & Tickets module. It is a **directory**, not a single file: a mandatory `SPEC.md` plus any other files it needs, of any format, such as more detailed Markdown (`technical.md`, `design.md`) or images (a screenshot of a prototype, a mockup). It targets one or more Repositories of its Project. It stays in the module until implementation starts. Then it is committed to each targeted Repository, then reviewed and merged there. See ADR 0001 and ADR 0009.
- **SPEC.md**: The entry point of a Spec. It holds the Spec's frontmatter and links to the Spec's other files by relative paths. Every file in a Spec's directory belongs to the Spec and is validated and frozen with it. Documents are never copied into a Spec, only linked to.
  _Avoid_: "spec file" for the whole Spec.
- **Spec target**: A (Spec, Repository) pair. It tracks the implementation of one Spec in one Repository through `pending → in_progress → awaiting_review → merged | rejected`. `awaiting_review` means the Spec branch has been merged into the Suite branch automatically, and is now waiting for the Suite PR to be reviewed. `rejected` means the Suite PR for that Repository was closed without merging. A Spec is `implemented` when all its Spec targets are `merged`, meaning the Suite PRs have reached main. See ADR 0003.

## Agents

- **Agent catalog**: A git repository that holds Agent profiles and Skills. Which catalog a Project uses depends on its Workflow: a prototype doesn't need the reviewer Agents that production work does. LEAF ships a base catalog as a separate repository. A catalog is **not** a Project Repository, since Specs never target it. See ADR 0005.
- **Agent profile**: The base definition of an Agent in an Agent catalog. It contains **only** the raw profile (system prompt and instructions) and the Skills associated with it. It carries no model, sandbox image or MCP settings.
- **Skill**: A reusable capability that an Agent profile can include, such as instructions and resources, loaded from the Agent catalog.
- **Agent**: An Agent profile as configured **for one Project**. The Project adds the model, MCP tools, budgets and, optionally, a Sandbox image that overrides the Repository's, and keeps a **per-Project version history** of the Agent's system prompt. When the catalog publishes a new profile version, the Agent updates **automatically**, and earlier versions are kept so the Project can return to them. The Planner assigns Tasks to Agents. An Agent has no identity of its own: its actions are recorded under the service account, together with the human who started the Run.
- **Agent adapter**: The plug-in that drives an agent tool, such as Claude Code, Codex or OpenCode, through `AgentAdapter`. It is not an Agent.
- **Model**: The LLM an Agent uses, reached through `ModelProvider`. It is a field of the Agent, not a separate actor.

## Execution

- **Workflow**: A fixed, declarative YAML configuration that lists the **Steps** of a Run and, for each agent Step, the Agent assigned to it. It has at least two levels: **Suite-level** Steps, which run once per Suite, and **Spec-level** Steps, which run for each Spec. It also says which Steps can **block** the flow and which Steps **loop back** to an earlier Step on error. See ADR 0006.
- **Step**: One stage of a Workflow, at Suite or Spec level. It is one of three kinds:
  - `agent`: done by an Agent in a Session.
  - `system`: done by the run engine or a module, such as opening the Suite PRs, waiting for CI or running a scanner.
  - `human`: an approval gate assigned to a role.

  A Step can be blocking, and it can name a Step to loop back to on error. **An Agent always acts on a single Repository.** A Suite-level `agent` Step therefore runs once per Repository of the Suite, on that Repository's `suite/<name>` branch. It can read other Repositories only through a read-only MCP tool.

Hierarchy: Suite → Run → Task (Step × Spec target, or Step × Suite) → Session. The order between Specs comes from `depends_on`, and the run engine works it out. A Workflow defines only the order within one Spec or one Suite.

- **Suite**: A group of Specs that are being built together. A Suite has **no lifecycle of its own**: any state shown for it is computed from the statuses of its Specs and Spec targets. It is for *execution*, unlike Epics and Tickets, which are for *planning*. When a Suite starts, the run engine creates a branch `suite/<name>` in each Repository that its Specs target. Each Spec target then branches from it as `spec/<id>`, and that branch's first commit carries the Spec. Spec branches merge into the Suite branch automatically once their Tasks are done and CI passes. Then one PR per Repository goes from the Suite branch to main, and **that PR is the human review point**. A dependency inside the Suite counts as met once it has merged into the Suite branch. A dependency outside the Suite must already be `implemented`. See ADR 0003.
- **Run**: One implementation attempt of a Suite, owned by the core's run engine from the entry check to the Suite PRs. A Suite can have several Runs. A later Run covers only the `rejected` Spec targets: it recreates `suite/<name>` from main in the affected Repositories and puts those targets back to `pending`.
- **Task**: One execution of one Step, either for one Spec target (Spec-level) or for one Repository of the Suite (Suite-level). It is assigned to the Step's Agent, and its status includes `awaiting_human` for when the Agent needs a decision. A loop-back creates a **new** Task for the target Step, so every attempt has its own audit trail. See ADR 0007.
- **Session**: One Agent conversation that executes a Task, inside one sandbox that holds a Workspace. A Task can have several Sessions, for example after a crash or timeout. While its Task is `awaiting_human`, a Session is **suspended, not ended**: the sandbox stays alive and the Session resumes exactly where it stopped. See ADR 0002. The audit log, quotas and token budget are recorded per Session and add up to the Task and the Run.
- **Sandbox image**: The container image a Session's sandbox starts from. It carries only the Repository's toolchain; LEAF adds its own tooling (the agent tool, document extractors, Docker) to it when the sandbox starts. Each Repository sets a default one, and an Agent can override it. It is pinned to an exact version, so every Session of a Run starts from the same image.
- **Docker access**: The right of an Agent to run Docker inside its Session's sandbox, through a Docker daemon of its own that lives and dies with the sandbox. It is off unless the Project enables it for that Agent. Containers the Agent starts are inside the sandbox and follow its quotas and Network rules. A sandbox never sees the host's Docker.
- **Registry mirror**: The Organization's cache of container images, which every Session's Docker daemon pulls through. It needs no Network rule of its own.
- **Network rule**: An `allow` or `deny` rule on the outgoing traffic of sandboxes, matching a domain name. Network rules are set per Organization and per Project. Everything is denied unless a rule allows it, a Project can only narrow what its Organization allows, and a `deny` wins over an `allow` that matches the same destination.
- **SCM credential**: The secret that lets LEAF act on a Repository in its SCM, such as a personal access token (PAT), an app installation token or an OAuth token. Only the core holds it. It never enters a sandbox, and no Agent ever sees it.
  _Avoid_: "PAT" for SCM credentials in general.
- **Push**: Sending the commits of a Workspace's branch to its Repository. An Agent only commits in its Workspace. The run engine pushes for it, with the SCM credential, and always to the branch the run engine chose for the Task. Commits are authored by the service account; the run engine refuses to push rewritten history, changes to the Spec's directory, or changes to CI configuration unless the Agent is allowed to make them.
- **Workspace**: The working copy of one Repository, on one branch, inside a Session's sandbox. It is provided by `WorkspaceProvider`. It is **not** a container inside a Project.
