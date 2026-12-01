# Mapping Step and Mapping Agent

The Mapping Step decides the Plan: it takes an Onboarding Session and a `MappingContext` and returns a `MappingPlan`. Its default implementation is the Mapping Agent, the only stage that calls an LLM. With read-only exploration tools, the agent gives one decision per field (`AgentAnswer`), which deterministic code then turns into a `MappingPlan`. Tests replace it with a stand-in that returns a fixed Plan; the rest of the flow stays the same.

```mermaid
sequenceDiagram
    participant Caller
    participant Agent as Mapping Agent
    participant Tools as Exploration tools
    Caller->>Agent: system prompt + MappingContext (JSON) + injected model
    loop as needed
        Agent->>Tools: run_sql / get_column_values / probe_field / compare_columns
        Tools-->>Agent: small, truncated results
    end
    Agent-->>Caller: AgentAnswer (structured output)
    Caller->>Caller: deterministic conversion -> MappingPlan
```

## Dependency injection

- The caller passes in the model; the agent hard-codes no model ID and no cloud provider. Tests can inject a fake model.
- The tools are methods of the Onboarding Session, which holds the Field Def Enum, Raw Table, Workspace, and `RankingConfig`. Each tool is wrapped with the Strands Agents tool decorator, and once the Session is created its bound methods are handed to the agent. Resources are not put in agent state, and the Agent class is not subclassed.
- Strands Agents' structured output makes the agent return an `AgentAnswer`, with a limit on turns. If the agent runs out of turns without answering, or the model's output exceeds its token limit, an `other` issue is created and the result stops at needs_review; nothing is raised.
- An agent factory takes the Session, the model, and keyword arguments `AgentConfig`, `ValidationConfig`, and extra tools. The Field Def Enum comes from the Session and is not passed again. Extra tools (Strands tools) are appended after the Session's tools and appear in the prompt's tool list automatically; they are how a business plugs in checks of its own.

## Tools

All read-only. The agent has no tool that writes data and no tool to submit the Plan: its final answer is the `AgentAnswer`.

| Tool | What it does | Returns |
| --- | --- | --- |
| `run_sql(query, limit)` | Read-only query on the `raw` table. `limit` defaults to 50, at most 200 | `SqlResult` |
| `get_column_values(column, field_name, only_failed, limit)` | More raw values of a column, with row numbers; with `field_name` and `only_failed`, only the values that field's parser rejects. `limit` defaults to 30, at most 100 | List of values, total count, whether truncated |
| `probe_field(column, field_name)` | Recompute the evidence of any (x, y), including pairs that were filtered out | `CandidateEvidence` |
| `compare_columns(column_a, column_b, field_name)` | Parse two columns with the field's parser and compare them row by row (the `ColumnComparison` of `05`): for ordered types, count rows where a is less than, equal to, or greater than b; for other types, equal or different. 3 examples per outcome | `ColumnComparison` |

Tool results are small, structured, and truncated on purpose. Invalid arguments (a column that does not exist, and so on) return an error message instead of raising.

## Prompts

The system prompt and the user message are both Jinja2 templates (Markdown files) shipped with the framework, and a caller can swap in templates of its own. They are files rather than Python strings because they change with variables, and Markdown files are easier to read and edit.

**The system prompt** contains, in order:

- The task.
- `What you receive`: **generated from the `MappingContext` model**. The class docstring becomes the opening paragraph (including how to read the two blocks of data against each other), each field's `description` becomes a nested list item, recursing into nested models. To change the explanation, change the model.
- `Tools`: generated from the tools actually given to the agent (name + first paragraph of the docstring), so injected extra tools appear too.
- `How to decide`: names are priors, values confirm; the column reuse rule; any claim about how two columns relate must cite the counts from `compare_columns`; when unsure, write an issue; never invent; a few values failing to parse is normal, the field's failure policies deal with them, so map as usual and raise no issue.
- `Facts about how fields relate` (only when there are any): business facts across fields.
- `Confidence`: confidence bands defined by the review threshold.
- `Your answer`: how to fill in the `AgentAnswer`.
- `Additional instructions` (only when there are any).
- `Target fields`: each field's `render_for_agent()`, plus its review threshold when the field overrides it.

**Template variables** come from three places, so that the prompt and the deterministic code state the same rules:

