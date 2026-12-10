These are defaults. Apply them to the designs and code a task adds or changes unless the repo's CLAUDE.md or AGENTS.md says otherwise. Don't refactor untouched code to meet them.

Simplicity (designs and code):

- Add only what the task needs: a design adds only what the user's goal and the existing invariants require, and code adds only what the design asks for. Reuse an existing mechanism before adding state, a helper, a parameter, a dependency or a fallback.
- A new check, validation or fallback must name the requirement or invariant it protects, a failure that can actually happen, and why existing checks miss it. Without all three it is optional hardening: list it as a follow-up instead of building it.
- Don't add production abstractions only to make code testable.
- Fewer lines or passing tests don't show a simplification is equivalent. Say which guarantees it keeps and which it drops.
- Reviewers label each finding required or optional. Required: something the user's goal, the repo rules, an existing invariant or (for code) the design needs is missing or broken, with a failure that can actually happen; or something was added that none of them needs; or code the task adds or changes breaks these standards; or a comment, doc or test that the task adds or changes, or that the change leaves stale, is stale or would pass if the code were wrong. Optional: everything else, including hardening nothing requires. Required findings are fixed in this task; optional ones become follow-ups.

Style (code):

1. Modular functions: keep each function under 100 lines where feasible. A longer one is fine only when it does one single task that reads best in one place; otherwise break it into smaller, well-named helpers.
2. Enums, not bare strings: when a string stands for one of a fixed set of values (a state, mode, kind, command, event type), define an enum and use its members instead of string literals (Python `enum.StrEnum` on 3.11+, else `class X(str, Enum)`; Swift `enum`; C++ `enum class`). Free text such as messages, names, user input and paths stays a string.
3. No magic numbers: give every meaningful literal number a named constant (UPPER_SNAKE_CASE at module level in Python), with its unit in the name or a comment, e.g. `MIN_REQUEST_GAP_S = 1.5`. Plain 0, 1 and -1 for indexing, counting or sign are fine.
4. Python: use a `@dataclass` (`frozen=True` when it shouldn't change) or a Pydantic `BaseModel` (when it needs validation or JSON (de)serialization, e.g. at an API boundary) for data, not a dict. Dicts are only for true mappings with arbitrary keys; convert raw JSON to the model at the edge.
5. Python: a constant that represents a group of objects (allowed values, valid extensions, enum members that share a behaviour) is a `frozenset`, not a list, tuple or set.
