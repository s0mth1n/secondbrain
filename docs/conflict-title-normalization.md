# Unicode duplicate-title warnings

The conflict audit's duplicate-active-title check now keeps Unicode letters,
numbers and attached combining marks, rather than dropping all non-ASCII text.
Titles use existing lowercase conversion, then NFC canonical normalization and
collapsed punctuation/spacing. Canonically equivalent composed/decomposed text
can share a warning key. Distinct Hindi or Japanese titles no longer collapse
to an empty group. Symbol-only titles with no normalized words are skipped in
this check, not treated as duplicates merely because both keys are empty.

ASCII word and punctuation normalization, empty-title filename fallback with
leading date removal, active-state/institutional scope and README exclusion
remain. This is not transliteration, accent stripping, compatibility folding,
full Unicode casefolding, semantic duplicate detection or exact person/project
identity. Accented and unaccented text stay distinct; fullwidth Latin text is
not folded to ASCII. An unflagged pair is not proved distinct. A warning is a
review hint, not proof the notes refer to the same entity, contradict each other
or contain false facts. No notes, states, edges or index rows are changed.
Supersession/cycle/contradiction checks are unchanged.
