# Custom branch workflow

## Branch model

- `main` tracks `origin/main`.
- `custom` is the integration branch.
- `custom-<topic>` is the branch for one change.
- `custom-no-challenge`, `custom-no-desktop`, `custom-telegram-discord-only`, and `remove-kanban` are historical stack markers.

Do not commit directly on `custom`. Create a topic branch, verify the change, then merge it with `--no-ff`.

```bash
git switch custom
git switch -c custom-<topic>
# edit and commit
git switch custom
git merge --no-ff custom-<topic>
python3 custom/status.py
```

## Track upstream

`custom/manifest.json` is the single source of truth for upstream references and removed-feature checks.

- `upstream.tracking_ref` is `origin/main`.
- `upstream.release_tag` is `v1.0.0` at `2e0157dd930767521e3f9ed1a7f61a7b59a0576d`.
- `history_stack` lists the branch markers.
- `forbidden_paths` lists paths that must stay removed.
- `allowed_platform_plugins` lists the only allowed gateway platforms.
- `known_leftovers` lists paths that still need cleanup.

Run the status report after every change and before every upstream sync.

```bash
python3 custom/status.py
python3 custom/status.py --ref v1.0.0
python3 custom/status.py --json
```

The report shows the merge base, upstream-only and custom-only commit counts, custom delta, local stack commits, history stack state, removed-feature checks, and dirty files. The script exits 1 when a forbidden path exists or an unexpected platform plugin appears.

## Removed-feature policy

The following stay absent on `custom`:

- `apps/desktop`
- Webapp and dashboard chat routes
- Kanban feature files
- Gateway platform plugins other than `discord` and `telegram`

When you remove another feature, delete it on a topic branch and add the path to `forbidden_paths` or the allowlist in `custom/manifest.json`. Run `python3 custom/status.py` to verify the rule.

## Sync with upstream

Use a merge to preserve published history on `origin/custom`.

```bash
git switch custom
git status
git merge --no-ff origin/main
```

Resolve modify/delete conflicts by keeping the removed path deleted. Then run `python3 custom/status.py` and the relevant tests.

Use a rebase only when you accept rewriting `origin/custom`. A force-push needs explicit approval.

```bash
git switch custom
git rebase v1.0.0
```

The repository has `rerere.enabled=true` and `merge.conflictStyle=zdiff3` set locally. These settings record conflict resolutions and show a clearer base section.

## Port a feature from upstream

```bash
git switch custom
git switch -c custom-port-<topic>
git cherry-pick <commit>
# resolve conflicts
scripts/run_tests.sh <test paths>
git switch custom
git merge --no-ff custom-port-<topic>
python3 custom/status.py
```

Direct cherry-picks from a newer upstream ref often conflict because `custom` is based on `6621a0c8fb`. Sync the base first or port the change by hand.
