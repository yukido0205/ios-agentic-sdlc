# Statechart — <Feature / Ticket Name>

> **Skip Check:** Required because `<e.g. >= 4 states / async concurrency / process death invariant>`.
> *(If trivial CRUD or Fast-track bugfix, replace this entire section with `Statechart: SKIPPED (<reason>)`.)*

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Editing: Start
    Editing --> Submitting: Submit [isValid]
    Submitting --> Submitted: ApiSuccess
    Submitting --> Error: ApiFailure
    Error --> Submitting: Retry
    Error --> Editing: Cancel
    Submitted --> [*]
```

| State | Event / Intent | Guard | Next State | Effect / Event |
|---|---|---|---|---|
| `Idle` | `Start` | `—` | `Editing` | `loadInitialDraft()` |
| `Editing` | `Submit` | `isValid` | `Submitting` | `submitRequest()` |
| `Editing` | `Submit` | `!isValid` | `IGNORE` | `ShowValidationError` |
| `Submitting` | `Submit` | `—` | `IGNORE` | `—` |
| `Submitting` | `ApiSuccess` | `—` | `Submitted` | `NavigateToSuccess` |
| `Submitting` | `ApiFailure` | `—` | `Error` | `ShowRetryToast` |
| `Error` | `Retry` | `—` | `Submitting` | `submitRequest()` |
| `Error` | `Cancel` | `—` | `Editing` | `clearError()` |
| `Idle` | `ApiSuccess` | `—` | `DROP` | `—` |
| `Submitted` | `Done` | `—` | `[*]` | `—` |

**Lifecycle Recovery:** `App kill in background: in-memory state is lost, so the draft comes back from UserDefaults (if the PRD keeps drafts) and [Submitting] reopens as [Editing] without auto-resubmitting. Background -> foreground keeps the current state.`
