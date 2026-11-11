# Project Capsules & Repomaps

This directory contains bounded context profiles (`.yaml` or `.md`) for active projects.

## Generating Capsules
Run `sb ingest <path-to-repo>` to automatically parse any Git repository into an AST repomap and profile capsule.

To regenerate a capsule after significant code changes:
```bash
sb refresh <project-name>
```
