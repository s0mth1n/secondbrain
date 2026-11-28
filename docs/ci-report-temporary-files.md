# CI report temporary files

CI uses a unique `mktemp` file for the edge audit instead of the shared `/tmp/audit_edges_out.txt`. Overlapping runs retain their own reports, and a run no longer overwrites or removes a pre-existing file at that fixed path. An EXIT cleanup removes the run's wikilink and edge reports, including ordinary early failures. Existing report text, check order and severity policy are unchanged.

CI already requires writable temporary storage for its wikilink report. The edge check now needs another temporary allocation at its start; failure stops the script rather than using shared storage. SIGKILL can leave owned files, and cleanup is not a concurrency guarantee for the vault or other subsystems. Other CI subprocess and filesystem limitations remain. No live hooks or timer execution is covered by this change.
