# The core talks to agent tools over ACP, and harnesses only return a launch recipe

LEAF drives agent tools it does not write (Claude Code, OpenCode, Codex…), through `AgentHarness` plugins. The core itself is the client of the tool, over the stable version 1 of ACP (Agent Client Protocol), and a harness plugin only returns how to start and configure the tool. Transcripts, suspension, cancellation and audit are therefore written once, in the core, and behave the same for every tool.

## Considered Options

- **The plugin drives the tool** and translates it into events defined by LEAF: it would work with any protocol, but every third-party harness would carry all the traffic of its sessions over gRPC, and each could get suspension, cancellation or audit wrong.

## Consequences

- `AgentHarness` is tied to ACP: a tool that does not speak ACP and has no adapter for it cannot be used, and moving to a later ACP version is a change in the core.
- What a harness needs beyond stable ACP, such as adding to the tool's system prompt, goes through the recipe (a config file or an option, for example).
