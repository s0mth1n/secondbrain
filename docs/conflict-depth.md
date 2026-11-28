# Deep supersession audit

Supersession cycle detection uses explicit DFS frames instead of Python recursive
calls. Long legitimate acyclic histories no longer fail at the interpreter's
recursion limit; deep cycles return the existing backedge witness format. No
recursion-limit change, note update, schema repair or truth inference is added.

Traversal preserves the input dictionary and neighbor iteration order, including
set iteration used by the audit. It does not promise cross-process sorted output
or enumerate every simple cycle. The same graph in the same iteration order
produces the same DFS backedge witnesses as the old function. Existing CLI exit
codes and warning checks are unchanged. Work and memory still grow with graph
size and reported cycle lengths; this is not an unlimited-resource guarantee.
