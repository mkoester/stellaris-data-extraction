# Releasing

`main` carries releases, `develop` the next one; every release is a `--no-ff` merge into `main`,
tagged `vX.Y.Z` (the OKF vault's procedure, `practices/git-and-workspaces.md`). `develop` already
carries the version being released (`__version__` in `extractor/__init__.py`).

Two things depend on a release here: the planner's deployment builds its DB from `main`'s
`sql/stellaris.sql`, and the dashboard's zips bundle the extractor from a tag.

1. On `develop`, everything committed, `sql/stellaris.sql` regenerated if the extraction changed
   (`AGENTS.md`) — **from the public game**: the extractor refuses while a beta is installed.
   With a beta installed, take the public game from `../stellaris-upstream` instead
   (`snapshot.py export game-v<public> "$TMPDIR/g"`, its manifest says `public`): v0.1.31 was
   released so on 2026-12-05 (4.6.2 beta installed; its dump regenerated there was byte-identical).
   `scripts/release-check` must pass (the dump matches the schema and is `public`'s); the
   dashboard's release workflow runs it again on the tag it bundles. **It catches schema drift
   only** (tables differing from `schema.py`, and the branch): a code change that alters values
   but no table — v0.1.10's localisation fix — passes with a stale dump. So also regenerate into
   `$TMPDIR` and `cmp` it with `sql/stellaris.sql` (identical for v0.1.10, 2026-11-01; with the public build installed through a beta branch, only `meta`'s `steam_branch` line may differ, v0.1.30 on `stellaris_test`, 2026-12-01). In `CHANGELOG.md`, turn `Unreleased` into `## [X.Y.Z] - <date>` (own commit),
   first writing what is missing from `git log vX.Y.Z-1..develop` (0.1.20 had no `Unreleased`).
2. `git checkout main && git merge --ff-only origin/main` (a release made on another machine
   leaves the local `main` behind: v0.1.32, found 2026-12-09), then `git merge --no-ff develop -m "Release vX.Y.Z (merge develop)"`, then
   `git tag vX.Y.Z`.
3. `git checkout develop`, bump the patch of `__version__`, commit `chore: version bump (vX.Y.Z+1)`.
4. Publish (by hand): `git push origin main develop --tags`.

## Maintenance line (an older game version)

The current extractor already reads 4.5.4 right (2026-12-02); whether the lines merge is open:
the dashboard's `docs/one-build-for-all-game-versions.md`.

The empire dashboard's line for an older game (`maint/<game X.Y>` there) bundles an extractor tag
whose dump is that game's. Branch **`maint/<game X.Y>`** here, cut from a release tag: `maint/4.5`
from v0.1.29 (2026-11-29). On it `RELEASE_BRANCH` in `extractor/steam.py` names Steam's rollback
branch, whose key is the game version (`4.5.4`), so the dump and `release-check` take that branch
instead of `public`; `__version__` is the release's plus the game, `0.1.29+4.5.4`, tagged
`v0.1.29+4.5.4`. Nothing flows back; newer code comes over by `git merge` of a release tag, keeping
the line's `steam.py`, `__version__` and `CHANGELOG.md` heading.

1. Take the game from `../stellaris-upstream` instead of rolling Steam back:
   `../stellaris-upstream/snapshot.py export game-v4.5.4 "$TMPDIR/g454"`, then use
   `$TMPDIR/g454/steamapps/common/Stellaris` as the game dir below (its manifest says `4.5.4`;
   `python3 -m extractor.steam <game dir>` prints it). A tag without `steamapps/` predates this
   and needs one rollback (Properties → Betas → `4.5.4`) and `snapshot.py game`.
2. Extract that game into `$TMPDIR` with this code and with the line's previous tag, and compare
   the SQLite files table by table (tables, columns, rows, non-empty values per column): a change
   must be a gain. 0.1.29 against 0.1.24 on 4.5.4: 24 tables more, none fewer, the 4.6 ones empty.
3. Regenerate `sql/stellaris.sql` (`AGENTS.md`), `scripts/release-check`, changelog heading
   `## [X.Y.Z+<game>]`, then `git tag vX.Y.Z+<game>` and push the branch and the tag by hand.
4. Only after a rollback: switch the game back to public (Betas → None).

## Beta build (a game's open beta)

Work specifically for a running open beta lives on the branch **`open-beta`** (cut from `develop`,
`develop` merged in as needed). The dashboard's beta zips bundle the extractor from a tag, so:

1. On `open-beta`, everything committed: set `__version__` to `X.Y.Z-beta.N` (X.Y.Z the version
   `develop` carries, N counting from 1) and commit `chore: version X.Y.Z-beta.N` — the dashboard
   keys its extracted data on `__version__`, so a beta and the later release must differ.
2. `git tag vX.Y.Z-beta.N`, then publish (by hand): `git push origin open-beta vX.Y.Z-beta.N`.
3. When the game patch goes live: `git checkout develop && git merge --no-ff open-beta`, set
   `__version__` back to `X.Y.Z` (the merge brings the beta's), then the normal release above.
   **Keep `open-beta`** and its worktree: open betas come several times a year. For the next one,
   bring it up to date with `git merge --ff-only develop` in its worktree. `sql/stellaris.sql` stays the released
   game's until then — regenerate it from the live patch, not the beta.
