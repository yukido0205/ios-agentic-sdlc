# Unblocked Development Playbook (Missing Figma / Missing Backend)

When developing mobile features, Figma designs and Backend APIs are often incomplete or delayed.
**Mobile must NEVER halt or get blocked.** Use this playbook to adapt the workflow based on available inputs.

---

## Input Maturity Tiers

| Tier | Available Inputs | Strategy | Primary Focus |
|---|---|---|---|
| **Tier 1** | PRD / Brief only (No Figma, No BE) | **Domain-First & Wireframe State** | Business rules as testable functions, ViewModel outputs, fake Service/Repository, functional skeleton. |
| **Tier 2** | PRD + Figma (No BE) | **Client-Driven API Proposal** | Derive payload from UI, propose DTO schema to BE, mock locally to unblock. |
| **Tier 3** | PRD + Figma + BE Docs | **Full Triad Reconciliation** | Standard 3-way reconciliation, Discrepancy Index, Anomaly Triangle. |

---

## Tier 1 Playbook: PRD Only (No Figma, No Backend)

When neither Design nor Backend is ready:

### 1. Executive Summary
Start the analysis with:
```markdown
[Tier]: Tier 1 (Domain-First — PRD baseline, Design & BE pending)
[Red Flags]: None (PRD baseline accepted).
[Missing Data]: BE API & Figma design pending.
[Strategy]: Mobile drafts Local Mock Contract + ViewState Skeleton. Progress is 100% unblocked.
```

### 2. Rules & State First (repo MVVM, no new layers)
- Put PRD business rules in pure `static` functions or small value types the ViewModel calls, so Swift Testing can drive them without UI.
- Model screen state as ViewModel `@Published private(set)` properties and one-time actions as `PassthroughSubject<_, Never>` (Combine); finite states as an `enum`:
  - `.loading`
  - `.content(<Model>)`
  - `.empty`
  - `.failure(message: String)`
- Do not add UseCase / Repository layers the codebase doesn't have.

### 3. Functional Wireframe Skeleton (No Pixel Pushing)
- Make a functional skeleton UI with existing components and named color assets.
- Wire all user actions to the ViewModel.
- **Do not guess visual styling.** Figma fidelity (exact node values) comes once designs land.

### 4. Fake Service / Repository
- A protocol over the feature's Service/Repository (real + fake = 2 conformers, so the protocol earns its place), injected through the ViewModel's `init` default argument.
- The fake returns `Codable` / domain models built from deterministic fixtures, with an optional simulated latency (`Task.sleep(for: .milliseconds(300))`) and an error toggle.
- Never wait for a live backend.

### 5. Artifact Handling
- In `PLAN.md §1 (Sources)`:
  - `Figma`: `[Pending — Wireframe Skeleton]`
  - `API docs`: `[Pending — Local Mock]`
  - Skip the 3-way Discrepancy Index (focus only on PRD ambiguities).
- In `PLAN.md §2 (Questions & Assumptions)`:
  - **NEVER** ask "Where is Figma?" or "Where is the API?".
  - Record one unblocking assumption:
    > *"Assumption in force: Mobile proceeds with Domain-First architecture, functional ViewState skeleton, and local mock repository. UI skinning and remote API integration deferred to Phase 2."*

---

## Tier 2 Playbook: PRD + Figma (No Backend)

When Figma designs exist but Backend has no API:

### 1. Derive Data Payload from UI (Contract-First)
- Inspect Figma UI elements to identify all necessary data fields:
  - Form inputs → Request DTO.
  - Displayed lists, statuses, cards → Response DTO.
  - Pagination, search, filter keys → Query parameters.
- Define clean DTO structures under `data/dto/`.

### 2. Client-Driven API Proposal
- Propose the minimal JSON schema that satisfies UI requirements.
- Send a copy-pasteable Slack snippet to Backend (see template below).
- Adopt this schema immediately in a `MockRemoteDataSource`.

### 3. Artifact Handling
- In `PLAN.md §1 (Sources)`:
  - `API docs`: `[Pending — Proposed by Mobile]`
- In `PLAN.md §2 (Questions & Assumptions)`:
  - Record the proposed contract as an unblocking assumption with a deadline liability shift:

> 💬 **Copy & Paste to Slack/Teams (Proposed API Contract for BE):**
> 
> `@BE: For [<Feature Name>], Mobile has drafted a proposed API schema based on UI requirements:
> - **Endpoint:** `<POST/GET /api/vX/path>`
> - **Proposed Payload:**
> ```json
> {
>   "id": "string",
>   "status": "ACTIVE | PENDING | EXPIRED",
>   "items": [{ "name": "string", "quantity": 1 }]
> }
> ```
> *(Client is currently unblocked and developing against a local mock matching this schema. Please review by [Deadline: e.g. 5:00 PM tomorrow] if any fields need adjustment).*`

---

## Iron Rules for Incomplete Sources

1. **Never block development:** Missing specs must trigger an immediate mock/skeleton assumption.
2. **Never ask rhetorical questions:** Do not ask PM/Design "When will Figma be ready?" or BE "When will the API be deployed?". Ask only concrete architectural decisions or propose schemas.
3. **Thin seams keep the swap small:** When live API and final Figma arrive, only the network/DTO mapping implementation and the SwiftUI/UIKit view styling need updating — the rule functions and ViewModel state transitions stay untouched.
