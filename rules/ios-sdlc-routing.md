---
name: ios-sdlc-routing
description: Route iOS SDLC workflows to ios-* skills and subagents in Xcode/Swift repositories when global Android skills are also present.
trigger: always_on
---

# iOS SDLC Skill Routing

Inside an iOS / Swift repository (`.xcodeproj`, `.xcworkspace`, or iOS `Package.swift`), prefer the `ios-*` SDLC skills (`ios-plan-feature`, `ios-plan-slicing`, `ios-design-state`, `ios-guard-blast`, `ios-test-hunter`, `ios-test-author`, `ios-test-runner`, `ios-flow-bug`, `ios-flow-task`, `ios-flow-queue`, `ios-watch-jira`, `ios-watch-mr`, `ios-ship-mr`) and `ios-*` subagents (`ios-code-reviewer`, `ios-qc-tester`).

Do not invoke Android-specific skills (`plan-feature`, `plan-slicing`, `code-domain`, `flow-bug`, `flow-task`, `flow-queue`, `watch-jira`, `watch-mr`, `test-author`, `test-runner`, etc.) or Android subagents (`code-reviewer`, `qc-tester`) on iOS targets, as they assume Kotlin, Gradle, and `adb`.
