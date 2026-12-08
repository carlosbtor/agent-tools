# Architecture diagrams

Write Mermaid code blocks in the description. GitLab renders them, so they need no upload.

## Layout

```markdown
### Architecture: <what changes>

<One plain sentence: what the reviewer must notice.>

🟩 added · 🟥 removed (only in Before) · 🟨 changed

**Before**

(Mermaid block)

**After**

(Mermaid block)
```

- Before above After. Mermaid does not render inside a table.
- Same node IDs and labels on both sides.
- A new flow with no "before": draw only After, all marked as added.
- Draw only the affected part, about 12 nodes at most. One pair per affected flow.

## Pick the diagram

| The change is about…                                              | Diagram           |
| ----------------------------------------------------------------- | ----------------- |
| A decision or routing (navigation, splash destinations, modality) | `flowchart TD`    |
| The order of calls (ViewModel → use case → repository → gRPC/NFC)  | `sequenceDiagram` |
| Module structure, Koin wiring, `expect`/`actual`, source sets      | `flowchart LR`    |

## Colors

Flowcharts — declare only the classes you use, color edges with `linkStyle <index>` (edges count from 0 in written order):

```text
classDef added fill:#dafbe1,stroke:#1a7f37,color:#0f3d1e
classDef removed fill:#ffebe9,stroke:#cf222e,stroke-dasharray:5 5,color:#82071e
classDef changed fill:#fff8c5,stroke:#9a6700,color:#4d2d00
linkStyle 0 stroke:#1a7f37,stroke-width:2px
```

Sequence diagrams — wrap messages in `rect rgb(218, 251, 225)` (added), `rect rgb(255, 235, 233)` (removed, Before only), `rect rgb(255, 248, 197)` (changed).

## Example: `flowchart LR`

The widget no longer reads the card from the ViewModel. A shared mapper builds `WidgetCardData`, and an Android `WidgetUpdater` pushes it to the widget store.

**Before**

```mermaid
flowchart LR
  VM[AppViewModel] --> W[BarikWidgets]
  W --> L[widget_barik_large.xml]
  classDef removed fill:#ffebe9,stroke:#cf222e,stroke-dasharray:5 5,color:#82071e
  class L removed
  linkStyle 1 stroke:#cf222e,stroke-width:2px,stroke-dasharray:5 5
```

**After**

```mermaid
flowchart LR
  VM[AppViewModel] --> MP[WidgetCardDataMapper]
  MP --> UP["WidgetUpdater (androidMain)"]
  UP --> ST[BarikWidgetStore]
  ST --> W[BarikWidgets]
  classDef added fill:#dafbe1,stroke:#1a7f37,color:#0f3d1e
  class MP,UP,ST added
  linkStyle 0,1,2,3 stroke:#1a7f37,stroke-width:2px
```

## Check

- Quote labels with parentheses, slashes or colons: `UP["WidgetUpdater (androidMain)"]`.
- If `npx` is available, render before you publish: `npx -y @mermaid-js/mermaid-cli -i d.mmd -o "$TMPDIR/mr/d.svg"`. A syntax error stops the command.
- After you create or update the MR, open it and check that each diagram renders.
