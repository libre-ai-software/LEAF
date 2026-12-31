# Agents

[← Documentation](../README.md#documentation)

In a run, an **agent** always acts on a single repository; it can read the other repositories of the suite only through a read-only MCP tool. In a [conversation](conversations.md), it reads every repository of the project but changes none. It is a profile from an **agent catalog**, configured for one project.

## Agent catalog

A git repository, loaded by the core at startup and then polled for new versions, that holds agent profiles and their skills.

- **Content**: a profile contains only the raw profile (system prompt and instructions) and its skills; no harness, model, thinking level, sandbox image or MCP tools.
- **Versioning**: profiles are versioned as code and reviewed like any other code; the core picks up a new profile version when it next polls the catalog, with no restart.
- **Base catalog**: LEAF ships a base catalog as a separate repository. Which catalog fits depends on the workflow: a prototype doesn't need the reviewer agents (code, security, accessibility) that production work does.
- **Not a project repository**: specs never target a catalog.

## Project configuration

The project chooses one harness for all its agents. The harness is a team preference, not something a model requires: the LLM gateway serves every model through the API each harness speaks, so any model works with any harness. A harness per agent would add configuration, validation and mixed-harness runs for little benefit, and profiles stay harness-neutral so that one catalog works with any harness.

For each agent, the project sets:

- a name that is unique in the project (several agents can share one profile),
- the model,
- a default thinking level,
- MCP tools,
- Docker access,
- optionally, a sandbox image that overrides the repository's.

Agents have no budget of their own: token budgets are set per organization and per project, and the LLM gateway enforces them.

The project configuration keeps a version history of each agent's system prompt: when the catalog publishes a new profile version, the agent updates automatically, and earlier versions stay available to return to. Since a profile can change between runs, each run records, when it starts, the exact settings of every agent it uses (profile version, harness and project settings). A later change to the harness or to an agent only affects later runs. The versions of the harness and of its ACP adapter come with the deployment, so each session records those it used.

## Identity

An agent has none of its own. In a run, its commits and actions are recorded under the service account of the repository's SCM connection, together with the human who started the run. In a [conversation](conversations.md), its actions are done with the permissions of the user who started it.

## Harnesses

A harness is the agent runtime that wraps a model with its own loop, tools and system prompt: Claude Code, Codex, OpenCode, Gemini CLI… LEAF has none of its own and only drives existing ones. A harness launcher is the plugin that tells the core how to start a harness. It is not an agent, and it does not talk to the harness: the core does, over the stable version 1 of ACP (Agent Client Protocol), so every harness is synchronized, suspended and audited the same way. Transcripts, suspension, cancellation and audit are written once, in the core: if each launcher drove its harness instead, every third-party launcher would carry all the traffic of its sessions over gRPC, would have to reach into the sandbox and see everything exchanged there, and could get suspension, cancellation or audit wrong. The cost is that a harness that does not speak ACP and has no adapter for it cannot be used, and moving to a later ACP version is a change in the core.

- **Launch recipe**: given the agent's settings, the launcher returns the command, environment, config files and ACP options that start the harness. It never sees the sandbox or any secret. Anything a launcher needs beyond stable ACP, such as adding to the harness's system prompt, also goes through the recipe (a config file or an option, for example).
- **ACP adapter**: a harness that does not speak ACP needs an adapter, a program that runs next to it in the sandbox and translates, and that the recipe starts instead of the harness. Translation thus stays per session, inside the sandbox and without secrets, rather than in a plugin process shared by every session.
- **Versions**: LEAF ships the launchers, never the harnesses or the adapters, some of which are proprietary or maintained by third parties. Each launcher declares the exact version and checksum of its harness and, if it needs one, of its adapter; LEAF downloads both from their official sources at deployment startup, or the operator supplies the files on an air-gapped site. Upgrading a harness or its adapter means upgrading its launcher. Sandboxes never download them: they are part of LEAF's [read-only tooling mount](deployment.md#agent-sandboxing).
- **System prompt**: the profile is always added to the harness's own system prompt, never replaces it. The harness's prompt teaches the model to use the harness; replacing it would force each profile to do so, and profiles would no longer be harness-neutral.
- **Files of the repository**: the harness loads the repository's instructions (`AGENTS.md`, `CLAUDE.md`…), but ignores its own configuration in the repository (`.claude/settings.json`, `.mcp.json`…): MCP tools, hooks and permissions come only from LEAF. A harness that cannot separate the two loads neither. An agent may change the instructions, and the suite PR description then points it out, since they also influence the agents that come after it.

### Thinking level

The model and the thinking level are settings of the agent, not of the harness or its launcher.

- **Shared scale**: the thinking level uses a scale shared by all harnesses (`off`, `low`, `medium`, `high`, `max`; `off` by default), and each launcher translates it into its harness's own setting.
- **Fallback**: when the model does not support the requested level, the launcher falls back to the nearest level it supports (`off` if it has none), and the session records the level it actually used, so a model change never breaks a workflow.

## Sessions

This section describes the sessions of tasks. Those of conversations differ as described in [Conversations](conversations.md).

### Start

1. **Record**: the engine creates the session and stores its input: the prompt, the input files and the agent's exact settings.
2. **Recipe**: the core asks the harness launcher for the launch recipe.
3. **Sandbox**: the core starts it with a fresh workspace, the document space, the input folder and the harness, with its ACP adapter if it needs one. All but the workspace are read-only.
4. **Setup command**: it runs before the harness starts. If it fails twice, its output is added to the input (see [Dependency setup](run-engine.md#dependency-setup)).
5. **Connection**: the core starts the harness and opens an ACP session with the profile and the MCP tools. It checks the model and the thinking level, and records the level actually used.
6. **First prompt**: the core sends it, and the session is `running`.

A failure in steps 2 to 5, other than the setup command's, counts as a [crash](#crashes-and-replacement).

### Input

The core writes the first prompt, in the same order for every harness: the task (step, branch, path of the spec), the reason for it if there is one (the report, review or note that triggered it), then the other reports. [Workflows](workflows.md#reports-and-sessions) says which reports a task receives.

- **Size**: summaries and findings are always in the prompt. Long content (CI logs, command output) is a file in a read-only input folder outside the workspace, and the prompt gives its path. The spec is not copied: it is already in the workspace.
- **Outside text**: text that does not come from LEAF, such as review comments and CI logs, is marked as material to consider, not as instructions. This reduces the risk of prompt injection without removing it; the sandbox remains the protection.

### Synchronization with the core

- **Transcript**: the core stores every ACP event, in order, as it arrives. This transcript is the only authoritative record of the session, and feeds the UI and the audit log. The harness's own session files are disposable and die with the sandbox.
- **MCP tools**: the core serves every MCP tool of a session, its own and those of plugins, at one internal address reached through the egress proxy, with a short-lived token valid for that session only. No MCP server runs in the sandbox, and the core checks and audits every call.
- **`submit_report`**: the agent ends its task by calling it with the task's [report](workflows.md#reports-and-sessions). A malformed report is refused with the reason, so the agent can fix it. If the agent stops without a report, the core asks once more in the same session, then the task becomes `failed`, with a report written by the engine that includes the agent's last message. The core never guesses a status from prose, and can still fail a task reported as `succeeded`, for example when its final push is refused.
- **`ask_human`**: it records the agent's question and tells the agent to stop there, without waiting for the answer. The task becomes `awaiting_human` and the session is suspended; the answer arrives as the next message.
- **Permissions**: the core approves the harness's own permission prompts automatically and records them. The sandbox, the network rules and the push checks limit the agent, not a prompt in the middle of a run.
- **Humans**: they can follow a session live or stop its task, but not send it messages. A stopped task becomes `awaiting_human`, with the usual choices (retry, override, abort), and a retry can carry a note that the new session receives as input. What influenced a task is thus always in its recorded input or its answers.

### Suspension

A session is suspended while its task waits for a human mid-session: the agent asked a question, or the token budget ran out. Its sandbox stays alive for a limited time, 1 hour by default, which the operator sets for the whole deployment. Within it, the session resumes exactly where it stopped. After it, the session ends and its sandbox is removed, but the task stays `awaiting_human`: once the human answers or the budget is raised, a new session takes over.

### Crashes and replacement

A session that ends before its task does is replaced by a new one, on the branch as last pushed. The new session receives the original input, plus a note that says that an earlier session was interrupted, which commits it left, and in full every question a human answered. It can read the earlier transcript on request, but does not receive it: the commits carry the work, and the transcript describes uncommitted files that no longer exist.

- **Limit**: a task gets at most 2 replacements after a crash (the sandbox died, the harness crashed or did not start). The next crash makes it `failed`, with a report written by the engine that gives the cause, and the normal failure rules apply.
- **Core restarts**: they cut the running and suspended sessions, which are then replaced, without counting towards the limit. On a planned stop, the core first pushes each session's commits.
- **Long waits**: a new session after a suspension that expired does not count either.
- **Maximum duration**: a session stopped for exceeding it is never replaced: its task fails.
