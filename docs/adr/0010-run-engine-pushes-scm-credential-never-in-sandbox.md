# ADR 0010 — The run engine pushes; the SCM credential never enters a sandbox

- Status: accepted
- Date: 2026-12-16
- Amends: `../../ARCHITECTURE.md` (agent sandboxing: "No direct push")

## Context

Agents must be able to commit their work, but LEAF is zero-trust toward them: they never hold the SCM credential (a PAT, an app installation token or an OAuth token). `../../ARCHITECTURE.md` said the agent "commits to a dedicated branch" without saying who sends those commits to the Repository. Two models were possible: let the Agent run `git push` through the egress proxy, which adds the credential on the fly, or let the core push on the Agent's behalf.

## Decision

- **Only the core holds the SCM credential**, in its vault. It never enters a sandbox, and no Agent ever sees it.
- **An Agent only commits, in its Workspace.** The sandbox has no network route to the SCM: no Network rule can open one.
- **The run engine pushes.** It takes the commits out of the Workspace through the sandbox's control channel, never through a git remote the Agent can see, and pushes them with the SCM credential. It always pushes to the branch it chose for the Task, never one named by the Agent.
- **Push points**: at the end of the Task, before a Session is suspended (`awaiting_human`, ADR 0002) so the human sees the work in progress, and at periodic checkpoints while there are new commits (every 10 minutes by default, configurable).
- **Checks before a Push.** The run engine refuses to push if:
  - the history is not a fast-forward of the last pushed commit (no rewriting, which also protects the Spec's first commit);
  - a commit changes the Spec's directory (`specs/<id>/`), which is frozen once validated (ADR 0009);
  - a commit changes CI configuration (`.github/workflows/`, `.gitlab-ci.yml`, …), unless the Agent is explicitly allowed to;
  - a commit is not authored by the service account.
- **On a refused Push**: at a checkpoint or before a suspension, the reason is sent back to the Agent, which fixes its history in the same Session; nothing is pushed until the history is valid. At the end of the Task, the Task fails and the Workflow's loop-back applies.
- **Authorship**: commits are authored by the service account, with trailers naming the Agent, the Session and the human who started the Run. They are **not signed**, since no key can enter the sandbox.
- Secret scanning of commits is not a Push check. It is an optional `system` Step provided by a module.

## Considered Options

- **The Agent runs `git push` through the egress proxy, which injects the credential.** Rejected: the sandbox would need a route to the SCM, and the proxy would have to parse git's protocol to keep the Agent on its own branch and Repository. One parsing mistake would let an Agent push to `main` or another Repository with the full credential.
- **The core re-signs commits before pushing.** Deferred: it changes commit hashes, so the Workspace must then be reset to the pushed history. It can be added later without changing this model.
- **The core recreates commits through the SCM's API, which signs them as the app.** Rejected: it differs for every `ScmProvider`, and not every SCM offers it.

## Consequences

- A crashed Session loses only the commits made since its last Push; the periodic checkpoints bound that loss.
- Agents cannot fetch or pull from the SCM. Everything they need is in the Workspace prepared by the run engine, and other Repositories are reachable only through the read-only MCP tool.
- Commits on Spec branches are unsigned. Repositories that require signed commits on every branch must exempt `spec/` and `suite/` branches until signing by the core exists.
