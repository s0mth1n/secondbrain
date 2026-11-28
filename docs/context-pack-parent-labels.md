# Preserve parent-component source spelling in ContextPack labels

os.path.relpath lexically collapses parent components. If brain/sl is a symlink,
brain/sl/../one.md may read an external file while being labeled brain/one.md.
The label could falsely attribute external content to an internal note. Labels
now retain the original full path whenever it contains a literal .. component,
in generated-from header, node headings, edges and ambiguity diagnostics.
Ordinary paths without parent components keep relative labels.

This is presentation-only: no realpath resolution, confinement, permission,
queue identity or traversal change. Parent components are not collapsed before
opening files. Preserving the spelling does not prove the file's real canonical
identity; symlink changes and races remain. Parent-containing paths may now show
an absolute local prefix, and longer labels can affect the final character cap.
Even harmless parent spellings keep full paths, an intentional visible change.

Tests use an external symlink-parent target plus distinct internal decoy, checking
node/edge/header attribution while preserving both content bodies. Existing path,
external-audience, display-control escaping, heading/parser and installer limits
remain. No new path escaping or symlink identity guarantee is claimed. Direct
script only; no live data/index/write effects.
