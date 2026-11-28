# Edge audit traversal errors

Both Markdown traversals now use os.walk with an error callback that emits an incomplete-audit diagnostic and exits 2. Previously pathlib.rglob silently skipped unreadable directories, allowing a nonroot audit of a chmod-0 subtree containing notes to report clean zero edges.

The target catalog still scans the vault root's parent, as before. That means an unreadable subtree anywhere in that broader catalog now refuses the audit, even if it is outside brain or no note would have linked to it. This stricter availability cost is intentional and must not be described as a brain-only permission check. The first scan/read failure stops the audit and can discard earlier policy findings. Directory symlinks are not followed; Markdown-suffixed directory candidates are still included so revision 261's read refusal stays intact. This is not race-safe traversal or FIFO defense. Directory mutations and uncaught non-OSError failures remain outside the guarantee.

Focused 11 audit tests pass, including actual nonroot permission failures in brain and context catalog subtrees, external directory symlink exclusion, Markdown-directory read refusal, normal and policy-warning controls. Permission test is skipped under root rather than claiming root permission coverage. The prior clean-zero-edge permission failure is retained in baseline evidence.

Full 248 modules: unittest 1041 (472 + 569), 2 skipped, 2 expected failures. Pytest 1038 passed (471 + 567), 2 skipped, 2 xfailed. No assertion failures. No hooks, timers, live vault, concurrency or root deployment qualification.