| Variable | Source | Effect |
| --- | --- | --- |
| `allow_column_reuse` | `ValidationConfig` | Rule 2: a column may be used once, or by several fields. Plan validation checks against the same switch |
| `review_threshold` | `ValidationConfig` | The confidence bands; plan validation turns low-confidence mappings into issues by the same threshold |
| `max_candidates` | `RankingConfig` | Tells the agent how long the shortlist can be |
| `cross_field_notes` | `AgentConfig` | Facts across fields, such as "order_date is never later than ship date". They go here, not in one field's `description` |
| `extra_instructions` | `AgentConfig` | Anything else the agent must follow |
| `tools` | The tools the factory receives | The tool list |
| `specs` | Field Def Enum | The target field descriptions |

```python
class AgentConfig(BaseModel):
    max_turns: int = 30
    cross_field_notes: list[str] = []
    extra_instructions: list[str] = []
    system_prompt_template: Path | None = None   # None uses the default template
    user_prompt_template: Path | None = None
```

**The user message** holds only the Mapping Context JSON and a one-sentence request. Field descriptions appear once, in the system prompt, and are not repeated in the JSON.

A new business only needs a Field Def Enum and, when necessary, an Onboarding Config. The templates do not change.

## Output models

The agent's output is flat: one decision per field, rather than two nested lists of "mappings + issues". `09-decisions.md` explains why.

```python
class FieldDecision(BaseModel):
    field_name: str
    source_column: str | None = None   # the exact source column name, or None
    confidence: float                  # 0 to 1
    rationale: str                     # the evidence; for an issue, the reason written for people
    issue_kind: T.Literal["none", "no_candidate", "ambiguous", "bad_values", "duplicate_identifier", "other"] = "none"
    issue_candidates: list[str] = []   # source columns the issue involves
    suggestion: str = ""               # for an issue, what the data provider should change

class AgentAnswer(BaseModel):
    decisions: list[FieldDecision]     # exactly one per field
```

Both list fields treat a null as an empty list (some models send null). The values of `issue_kind` are those of `MappingIssue.kind` minus `invalid_plan` (which only plan validation produces), plus `none`; a test keeps the two definitions in sync.

`AgentAnswer` is turned into a `MappingPlan` deterministically:

- `issue_kind == "none"` -> `ColumnMapping`.
- Optional field + `source_column` is None + `no_candidate` -> also a `ColumnMapping` meaning "no matching column", since an optional field is allowed to have no column.
- Everything else -> `MappingIssue`, with `rationale` as the message.

```python
class ColumnMapping(BaseModel):
    field_name: str
    source_column: str | None      # None means an optional field has no column
    confidence: float              # 0 to 1
    rationale: str

class MappingIssue(BaseModel):
    field_name: str | None         # None for an issue across fields, such as one column used by two fields
    kind: T.Literal["no_candidate", "ambiguous", "bad_values", "duplicate_identifier", "invalid_plan", "other"]
    candidates: list[str]          # source columns involved
    message: str                   # why a person must decide
    suggestion: str                # what the data provider should change
    evidence: IssueEvidence | None # evidence attached by code, see 07

class MappingPlan(BaseModel):
    mappings: list[ColumnMapping]
    issues: list[MappingIssue]

    @property
    def is_resolved(self) -> bool: ...   # no issues
```

A field can have both a mapping and an issue (for example, when plan validation overrules the agent's choice): the issue wins, and the mapping stays so a person can see which column the agent leaned toward.

## Run statistics

The cost of the agent run is recorded separately, not in the Mapping Plan. The Plan is about the data and can be reused and audited; the run cost belongs to this one run only.

```python
class AgentRun(BaseModel):
    model_id: str | None
    stop_reason: str           # end_turn, tool_use, limit_turns, max_tokens, and so on
    turns: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    seconds: float
    tools: list[ToolUsage]     # per tool: name, calls, errors, seconds
    error: str | None          # why there is no answer, when there is none

class MappingOutcome(BaseModel):   # what a Mapping Step returns
    plan: MappingPlan
    agent_run: AgentRun | None     # None for a stand-in Mapping Step with no agent
```

The numbers come from Strands' event loop metrics. A Mapping Step may also return just a `MappingPlan`; the entry point attaches `agent_run` to the `OnboardingResult`. Measured costs are in `09-decisions.md`.
