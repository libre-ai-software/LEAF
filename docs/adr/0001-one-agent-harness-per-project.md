# One Agent harness per Project

A Project chooses one Agent harness (Claude Code, Codex, OpenCode, …) for all its Agents, instead of one per Agent. The choice of harness is usually a team preference, not something a Model requires: the LLM gateway serves every Model through the API each harness speaks, so any Model works with any harness. Choosing a harness per Agent would add configuration, validation and support for mixed-harness Runs, for little benefit.

## Considered Options

- **Per Agent**: lets reviewers and implementers use different tools, but costs more than it brings.
- **Per Agent profile**: rejected because profiles must stay harness-neutral, so one catalog works with any harness.
