# Aladdin

Multi-client application for **Diggibyte** and **Etex**. Shared codebase, single-folder layout; client differences live on separate git branches.

## Branches

| Branch | Purpose |
|--------|---------|
| `master` | Shared Aladdin development — features and bug fixes land here first |
| `diggibyte` | Diggibyte client — theme, icon, env, deployment |
| `etex` | Etex client — theme, icon, env, deployment |

## Workflow

1. **Shared work** — develop on `master` (use `feature/*` branches that merge into `master`).
2. **Sync clients** — regularly merge `master` into `diggibyte` and `etex`.
3. **Client-only work** — commit branding, assets, env, or infra changes directly on the client branch.

**Rule:** If a change applies to both clients, do it on `master` first. If it is client-specific (logo, colors, API URL), commit on that client branch only.

### Commands

```powershell
# New shared feature
git checkout master
git checkout -b feature/my-feature
# ... work, then merge into master

# Sync Diggibyte with latest shared code
git checkout diggibyte
git merge master

# Sync Etex
git checkout etex
git merge master

# Diggibyte-only change (theme, icon, env)
git checkout diggibyte
# edit client-only files (see below)
git add .
git commit -m "Update Diggibyte branding"
```

## Client-only files (same paths, different content per branch)

These files use the **same paths** on every branch; content differs on `diggibyte` and `etex`:

| Path | What differs |
|------|----------------|
| `src/config/branding.ts` | App name, theme colors, client metadata |
| `assets/icon.png` | App icon |
| `assets/logo.png` | Client logo |
| `.env.example` | API URLs and non-secret env defaults |
| `infra/` | Deployment and CI config per client |

`master` holds neutral/default values. Customize on `diggibyte` or `etex` after merging from `master`.

**Secrets:** Commit `.env.example` only. Keep real `.env` files out of git (see `.gitignore`).

## Guardrails

- Merge `master` into client branches often (per feature or daily), not monthly.
- Do not develop shared logic only on a client branch — both clients should track `master`.
- Push all branches when using a remote: `git push -u origin master diggibyte etex`
