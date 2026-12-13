# <System or module name>

> Architecture level only: why, and how the parts fit. The code owns how each part works.
> Delete a section that does not apply; cut any sentence that restates the code.

## Context

<What this is for, and the users, services and files it talks to. One paragraph.>

## Components

| Component | Responsibility (one line)             |
|-----------|---------------------------------------|
| `<name>`  | <the one thing it is responsible for> |

## Data flow

```mermaid
graph TD
    A[Source] --> B[Validate]
    B --> C[Core process]
    C --> D[Result]
```

## Key decisions

- **Decision:** <what was chosen>. **Why:** <the reason>. **Trade-off:** <what it costs>.
