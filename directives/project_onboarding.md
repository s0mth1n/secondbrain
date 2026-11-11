# Directive: Project Onboarding

## Purpose
Onboard to an existing project quickly and safely.

## When to Use
- Starting work on a project you haven't touched in a while
- Joining a new project
- Switching contexts between projects
- After a long break from a project

## Inputs
- Project name or identifier
- Access to repository (local or remote)
- Time budget (e.g., "15 minutes", "1 hour")

## Steps

### 1. Locate Project (5%)
- Check `context/projects.md` for status, repo, description
- If not found, search the second brain: `sb search "<project-name>"`
- If still not found, treat as new project (create entry in `context/projects.md`)

### 2. Get the Code (10%)
- Clone if needed: `git clone <repo> ~/repos/<name>` (or your preferred location)
- Ensure you're on the correct branch (usually `main` or `develop`)
- Pull latest: `git pull`

### 3. Understand the Project (20%)
- Read `README.md` (project-level)
- Check `context/projects.md` in second brain for notes
- Query project capsule: `sb context <project-name>`
- Search past decisions and gotchas: `sb search "<project-name>" --type decision` and `sb search "<project-name>" --type lesson`

### 4. Set Up Environment (30%)
- Follow project's setup instructions
- Check second brain for setup directives in `directives/`
- Verify you can run tests/build

### 5. Identify Open Work (15%)
- Check issue tracker, PRs, TODO comments
- Check second brain for ideas: `sb search "<project-name>" --type idea`
- Look at recent commits: `git log --oneline -10`

### 6. Define Next Steps (10%)
- Pick a small, well-defined task to start with
- Create a branch if needed
- Document what you need to know/learn

### 7. Record Onboarding (10%)
- Update `context/projects.md` if needed (last worked date)
- Create a note in `brain/notes/` if you discovered something important:
  `YYYY-MM-DD-<project>-onboarding-insights.md`
- Link to relevant secondbrain files

## Quality Gates
- [ ] You can build/test the project
- [ ] You know where to find source, tests, docs
- [ ] You have identified at least one next step
- [ ] Onboarding insights recorded if valuable
- [ ] `context/projects.md` updated if stale

## Expected Output
- Working local copy
- Understanding of project structure and status
- List of next steps
- Optional: secondbrain note with onboarding insights

## Failure Handling
- If repo inaccessible: check credentials, network, contact maintainer
- If build fails: follow project's troubleshooting, create secondbrain lesson if it's a reusable gotcha
- If docs missing: create secondbrain note from your discovery process

## Related
- [[directives/debugging.md]]
- [[directives/research.md]]
- `context/projects.md`
- `install.sh`