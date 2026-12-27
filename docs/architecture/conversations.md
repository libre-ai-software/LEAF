# Conversations

[← Architecture overview](../../ARCHITECTURE.md)

A **conversation** is a free exchange that a user starts with any agent of a project, outside any run or task: to brainstorm a feature, explore the code or prepare a spec. It is executed by one session, and it never changes code.

- **Sandbox**: the same rules as a task's sandbox (quotas, network rules, read-only document space, no secrets). It holds a read-only workspace of every repository of the project, checked out at the head of the main branch, which the git service fetches first. Nothing is ever pushed from it. It starts from the agent's sandbox image if the agent overrides one, otherwise from a minimal LEAF base image with `git` and a shell, enough to read code; it does not run the repositories' toolchains, nor their setup commands. It never has Docker access, whatever the agent's setting.
- **LEAF actions**: the agent acts only through MCP tools that the core serves to conversations alone: create a draft spec, create or update a ticket, and write a document. A draft spec still goes through human validation, so no agent touches code before a human has validated its spec.
- **Authority**: actions are done with the permissions of the user who started the conversation, not the service account: RBAC applies to them and the audit log names the user. Draft specs and tickets are created straight away. A document write takes effect only once the user confirms it in the UI, since it is visible at once to every running session of the project.
- **Settings and cost**: the conversation uses the project's agent harness and the agent's project settings, and its token usage counts against the project's and organization's token budgets. Its audit entries, quotas and token usage are recorded on its session.
- **Lifecycle**: an idle conversation's session is suspended, with its sandbox kept alive, and ended after a maximum wait. Its transcript then follows the organization's retention setting.
