# Literal broken-link names

After simple extraction was corrected, the validator still used echo to write an absent target into its broken-link record. Targets like -n and -ne disappeared, producing a false success in summary mode; -e and -E became blank diagnostics. The write now uses printf so each missing name is recorded literally with one newline. Summary mode reports the broken count and exits 1. JSON mode includes literal names but retains its existing diagnostic-only exit-0 policy.

Resolver selection and found/absent/ambiguous policy are unchanged, as are template-example skipping, aliases, tables and line framing. This does not change filename authority, path containment, source scan coverage, newline framing or race behavior. This was reproduced on 340 and is not a regression in its extractor repair. The original independent QA report and validator probe are retained with the prior checkpoint.

Disclosed downstream limitation: the resolver has an unused basename command which rejects some option-looking targets even if the note exists. This patch reports that resolver failure literally rather than hiding it. Initial focused assertions assumed every present dash target resolves; seven failed and the original log is preserved. Corrected controls distinguish seven existing resolver refusals from successful ordinary, --help and - names. Resolver behavior is not changed here.

Follow-up resolver repair removes the unused basename precheck. The earlier seven adverse expectations are updated to require successful resolution and validation of the existing notes; the original failed correctness expectations and conditional 341 QA remain preserved in checkpoints.
