# Technical Contract — <EPIC NAME>

> STATUS: 🔓 DRAFT | 🔒 FROZEN — pick one honestly. Frozen means every amendment
> needs sign-off; if amendments land without it, this is a draft.
> Every change bumps the version and gets a row in the amendment log.

- **Epic / PRD:** <link, pinned version + commit>
- **Platform / architecture:** <iOS SwiftUI + @Observable | UIKit + MVVM + Combine | Swift Concurrency>
- **Version:** 1.0.0  ·  **Owner:** <name>  ·  **Status since:** <date>
- **Consumed by slices:** <Slice A>, <Slice B>, ...

> Cite sections by number (`§1.1`) from slices, steps and questions.

## §1 Shared Data Models

> Only fields EVERY listed slice needs now. Story-private fields do NOT go here.
> Encode rules in types (`enum` with `.unknown` / associated values) so the compiler enforces them.
> Fields the backend doesn't send yet: include them, mapped to an `.unknown`/safe value.

```swift
struct <Model>: Codable, Equatable, Sendable {
    let id: String
    // let field: Type   // note why shared
}
```

## §2 Shared Service / Repository Seam (signatures only — no implementation)

> Introduce a protocol only when 2+ conformers exist (e.g., real service + fake conformer for parallel slices/tests).

```swift
protocol <Feature>Servicing: Sendable {
    func fetch<Item>(id: String) async throws -> <Model>
}
```

## §3 Shared Statechart, ViewModel Outputs & Navigation

> Match the repository's existing ViewModel style (`@Observable` or `ObservableObject` + `@Published` state,
> one-time output via `PassthroughSubject` / event stream). Finite parts are `enum` values, never boolean flag pairs.
> **Statechart Rule (`/ios-design-state`):** Required for `>= 4` finite states, nested/parallel regions,
> async concurrency (debounce, polling, double-submit), or state surviving background kill / push-again.
> Otherwise write `Statechart: SKIPPED (<reason>)` and omit the diagram and table below.

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Loading: Refresh
    Loading --> Ready: LoadSuccess
    Loading --> Failed: LoadError
    Failed --> Loading: Refresh
    Ready --> Loading: Refresh
    Ready --> [*]
```

| State | Event / Intent | Guard | Next State | Effect / Event |
|---|---|---|---|---|
| `Idle` | `Refresh` | `—` | `Loading` | `fetchData()` |
| `Loading` | `Refresh` | `—` | `IGNORE` | `—` |
| `Loading` | `LoadSuccess` | `—` | `Ready` | `renderData()` |
| `Loading` | `LoadError` | `—` | `Failed` | `showError` |
| `Failed` | `Refresh` | `—` | `Loading` | `fetchData()` |
| `Ready` | `Refresh` | `—` | `Loading` | `fetchData()` |
| `Idle` | `LoadSuccess` | `—` | `DROP` | `—` |
| `Ready` | `Close` | `—` | `[*]` | `—` |

**Lifecycle Recovery:** `Pop and push again creates a fresh ViewModel at [Idle] and cancels in-flight Tasks/cancellables; background kill resets in-memory state to [Idle] without auto-resubmitting mutations.`

```swift
enum <Feature>Phase: Equatable {
    case idle
    case loading
    case ready([<Model>])
    case failed(String)
}

enum <Feature>Event: Equatable {
    case showError(String)
}
```

## Not shared (resists Contract creep — not a deferral list)

- <field/behavior a single slice wanted — kept inside that slice, not shared>

## Amendment log

| Version | Date | Change | Approved by |
|---------|------|--------|-------------|
| 1.0.0   | <date> | Initial | <team> |
