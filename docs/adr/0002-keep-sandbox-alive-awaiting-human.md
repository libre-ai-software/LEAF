# ADR 0002 — Sandboxes stay alive while a Task awaits a human decision

- Status: accepted
- Date: 2026-05-16

## Context

A Task can block on a human decision (`awaiting_human`). We could either end the Session and later restart a new one from the branch and the conversation transcript, or keep the sandbox running and resume the same Session.

## Decision

The sandbox stays alive while its Task is `awaiting_human`. The Session is suspended, not ended, and resumes exactly where it stopped: same process, agent state, working copy and uncommitted files.

## Consequences

- Idle sandboxes hold CPU, memory and, on Kubernetes, a pod for as long as a human takes to answer. We need a maximum wait, after which the Session is ended. The wait time should also count toward the quotas differently from active time.
- If a node or worker crashes, a suspended Session is lost. Recovery falls back to starting a new Session from the branch and transcript, so that path is still needed.
- The run engine's durable execution must track suspended Sessions and route the human's answer back to the right live sandbox.
- Pre-warmed pools and autoscaling must account for sandboxes that are long-lived but idle.
- The audit log records the suspend, the human decision, its author, and the resume.
