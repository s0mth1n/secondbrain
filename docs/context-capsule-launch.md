# Capsule helper launch failure uses existing fallback

A non-executable installed capsule helper previously raised PermissionError and
aborted all context assembly, although an absent helper or nonzero helper exit
already fell back to the selected Markdown project file. OSError from the helper
subprocess call now follows that existing fallback. No alternate interpreter,
permission change or vault-local executable is attempted. Missing interpreter
and other process-launch system failures receive the same treatment.

The fallback remains Markdown-only and silent. JSON/YAML-only capsules are absent
when the helper cannot run; successful helper output/framing is unchanged. This
is not a general exception catch: decode errors, unexpected programming errors,
and errors reading the fallback data still propagate. Child nonzero behavior is
unchanged. A failed helper can therefore still hide its own diagnostics as before.
No timeout, child output bound or dependency installer is added.

Tests use actual nonexecutable/bad-interpreter helper files and verify Markdown
or empty fallback; negative controls retain malformed fallback UTF8 and unrelated
RuntimeError propagation. Existing installed routing/root/context tests remain.
No live data, permissions, index or installer changes are performed.
