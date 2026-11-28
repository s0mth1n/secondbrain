# CI wikilink operational failures

The first `ci-validate.sh` check preserves the validator's status distinction: zero passes, status 1 remains advisory findings, and any other nonzero status marks CI as an error with final exit 2. The validator's report is still shown, and later CI checks still run. Previously operational status 2 was downgraded to a warning and could end as `Passed with warnings`.

This is classification of the first wikilink check only. It does not change validation rules, JSON schema, extraction, the standalone validator's finding exits, or other CI subprocess handling. Callers that tolerated operational failure as a warning now receive an error. Other CI limitations, fixed audit-output paths and unrelated subprocess-status handling remain outside this change.
