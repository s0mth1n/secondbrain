# Preserve ordinary note mode during frontmatter insertion

Actual baseline: a note with mode0640 becomes0600 after successful insertion because the replacement inherits mktemp's mode. This can remove intended group read access; executable permission bits are also lost. Synthetic assessment retained, no live vault touched.

Copy the source mode onto the completed stage with chmod --reference before the final mv. A failed mode copy returns2 with a diagnostic before replacement; ordinary EXIT cleanup removes the stage. Earlier notes may already be changed. This is GNU chmod behavior, not a portability claim.

Two focused tests cover modes0600/0640/0644/0755/0400 in edit/dry/skip cases, retained body bytes, successful generated opening and count, stage cleanup, and injected chmod75 refusal2 with source bytes/mode/inode preserved. Baseline assertions fail; candidate passes. Full281modules:1104 unittest tests and1101 pytest passed,2 expected failures/xfails and2 pytest skips. Inherited GIT_CONFIG_PARAMETERS excluded as previously documented. No candidate failures or fixture faults.

Scope is ordinary permission bits only. No ACL, ownership, xattr, special-bit, hardlink, inode, timestamp or concurrent-source preservation guarantee. This adds a fallible external chmod per edited note. A successful chmod followed by failed/partial mv keeps the prior move semantics; no transaction, snapshot or lock. chmod --reference sees the source at copy time, not necessarily discovery/read time. Existing malformed metadata, title/date/provenance defaults, temp-space, forced termination and earlier-partial-edit limits remain. No live vault, migration, hooks/timers or rollout qualification.
