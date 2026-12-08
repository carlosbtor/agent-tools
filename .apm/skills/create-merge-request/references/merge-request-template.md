## 🎯 Why

<!-- The problem or goal in 1–3 plain sentences. Link the issue or ticket. -->

## 🛠️ What changes

<!-- 2–5 bullets a reviewer must know. Say which platforms change (common / Android / iOS). Do not paste the commit list. -->

-

## 📸 Evidence

<!--
One line first: where each side comes from (base commit, branch, build variant, device/OS, account type, start state).
Then the main change, then scenarios and variants. Each block: a ### heading and one sentence that tells what to look at.
- UI: Android and iOS, before and after, same device, same state, same crop. Set {width=280} on phone screenshots.
- Flow: a recording < 60 s or a step strip of screenshots.
- Behavior without UI: same input on each side, output in code blocks.
- Architecture: Before and After Mermaid diagrams, one above the other.
No customer personal data in any capture.
Delete this section if nobody can observe the change outside the tests and the architecture does not change.
-->

|             | Before | After |
| ----------- | ------ | ----- |
| **Android** |        |       |
| **iOS**     |        |       |

## ✅ How I verified it

<!-- Commands that you ran and their result, manual checks on devices, and what you did NOT check. -->

-

## 🧩 Complexity

**Level:** low / medium / high · 

## 🚀 Release notes

<!--
Only if something outside the code is needed. Delete this section otherwise.
Remote Config key, Room migration, version bump, Localise.biz strings, new permission, iOS proto regeneration, backend dependency.
One numbered checkbox per step, in order, with when, where and the exact value.
-->

1. [ ] **Before merging:** 
2. [ ] **Before release:** 

## ↩️ Rollback

<!--
- Code only: "Revert this merge request."
- Remote Config: the key and the value that turns the change off.
- Room migration: a revert needs a new forward migration; say what local data is lost.
- Store builds already shipped cannot be recalled: a fix needs a new release.
-->

-
