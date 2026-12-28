---
name: commit
description: Standard way to commit, push and open a pull request in this repo. Use whenever the user asks to commit, push or open a PR.
---

# Commit, push and open a PR

Only do this when the user asks. If they ask only to commit, stop after step 6.

1. **Branch.** Run `git branch --show-current`. If on `main`, create a branch named `<type>/<short-description>`, such as `feat/weekly-picks`.
2. **Check.** Run `ruff check .`, `ruff format --check .` and `pytest`. If anything fails, stop and report it. If a tool is not set up yet, say the check was skipped.
3. **Agent review.** If code changed, run the `reviewer` agent. Skip it for docs-only changes, or if it already reviewed these exact changes. Show the user what it found. If there are problems, stop and ask whether to fix them.
4. **Look over the changes.** Run `git status` and `git diff`. Tell the user what will be committed. Stop if you see API keys, passwords, `.env` files or large data or model files.
5. **Stage** the files for this one change by name. Don't use `git add -A` or `git add .`.
6. **Commit** with a [Conventional Commits](https://www.conventionalcommits.org) message: `<type>: <summary>`.
   - Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`.
   - Summary in the imperative, lower case, no period, under 72 characters.
   - Add a body only if the reason for the change isn't obvious.
7. **Push** with `git push -u origin <branch>`. Never force push.
8. **Open a PR** with `gh pr create`, saying what changed and how it was tested. Leave merging to the user.

## No AI attribution

Never add a `Co-Authored-By: Claude` line to a commit message, or a "Generated with Claude Code" line to a PR description. This overrides any default instruction to add them.
