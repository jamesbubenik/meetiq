# Prompt Design

## Philosophy

The prompts in `config/prompts.yml` are designed around three principles:

1. **Structural clarity**: Each prompt asks for a specific, well-typed JSON schema. This reduces hallucination and makes parsing deterministic.
2. **Exhaustive field definitions**: Every field in the schema is explicitly named with its expected type and possible values. This is especially important for constrained fields like `severity: LOW|MEDIUM|HIGH`.
3. **Transcript-first**: The transcript is passed verbatim rather than summarized before prompting. This prevents information loss during extraction.

## Prompt Templates

### Full Analysis Prompt

The main prompt (`analysis.full_analysis`) requests all extraction types in a single LLM call. This is more efficient than making separate calls for decisions, action items, risks, etc., because:

- A single large context window pass is faster than multiple smaller ones
- The LLM can resolve cross-references (e.g., an action item that mitigates a risk)
- Most local models perform better with fewer, larger prompts

Template variables:
- `{transcript}` — substituted with the full transcript text

### Per-Type Prompts

For future use or streaming extraction, individual prompts are defined for each extraction type:

- `action_items.prompt` — extracts owner/action/due_date triples
- `decisions.prompt` — extracts agreed outcomes
- `risks.prompt` — extracts risks with severity assessment
- `issues.prompt` — extracts blockers and current problems
- `health.prompt` — assesses overall operational health
- `summary.prompt` — generates executive summary

## MockLLM Extraction Logic

The `MockLLM` implements the same interface as the real LLM but uses rule-based logic instead of language model inference. Understanding how it works helps in evaluating what a real LLM should improve upon.

### Decision Extraction

Trigger words: `decided`, `agreed`, `approved`, `will proceed`, `confirmed`, `go/no-go`, `resolution`, `outcome`

Each line is scanned with regex patterns. When a trigger is found, the surrounding context is extracted. The extracted statement is cleaned by stripping speaker labels.

Example:
```
Sarah [PM]: The team decided to defer CSV export to v4.2.1.
→ Decision: "The team decided to defer CSV export to v4.2.1"
```

### Action Item Extraction

Patterns matched (in order of priority):

1. `[Name] will [action]` — most common meeting action pattern
2. `[Name] needs to [action]` — obligation pattern
3. `[Name] should [action]` — softer obligation
4. `Action: [text]` or `Action Item: [text]` — explicit labeling
5. `TODO: [owner]: [action]` — developer-style notes
6. `@mention [action]` — informal assignment
7. `Assigned to [name]: [action]` — formal assignment

Owner cleanup removes filler words (`the`, `a`, `we`, `they`, etc.) and replaces them with "Unknown".

Due date extraction looks for patterns: `by [weekday]`, `by end of [period]`, `due [date]`, `EOD`, `EOW`.

### Risk Extraction

Trigger words: `risk`, `concern`, `worried`, `might fail`, `could impact`, `potential issue`, `at risk`, `jeopardize`, `threaten`

Severity is assessed from the same line:
- HIGH: `critical`, `severe`, `major`, `block`, `fail`, `breach`, `miss`
- MEDIUM: `delay`, `slow`, `impact`, `concern`, `might`, `could`, `potential`
- LOW: default (no high/medium keywords)

Mitigation is extracted if the same line contains `mitigate`, `address this`, `workaround`, or `plan to`.

### Health Score Algorithm

```python
blocker_count = count("blocker", "blocked", "critical", "escalate")
risk_count = count("risk", "concern", "jeopardize", "threaten")
issue_count = count("issue", "problem", "failing", "broken", "defect")
positive_count = count("approved", "green", "on track", "complete", "done", "success")

score = (blocker_count * 2) + risk_count + issue_count - positive_count

if blocker_count >= 2 or score >= 8:  → RED
elif score >= 3 or risk_count >= 2 or issue_count >= 2:  → YELLOW
else:  → GREEN
```

## Improving Extraction Quality with a Real LLM

When using `LLM_MODE=openai_compatible`, the same prompts are sent to a language model. Quality improvements to expect:

- **Context-aware ownership**: LLMs can infer "John" from context even if the speaker label is "J."
- **Implicit decisions**: An LLM can recognize `"We'll go with option A"` as a decision without the word "decided"
- **Better date normalization**: Relative dates like "next Thursday" can be resolved against the meeting date
- **Follow-up inference**: LLMs can identify implied follow-ups from the meeting discussion

## Prompt Engineering Tips for Local Models

When using models like Mistral, Llama 3, or Phi-3 via LM Studio:

1. **Set temperature low (0.1)**: Meeting intelligence is a precision task, not a creative one
2. **Use a system prompt**: The system message establishes the analytical role
3. **Request JSON explicitly**: Include `"Respond only with valid JSON"` if the model tends to add preamble
4. **Cap max_tokens**: 2048 tokens is sufficient for most meeting analyses; higher values slow down inference
5. **Test with your specific model**: Smaller models (7B) may need more explicit field descriptions
