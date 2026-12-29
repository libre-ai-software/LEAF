# LEAF glossary

The domain terms used across LEAF, each defined once. [`ARCHITECTURE.md`](ARCHITECTURE.md) and [`docs/architecture/`](docs/architecture/) describe how they work together; this file says only what each term *is*.

Glossary terms are capitalized here; the architecture documents write them in lowercase.

## Deployment and tenancy

- **Deployment**: One installation of LEAF, in the Local (Docker Engine) or Scale (Kubernetes) topology, run by its **Operator**.
- **Operator**: Whoever runs a **Deployment**: they install **Plugins**, and choose its **Isolation level** and whether it offers **Docker access**.
  _Avoid_: admin (an Organization has administrators, a Deployment has an Operator).
- **Organization**: The top-level tenant of a **Deployment**, which owns **Projects**.
- **User**: A human who signs in to LEAF and acts with the roles the Organization and its Projects give them.
- **Project**: A unit of work inside an **Organization**, with at least one **Repository** and exactly one **Document space**.
- **Repository**: One SCM repository, linked to exactly one **Project**, with its own **SCM connection**, **Workflow**, default **Sandbox image** and optional **Setup command**.
- **SCM connection**: The link between one **Repository** and its SCM, through that SCM's `ScmProvider` **Plugin**. It belongs to that Repository, not to the **Organization** or the **Project**. It holds one **SCM credential** and one **Service account**.
- **SCM credential**: The secret that lets LEAF act on a **Repository** through its **SCM connection**, such as an app installation token, an OAuth token or a personal access token. It never enters a **Sandbox**.
  _Avoid_: "PAT" for SCM credentials in general.
- **Service account**: The SCM identity of an **SCM connection**, such as a bot user or a GitHub App, under which LEAF commits, pushes and opens **Suite PRs**.

## Extensibility

- **Module**: A built-in functional area of LEAF, such as Specs & tickets, Documents or SCMs, configured but never replaced.
  _Avoid_: "base module", "module" for anything a third party ships.
- **Extension point**: A versioned interface, owned by the core or by a **Module**, that a **Plugin** implements, such as `TrackerProvider` or `AgentHarness`. It is the only way to extend LEAF.
  _Avoid_: hook, "provider" for the concept.
- **Core service**: A versioned interface that the core implements for **Plugins**, such as `Tickets` or `PluginStore`. It is the only way a Plugin calls into LEAF.
  _Avoid_: dependency, host API, "calls" or "dependsOn" for the manifest field (it is `uses`).
- **Plugin**: A package that implements one or more **Extension points**, with access only to the **Core services**, secrets, network destinations and events it declares. A **bundled Plugin** ships with LEAF; anyone can publish a third-party one.
  _Avoid_: module, plug-in, extension, connector.

## Specs & tickets

- **Epic**: A group of **Tickets**, for planning.
- **Ticket**: A unit of planned work in the Specs & tickets **Module**, which a **Plugin** can sync both ways with an outside tracker. Each **Spec** names its Ticket.
- **Spec**: A specification owned by a **Project**, validated by a human in LEAF and frozen from then on, which targets one or more of the Project's **Repositories**. It is a directory: a mandatory **SPEC.md** plus any other files it needs.
- **SPEC.md**: The entry point of a **Spec**, holding its frontmatter and linking to its other files by relative paths.
  _Avoid_: "spec file" for the whole Spec.
- **Spec target**: A (**Spec**, **Repository**) pair, which tracks the implementation of one Spec in one Repository.
- **Drift**: A mismatch between an implemented **Spec** in LEAF and its committed copy in a **Repository**'s main branch. A drifted Spec blocks new **Runs** on it and its dependents until a human resolves it.

## Documents

- **Document space**: The one shared folder of a **Project**, holding its **Documents** with no version history.
- **Document**: A file of any format in a **Document space**, named only by its path. **Agents** read it as a read-only file and write it only from a **Conversation**.

## Agents

- **Agent catalog**: A git repository of **Agent profiles** and **Skills**. LEAF ships a base one; it is never a Project **Repository**.
- **Agent profile**: The harness-neutral definition of an **Agent** in an **Agent catalog**: its system prompt, instructions and **Skills**, and nothing else.
- **Skill**: A reusable capability, such as instructions and resources, that an **Agent profile** includes.
- **Agent**: An **Agent profile** configured for one **Project** under a name unique in it, with its **Model**, default **Thinking level**, MCP tools, **Docker access** and optional **Sandbox image**. It has no identity of its own.
- **Agent harness**: The **Plugin** that tells the core how to start and configure an agent tool, such as Claude Code, Codex or OpenCode, through `AgentHarness`. The core, not the harness, then exchanges with the tool. A **Project** uses one for all its **Agents**; it is not an Agent.
  _Avoid_: Agent adapter.
- **Model**: The LLM an **Agent** uses, reached through the **LLM gateway**. It is a setting of the Agent, not an actor.
- **Thinking level**: How much an **Agent**'s **Model** reasons before it answers, on a scale shared by all **Agent harnesses**: `off`, `low`, `medium`, `high` or `max`.
  _Avoid_: reasoning effort, thinking budget.
