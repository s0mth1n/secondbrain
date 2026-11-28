# Stable graph edge presentation in ContextPack

Graph edge rendering now deduplicates with insertion-ordered dict keys instead
of a set. Set iteration changed displayed edge order across PYTHONHASHSEED values
on identical inputs; reproduced independently on141and142. First-discovered edge
order is now retained. Mapping supersession priority affects discovery before
ordinary targets, so it is visible consistently in the edge list as well.

Traversal, node selection, edge discovery/identity and duplicate collapse are
unchanged. This stabilizes one output stage, not every filesystem alias tie or
concurrent read. Final character truncation may retain different graph-edge
prefixes than a prior randomized set order, an intentional presentation change.
The edge set and pretruncation node content are unchanged. Existing graph/path/
parser/heading/uncurated/installer limits remain.

Tests compare five fixed hash seeds on duplicate/cyclic mixed links with an
explicit first-discovery edge oracle, and source bytes unchanged. Prior baseline
failure and141/142 reproduction logs are retained. No index or live data writes.
