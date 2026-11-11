# Directive: Memory Maintenance

## Purpose
Maintain the health and usefulness of the Second Brain over time.

## When to Use
- Periodically (e.g., weekly, monthly)
- When the brain feels cluttered or hard to search
- After significant work that may have created duplicates or stale notes
- Before starting a large project to ensure clean context

## Inputs
- Time budget (e.g., "30 minutes", "2 hours")
- Focus area (optional): e.g., "decisions", "lessons", "INDEX.md"

## Steps

### 1. Backup (Optional but Recommended)
Create a git tag or backup copy if making significant changes:
```bash
cd ~/secondbrain && git tag pre-maintenance-$(date +%Y%m%d)
```

### 2. Check for Broken Wikilinks
Run the validation script:
```bash
~/secondbrain/execution/validate-wikilinks.sh
```
Fix any broken links by updating the note or removing the link if no longer relevant.

### 3. Detect Duplicate Content
Search for potential duplicates:
- **By filename**: `fd -t f . ~/secondbrain/brain --exec basename | sort | uniq -d`
- **By content (similar titles)**: `fd -t f . ~/secondbrain/brain -name "*.md" -exec basename {} \; | cut -d. -f1 | sort | uniq -d`
- **For exact duplicates**: Consider using `fdupes` if installed, or manual review for high-value areas.

### 4. Identify Stale Information
Find notes that haven't been updated in a long time (may still be valid, but review):
```bash
# Notes older than 1 year
find ~/secondbrain/brain -name "*.md" -mtime +365
# Notes older than 2 years
find ~/secondbrain/brain -name "*.md" -mtime +730
```
Review each: Is it still accurate? Should it be archived, updated, or marked as historical?

### 5. Check for Orphan Notes
Find notes that are not linked from anywhere else (excluding INDEX.md and context files):
```bash
# This is approximate; we can check for notes with zero incoming wikilinks
# For simplicity, we can note that orphan notes are less critical than duplicates.
# A more thorough check would require parsing all notes for links.
```
Alternatively, just review notes that seem disconnected.

### 6. Review and Update INDEX.md
- Ensure INDEX.md points to the most important and current notes.
- Remove entries for notes that are obsolete or moved.
- Add entries for new important topics.
- Keep it concise: INDEX.md should be a map, not a copy.

### 7. Resolve Contradictions
Search for conflicting information (e.g., two decisions that say opposite things):
- Look for notes with similar titles but different content.
- Check decisions and lessons for opposing advice.
- When found:
  a. Preserve both notes (do not delete).
  b. Add a note in each linking to the other and explaining the conflict.
  c. If one is superseded, mark it as such and link to the current one.

### 8. Archive Obsolete Information
For notes that are no longer relevant but you want to keep for history:
- Create an `archive/` directory if it doesn't exist.
- Move the note there: `mv brain/notes/old-note.md archive/`
- Optionally, leave a placeholder or link in the original location.
- Commit the move.

### 9. Update File Locations (if renaming)
If you rename a file for clarity:
- Use `git mv` to preserve history.
- Update any links to the old name (the validation script will help find broken links).

### 10. Final Verification
- Run `git status` to see changes.
- Run `./validation_links.sh` again to ensure no new broken links.
- Check that the brain still feels useful and organized.

## Quality Gates
- [ ] Broken wikilinks fixed or removed
- [ ] Duplicate notes addressed (merged, linked, or one archived)
- [ ] Stale notes reviewed and acted upon if needed
- [ ] INDEX.md updated to reflect current state
- [ ] Contradictions identified and preserved with explanation
- [ ] No important information lost without git history

## Expected Output
- Cleaner, more useful brain
- Git commit with maintenance changes
- Optional: archive/ directory with obsolete notes
- Updated INDEX.md

## Failure Handling
- If unsure about a note: err on the side of keeping it, but mark as `[stale]` or `[needs-review]`.
- If time runs out: document what you did, leave the rest for next session.
- If you accidentally delete something: recover via `git restore`.

## Related
- [[directives/debugging.md]]
- [[directives/memory_writing.md]]
- `execution/clean-vault.sh`
- `execution/ci-validate.sh`