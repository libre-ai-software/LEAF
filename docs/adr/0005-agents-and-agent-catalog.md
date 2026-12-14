# ADR 0005 — Agents are Project-level configurations of profiles loaded from an Agent catalog

- Status: accepted
- Date: 2026-05-16
- Amends: `../../ARCHITECTURE.md` (Planner, Agent adapters)

## Context

"Agent" covered four different things: the tool (Claude Code…), the model, a configuration, and an identity. The Planner "chooses the agent for each task", so we needed to define which of these it chooses.

## Decision

- An **Agent** is a named configuration **scoped to a Project**. The Planner assigns Tasks to Agents.
- **Agent profiles** and their **Skills** are stored in an **Agent catalog**, a git repository loaded by the core on startup. A catalog profile contains **only** the raw profile (system prompt and instructions) and its associated Skills. Model, sandbox image, MCP tools and budgets are **not** in the catalog: each Project sets them for its Agents.
- Which catalog fits depends on the Workflow. For example, a prototyping Project doesn't need the reviewer Agents (code, security, accessibility) that production work requires. LEAF ships a **base Agent catalog** as a separate repository.
- A Project keeps a **version history** of each Agent's system prompt. When the catalog publishes a new profile version, the Project's Agent **updates automatically**, and earlier versions are kept so the Project can return to one if needed.
- An Agent has no identity of its own. Its commits and actions are recorded under the service account, together with the human who started the Run.
- The Agent adapter is the plug-in for a tool and is not an Agent. The model is a Project-level setting of the Agent.

## Consequences

- Agent profiles are versioned as code in the catalog and go through review like any other code.
- The Agent catalog is not a Project Repository: Specs never target it.
- Changing the catalog requires restarting the core. Hot reload is out of scope for now.
- Because updates are automatic, a profile change can change Agent behavior between Runs. Each Run must record the exact settings each Agent used (profile version + Project settings) when it starts.
- Still open: how a Project chooses its catalog, and what a Workflow is.
