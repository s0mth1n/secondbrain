# New-note Git observation errors

Actual parent 319 new-note invocation in a non-Git vault with a valid INDEX created the note, refreshed outputs, returned 0 and reported that staged work caused commit deferral. Both Git diff checks had failed with an error rather than observing staged work.

New-note now uses the same bounded classification as the concept writer: diff 0 means empty, 1 means staged, other statuses are remembered observation errors. Neither later empty nor staged observations erase an error. After canonical/index outputs, an error produces a truthful failure and skips auto-staging/commit. Nonrepository status is 128; an observation error inside a valid repository retains its status. Genuine staged-work deferral, entry-time decision persistence, path-limited commits and all earlier input/INDEX/lock guards remain.

This intentionally changes false success into nonzero-after-write failure. It does not prevent canonical side effects on this path, guarantee a transaction or solve Git races. Earlier validation errors still take precedence when their path refuses before note creation.

One new test covers five fixtures: nonrepository, invalid slug in nonrepository, injected entry/postlock Git errors, and entry error followed by a staged report. It checks exact nonzero status, saved-note partial state where applicable, no false deferral/commit message, unchanged HEAD and stage in valid repositories, and unchanged slug refusal. Parent 319 fails four cases.

First full unittest A failed one old lock-coordination fixture: it created no Git repository and relied on the old false-success deferral at the end. The fixture now creates a normal committed Git vault so the same lock wait and final canonical-note assertions test their intended behavior. The new tests separately cover the non-Git failure contract. Original failure log retained. Corrected A and all remaining partitions pass. No focused fixture faults or other full candidate failures.

Full 303-module results: unittest 1,145 tests (2 skipped, 2 expected failures); pytest 1,142 passed, 2 skipped and 2 xfailed. A/D frameworks run separately; inherited Git configuration unset for hook tests as before. This checkpoint preserves 319 original QA evidence and its local HOME/VAULT scope qualification. No live vault, rollout, push or publication.
