# Agents

[← Architecture overview](../../ARCHITECTURE.md)

In a run, an **agent** always acts on a single repository; it can read the other repositories of the suite only through a read-only MCP tool. In a [conversation](conversations.md), it reads every repository of the project but changes none. It is a profile from an **agent catalog**, configured for one project.

## Agent catalog

A git repository, loaded by the core at startup and then polled for new versions, that holds agent profiles and their skills.

- **Content**: a profile contains only the raw profile (system prompt and instructions) and its skills; no harness, model, thinking level, sandbox image or MCP tools.
- **Versioning**: profiles are versioned as code and reviewed like any other code; the core picks up a new profile version when it next polls the catalog, with no restart.
- **Base catalog**: LEAF ships a base catalog as a separate repository. Which catalog fits depends on the workflow: a prototype doesn't need the reviewer agents (code, security, accessibility) that production work does.
- **Not a project repository**: specs never target a catalog.

## Project configuration

The project chooses one agent harness for all its agents. The harness is a team preference, not something a model requires: the LLM gateway serves every model through the API each harness speaks, so any model works with any harness. A harness per agent would add configuration, validation and mixed-harness runs for little benefit, and profiles stay harness-neutral so that one catalog works with any harness.

For each agent, the project sets:

- a name that is unique in the project (several agents can share one profile),
- the model,
- a default thinking level,
- MCP tools,
- Docker access,
- optionally, a sandbox image that overrides the repository's.

Agents have no budget of their own: token budgets are set per organization and per project, and the LLM gateway enforces them.

The project configuration keeps a version history of each agent's system prompt: when the catalog publishes a new profile version, the agent updates automatically, and earlier versions stay available to return to. Since a profile can change between runs, each run records, when it starts, the exact settings of every agent it uses (profile version, harness and project settings). A later change to the harness or to an agent only affects later runs, and a suspended session always resumes with the harness that started it.

## Identity

An agent has none of its own. In a run, its commits and actions are recorded under the service account of the repository's SCM connection, together with the human who started the run. In a [conversation](conversations.md), its actions are done with the permissions of the user who started it.

## Harnesses and thinking level

An agent harness drives a tool (Claude Code, Codex…) and is not an agent; the model and the thinking level are settings of the agent.

- **Shared scale**: the thinking level uses a scale shared by all harnesses (`off`, `low`, `medium`, `high`, `max`; `off` by default), and each harness translates it into its tool's own setting.
- **Fallback**: when the model does not support the requested level, the harness falls back to the nearest level it supports (`off` if it has none), and the session records the level it actually used, so a model change never breaks a workflow.
