# Contributing guide — Team QuadCore

The judges may look at each person's commits, so **every member must commit their own work from their own GitHub account.** This guide makes sure that happens and that we don't overwrite each other's work.

---

## 1. One-time setup (each member does this)

```bash
# 1. Clone the repo
git clone https://github.com/<owner>/QuadCore-HCL_Hackathon.git
cd QuadCore-HCL_Hackathon

# 2. Set YOUR identity for this repo.
#    The email MUST be one that is added to your GitHub account
#    (GitHub → Settings → Emails), or the commits won't show as yours.
git config user.name  "Your Full Name"
git config user.email "you@example.com"

# 3. Check it
git config user.name
git config user.email
```

> ⚠️ Working on a shared or borrowed laptop? Run step 2 **inside the repo** every time. Otherwise your commits go under someone else's name.

The repo owner must add each member as a **collaborator** (repo → Settings → Collaborators → Add people). Accept the invite email before you push.

---

## 2. Branching model

```
main  ← always working, demo-ready. Protected: changes only come in through Pull Requests.
 ├── prakash/setup-backend
 ├── member2/ui-dashboard
 ├── member3/data-pipeline
 └── member4/integration-tests
```

- **Branch name:** `<your-name>/<short-task>`, in lowercase with hyphens.
- **One branch for each task.** Keep branches small and short-lived, merging every few hours if you can. Branches that live a long time cause merge conflicts.
- **Start every task from the latest `main`:**

```bash
git checkout main
git pull origin main
git checkout -b yourname/task-name
```

---

## 3. Daily workflow

```bash
# Work, then commit in small, logical steps
git add <files>
git commit -m "feat(api): add user login endpoint"

# Before pushing, take in the latest main so conflicts show up on your machine first
git fetch origin
git rebase origin/main        # or: git merge origin/main

# Push your branch
git push -u origin yourname/task-name
```

Then open a **Pull Request** on GitHub into `main`:
- Fill in the PR template.
- Ask **one teammate** to review it.
- After it's approved, use **Squash and merge** or **Merge**. Either way, credit goes to whoever wrote the commits.
- Delete the branch after merging.

---

## 4. Commit message format

Use `type(scope): short description`

| Type | Use for |
|------|---------|
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation only |
| `style` | Formatting or UI styling, with no change in logic |
| `refactor` | Restructuring code without changing what it does |
| `test` | Adding or updating tests |
| `chore` | Build, config, dependencies |

Examples:
```
feat(ui): add dashboard summary cards
fix(api): handle empty request body
docs: update setup steps in README
```

---

## 5. Rules to avoid overlap

1. **Folder ownership.** Each top-level code folder has one owner (see the Team QuadCore table in [README.md](README.md)). Need to change someone else's folder? Tell them first, or ask them to make the change.
2. **Shared files** (`README.md`, root config files, dependency files such as `package.json` or `requirements.txt`): keep edits small and say so in the team chat before pushing.
3. **Claim a task before starting it.** Create or assign a GitHub Issue to yourself, so two people never build the same thing.
4. **Agree on contracts early.** API request/response shapes, data schemas and function signatures are agreed in `resolveiq/core/schemas.py` before anyone writes the code. Then frontend and backend can work in parallel.
5. **Never force-push to `main`.** Force-push only to your own branch, and only if nobody else is using it.
6. **Never commit secrets** (API keys, `.env` files, passwords). Put a `.env.example` with placeholder values in the repo instead.

---

## 6. Fixing a merge conflict

```bash
git fetch origin
git rebase origin/main
# Git stops at the conflict. Open the files and fix the <<<<<<< / >>>>>>> sections
git add <fixed-files>
git rebase --continue
git push --force-with-lease     # safe force-push, only on YOUR branch
```

Not sure which change to keep? Ask the folder's owner before you resolve it.
