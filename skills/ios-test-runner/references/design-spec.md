# Design Spec Reference — Figma Geometry & Color Verification (`pt`)

Load this reference when authoring a visual design spec for `device.py check`. The spec reduces a Figma frame to exact point (`pt`) measurements and hex fills so verification requires zero full-screen vision tokens.

## Format — `<work>/.maestro/<RUN>/design/<screen>.tsv` (Tab-Separated)

```tsv
# Figma <fileKey> node <id> — PRD §<n>        ← header: exact provenance of every value
# id                        prop                             expected    note
checkout_confirm_button     h                                48
checkout_confirm_button     w                                328
checkout_confirm_button     inset_left:root                  16
checkout_summary_label      gap_below:checkout_confirm_button 24
checkout_confirm_button     fill                             #1A73E8
checkout_confirm_button     fill@0.05,0.5                    #1A73E8     sample left edge, clear of title text
checkout_title_label        text                             Checkout
```

| Property | Meaning (`pt`) |
|---|---|
| `w`, `h` | Element width / height in iOS points (`pt`) |
| `gap_below:<id>` | Vertical distance from this node's bottom to `<id>`'s top |
| `gap_right:<id>` | Horizontal distance from this node's right to `<id>`'s left |
| `inset_left:<id>`, `inset_top:<id>` | Distance from container `<id>`'s left/top edge to this node's left/top edge |
| `fill[@fx,fy]` | Hex color sampled at fractional coordinates `(fx, fy)` of the node (move away from centered text/icons) |
| `text` | Exact string rendered on the node or its direct children |

## Guidelines

1. **Check `FIGMA-CACHE.md` and `PLAN.md §1` first:** Pull `get_design_context` only for the target frame node on a cache miss, and check `PLAN.md §1` for stale-frame warnings.
2. **Skip `visible: false` Figma layers:** Hidden Figma layers must never be emitted as spec rows.
3. **Measure, never guess:** Every number must trace to a Figma token/layout property; omit unspecified auto-layout gaps rather than estimating.
4. **Static copy only:** Assert static localized labels, never Figma placeholder names (e.g., `"John Appleseed"`).
5. **Unidentified nodes:** Decorative views without an `accessibilityIdentifier` cannot be queried — list them under `# unmeasurable:` in the header and propose `.accessibilityIdentifier(...)` tags if verification requires them.
