# Directive: Research

## Purpose
Systematically research a new library, technology, or approach to make an informed decision.

## When to Use
- Evaluating a new dependency
- Choosing between alternatives
- Learning a new tool for a specific task
- Investigating a technical problem

## Inputs
- Research question or decision to make
- Time budget (e.g., "30 minutes", "2 hours")
- Acceptance criteria (what would make you stop)

## Steps

### 1. Define the Question (5%)
Write the exact question. Example:
> "Should we use SQLite or Redis for the local agent memory cache?"

### 2. Set Constraints (5%)
- Time limit
- Must-have requirements (performance, license, maintenance, etc.)
- Deal-breakers

### 3. Initial Survey (20%)
- Search second brain for prior research: `sb search "<query>" --type reference`
- Check `context/tech-stack.md` for existing preferences
- Quick web search for recent engineering comparisons

### 4. Deep Dive on Top 2-3 Candidates (50%)
For each candidate:
- Read official docs (architecture, limits, gotchas)
- Check GitHub: stars, recent commits, open issues, release frequency
- Search for "[candidate] production issues" or "[candidate] vs [other]"
- Run a minimal spike if feasible (5-10 min max)

### 5. Compare (15%)
Create a comparison table:

| Criterion | SQLite | Redis |
|-----------|--------|-------|
| Latency (local) | ~0.1ms | ~0.5ms (network) |
| Persistence | Built-in | Optional |
| Concurrency | Limited (WAL helps) | Excellent |
| Dependencies | None | Server required |
| License | Public domain | BSD-3 |

### 6. Document Decision (5%)
Create `brain/decisions/YYYY-MM-DD-slug.md` with:
- Decision
- Reasoning
- Alternatives considered
- Consequences
- Links to references

### 7. Update Index (Optional)
Add entry to `INDEX.md` if broadly relevant.

## Quality Gates
- [ ] Question is specific and answerable
- [ ] At least 2 alternatives evaluated
- [ ] Trade-offs documented with specifics (not "better")
- [ ] Decision file created with dated filename
- [ ] Sources cited in references/

## Expected Output
- A decision file in `brain/decisions/`
- Reference files in `brain/references/` for each candidate
- Updated `INDEX.md` if applicable

## Failure Handling
- If time expires: document what you learned, pick best current option, note as hypothesis
- If no clear winner: document why, set a revisit date
- If spike fails: note the failure as a lesson

## Related
- [[directives/memory_writing.md]]
- [[brain/references/example-reference-doc.md]]
- [[skills/example-workflow.md]]