- **LLM gateway**: The **Module** every **Model** call goes through. It holds the provider keys and enforces **Token budgets**.
- **Token budget**: The tokens an **Organization** or a **Project** may spend on **Models**. There is none per **Agent**.

## Execution

- **Run engine**: The part of the core that owns every **Run**, from its **Entry check** to its **Suite PR**, and enforces the rules no **Workflow** or **Plugin** can bypass.
- **Suite**: A group of **Specs** built together, with no lifecycle of its own. It is for execution, where **Epics** and **Tickets** are for planning.
- **Run**: One implementation attempt of a **Suite** in one **Repository**. The Runs of a Suite in different Repositories are independent.
- **Entry check**: The first stage of a **Run**, which refuses to start it unless its **Specs**, dependencies, **Workflow** and **Sandbox images** are ready.
- **Suite branch**: The `suite/<name>` branch a **Run** creates from main, into which its **Spec branches** merge automatically.
- **Spec branch**: The `spec/<id>` branch of one **Spec target**, created from the **Suite branch** when the Spec target starts, whose first commit is the **Spec**.
- **Suite PR**: The one pull request a **Run** opens from its **Suite branch** to main. It is the only human code-review point.
- **Workflow**: The fixed, declarative list of **Steps** of a **Repository**'s **Runs**, stored as `.leaf/workflow.yaml`. Each Run pins the Workflow `version` it starts with.
- **Step**: One stage of a **Workflow**, either Suite-level (for the **Run** as a whole) or Spec-level (once per **Spec target**). Its kind is `agent` (done by an **Agent**), `script` (a fixed command in a **Sandbox**), `system` (done by the **Run engine** itself) or `human` (an approval gate).
- **Loop-back**: Going back from a failed **Step** to an earlier one (`on_error`), which creates a new **Task** with the failure's **Report** as input.
- **Rework**: The phase of a **Run** that a reviewer starts by requesting changes on its **Suite PR**. Its **Steps** work directly on the **Suite branch**, with the review as input, and it can happen several times in one Run.
  _Avoid_: retry (a new Run), **Loop-back** (started by a failed Step).
- **Task**: One execution of one **Step**, for one **Spec target** or for its **Run**.
- **Report**: The status, summary and findings that every **Task** ends with. It is stored by the **Run engine**, passed to later Tasks, and never committed.
- **Session**: One **Agent**'s work inside one **Sandbox**, executing either a **Task** or a **Conversation**. While it waits for a human, it is suspended for a limited time, then ended; a new Session takes over when the human answers.
- **Transcript**: The ordered record of everything exchanged in a **Session**, kept by the core. It is the only authoritative record of the Session: the agent tool's own files are disposable.
  _Avoid_: log, session history.
- **Conversation**: A free exchange that a **User** starts with any **Agent** of a **Project**, outside any **Run**. It never changes code: its Agent acts only through LEAF actions (draft a **Spec**, create or update a **Ticket**, write a **Document**), with the User's permissions.
  _Avoid_: chat, free Session.
- **Repository clone**: The one bare clone of a **Repository** that LEAF keeps outside any **Sandbox**, and from which every **Workspace** is made. It is disposable: the SCM stays the source of truth.
  _Avoid_: mirror (see **Registry mirror**), worktree.
- **Git service**: The part of the core that owns every **Repository clone** and does all git operations outside **Sandboxes**, for the **Run engine** and the Code **Module**. It is not a **Core service**.
- **Workspace**: The working copy of one **Repository**, on one branch, inside a **Sandbox**. It is always created fresh and independent of every other Workspace, and is not a container inside a **Project**.
- **Setup command**: The optional command of a **Repository** that installs its dependencies in a fresh **Workspace**, before the **Agent** or script starts.
- **Push**: Sending a **Workspace**'s commits to its **Repository**, which only the **Run engine** does, through the **Git service**, never the **Agent**.

## Sandboxing

- **Sandbox**: The ephemeral, isolated environment in which a **Session** or a `script` **Task** runs, destroyed at the end.
- **Isolation level**: How strongly a **Deployment** isolates its **Sandboxes** (Weak, Standard, Hardened or Strong), chosen once by its **Operator** and never seen by **Projects**.
- **Sandbox image**: The container image, pinned to an exact version, that a **Sandbox** starts from. It carries only a toolchain, `git` and a shell; LEAF adds its own tooling at start.
- **Docker access**: The right to run Docker inside a **Sandbox**, through a Docker daemon that lives and dies with it. A Sandbox never sees the host's Docker.
- **Registry mirror**: The pull-through cache of container images that every **Sandbox**'s Docker daemon pulls through.
- **Package cache**: The pull-through cache of language packages (npm, PyPI, Maven…) that every **Sandbox** installs through, as the **Registry mirror** is for container images.
- **Artifact cache gateway**: The internal component through which every **Sandbox** reaches the **Registry mirror** and the **Package cache**, read-only. It enforces the rules both share, and is neither a **Module** nor a **Core service**.
  _Avoid_: artifact manager, artifact registry.
- **Egress proxy**: The only way out of a **Sandbox**: it enforces **Network rules** and injects credentials, so the Sandbox holds none.
- **Network rule**: An `allow` or `deny` rule on a domain name, set per **Organization** and per **Project**, applied by the **Egress proxy**. Everything is denied unless a rule allows it, and `deny` wins.
