# Repository transfer and v0.2.0 release plan

> **Historical record (2026-11-11).** This page is the plan for the 0.2.0 release,
> kept as written. It is not a statement of the current version: the tree now
> carries `0.2.1` ([RELEASE_0.2.1.md](RELEASE_0.2.1.md)).

Transfer and rename completed on **2026-11-11**. The public repository is
<https://github.com/0x1d1e/ocr-foundry>. This update publishes local `main` and
the wiki, and sets the GitHub description. v0.2.0 is released from the annotated
tag `v0.2.0`. `ocr-foundry` is the new PyPI project, and `khocr-gen` 0.2.0 is
the metadata-only deprecated redirect.

## Verified completion (2026-11-11)

Checked facts for the completed transfer:

- Destination <https://github.com/0x1d1e/ocr-foundry> is public, default branch
  `main`, wiki enabled, viewer permission `ADMIN`.
- Identity preserved: REST id `1308640687`, node id `R_kgDOTgBFrw`.
  `gh api repos/LazyGreed/khocr-gen` resolves to the same repository.
- `https://github.com/LazyGreed/khocr-gen` and its `/wiki` return HTTP 301 to the
  new URLs. The new wiki page returns HTTP 200.
- Remote `HEAD` before this content publication was
  `4a0877d376bfac90cc2d457f395e7a4bc3ec251d`. Local `main`
  `1ea0ebd2ebf1754912379b6593fb559e519ca48f` was 16 commits ahead, plus these
  documentation changes. History was not rewritten.
- Post-transfer settings: rulesets `0`; Actions enabled with `allowed_actions`
  `all`; environments `0`; repository secret name `PYPI_TOKEN` present (value not
  read).
- This update publishes local `main` and the wiki, and sets the GitHub
  description. The v0.2 tag, package upload, and GitHub Release remain pending.
- Local origin is `https://github.com/0x1d1e/ocr-foundry.git`, set with
  `git remote set-url origin`, then checked with `git remote -v` and
  `git fetch origin`.

## Observed state and unresolved prerequisites

The table is the pre-transfer snapshot recorded on 2026-11-11. Its transfer,
identity, destination-name and local-origin rows are historical. Verified
completion above replaces them. PyPI, native distribution, tag and publication
rows remain unresolved.

| Surface | Observed on 2026-11-11 | Still required |
| --- | --- | --- |
| Source repository | Public `LazyGreed/khocr-gen`, default branch `main`, not archived; local origin `https://github.com/LazyGreed/khocr-gen.git`; authenticated account has repository admin access | Refresh source identity, refs and access immediately before transfer |
| Repository identity | REST ID `1308640687`, node ID `R_kgDOTgBFrw`, wiki enabled | Preserve these IDs through transfer and rename; compare branch/tag commit IDs and repository contents |
| Destination organization | `0x1d1e` is an organization; authenticated membership is active with role `admin` (organization owner) | Confirm organization/enterprise policies permit repository creation/transfer and the intended public visibility |
| Destination name | Visible organization repositories did not list `ocr-foundry` or `khocr-gen`; exact target lookup could not resolve `0x1d1e/ocr-foundry` | Confirm no inaccessible name collision or conflicting fork network; lookup failure does not reserve a name |
| Versions | `pyproject.toml` name `ocr-foundry`, version `0.2.0`; only local/API tag observed is `v0.1.13`; latest GitHub Release is null | Confirm no new tag/release appeared; package `0.2.0` must match tag `v0.2.0` |
| Existing CI evidence | Latest observed successful CI is remote `main` commit `4a0877d376bfac90cc2d457f395e7a4bc3ec251d`, different from the newer preparation checkout HEAD beginning `1ea0ebd` | After an authorized push, require successful checks on the exact final release commit; earlier success is insufficient |
| Publish workflow | Any tag push or manual dispatch builds and may upload; no CI dependency; latest observed successful Publish run is also on `4a0877d376bfac90cc2d457f395e7a4bc3ec251d` | Inspect actual upload and files; workflow success alone proves neither publication nor release readiness |
| Actions configuration | Source Actions enabled, allowed actions `all`; repository `PYPI_TOKEN` name is present; zero environments configured | Check organization policies, token validity/scope/expiry and release permissions after transfer; no protected release environment is currently configured |
| Merge protection | Source `main` reports `protected: false`; source repository rulesets count is zero | Workflow checks fail on errors but are not currently enforced merge requirements; inspect inherited organization rulesets and branch settings after transfer |
| PyPI main project | Public `ocr-foundry` JSON endpoint returned 404 | Confirm authorized PyPI account and viable first-upload route; 404 does not prove ownership or name availability |
| PyPI legacy project | `khocr-gen` exists at `0.1.13`, no `0.2.0`; its metadata points to `LazyGreed/khocr-gen` | Decide any future maintenance separately; it is not an alias automatically updated by this build |
| Optional native project | Public `khocr-gen-core` JSON endpoint returned 404; Rust metadata is separately versioned `0.1.0` in both manifests | Confirm native project ownership/distribution availability, or use documented source installation; do not promise a working public `ocr-foundry[rust]` install |

The observations above came from `git remote get-url origin`, local tags,
`gh repo view`, repository/tags/Actions/environments REST reads,
`gh api user/memberships/orgs/0x1d1e`, repository secret **name** listing and public
PyPI JSON reads. No token values were read. Repeat the relevant observations at
the execution window rather than treating this snapshot as an ongoing guarantee.

## Transfer the existing repository

These steps are the completed procedure and record from 2026-11-11, not outstanding
work. Do not repeat the transfer or rename.

Follow GitHub's [repository-transfer instructions](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository).
Source repository admin access and permission to create repositories in the target
organization are prerequisites. Target name and fork-network conflicts must be
resolved before confirming. Organization and enterprise policies can restrict the
operation even for an active owner.

1. Obtain explicit authorization for transfer/rename. Record source repository IDs,
   branch/tag names and their commit IDs, default branch, wiki state and current
   access/configuration. Review issues/PRs, releases, forks, stars, webhooks, deploy
   keys, Pages and package integrations so they can be compared afterward. Record
   configuration names and permissions without exposing credentials.
2. Keep the same repository. Do **not** create an empty destination repository,
   mirror-push into another repository or delete/recreate the source as a substitute
   for transfer; those routes do not preserve repository identity and discussions.
3. In the source repository's **Settings → General → Danger Zone → Transfer**,
   select organization `0x1d1e`. As a target organization owner, use the offered
   repository-name field to set `ocr-foundry` during transfer. Confirm the final
   destination will be **`https://github.com/0x1d1e/ocr-foundry`** before completing
   the confirmation. If the UI cannot rename during transfer, verify both names
   are free, transfer as `0x1d1e/khocr-gen`, then have an authorized administrator
   rename that same repository to `ocr-foundry`. Stop on any permission/collision
   error and resolve it; do not create a replacement.
4. Verify final owner/name, unchanged REST ID `1308640687` and node ID
   `R_kgDOTgBFrw`, default branch, branches/tags and their commit IDs. Check issues,
   PRs, wiki/history, releases, forks, stars and collaborators. GitHub documents
   that commits, issues, PRs, wiki, stars/watchers, secrets, webhooks and deploy
   keys carry with the repository; still inspect the resulting configuration.
   Personal-to-organization transfer can clear issue assignments for people who
   are not organization members.
5. Check redirects from the actual old repository URL
   `https://github.com/LazyGreed/khocr-gen` and important old issue/PR/wiki links.
   GitHub redirects old repository locations, but reusing the old path for a new
   repository/fork removes those redirects. Leave the old path unused. The earlier
   documentation address `https://github.com/LazyGreed/ocr-foundry` was not the
   observed origin; do not assume it has a working redirect. GitHub Pages sites
   require separate URL/custom-domain review.
6. Verify organization defaults, team/collaborator roles and maintainer admin
   access; branch protections/rulesets and required status contexts; Actions
   permissions/allowed actions, runner access and workflow write permissions;
   environment protections, reviewers and secrets/variables; webhook delivery,
   app installations and deploy keys. Check repository and organization secrets'
   **presence/access**, never print their values. Recheck `PYPI_TOKEN` authorization
   for the intended PyPI project. A carried secret can still have unsuitable scope.

### Safe read-only verification examples

These commands inspect state and never publish or transfer anything. Before the
transfer, only the source/membership commands are expected to succeed. Compare
the final repository IDs with the baseline above, not merely its display name.

```bash
gh api repos/LazyGreed/khocr-gen --jq '{id,node_id,full_name,default_branch,has_wiki,permissions}'
gh api user/memberships/orgs/0x1d1e --jq '{state,role}'
gh api repos/0x1d1e/ocr-foundry --jq '{id,node_id,full_name,default_branch,has_wiki,permissions}'
git ls-remote https://github.com/0x1d1e/ocr-foundry.git
gh api repos/0x1d1e/ocr-foundry/actions/permissions
gh api repos/0x1d1e/ocr-foundry/rulesets
gh api repos/0x1d1e/ocr-foundry/environments --jq '{environment_count:(.environments | length)}'
gh secret list --repo 0x1d1e/ocr-foundry --json name --jq 'map(select(.name == "PYPI_TOKEN")) | {repository_pypi_token_present:(length > 0)}'
gh run list --repo 0x1d1e/ocr-foundry --workflow ci.yml --limit 10
```

### Local remote and wiki target after verification

Local origin is already set to the transferred repository. This update publishes
local `main`; it does not create or push a tag:

```bash
git remote set-url origin https://github.com/0x1d1e/ocr-foundry.git
git remote -v
```

`scripts/publish_wiki.sh` derives its default target from `origin`, replacing a
trailing `.git` with `.wiki.git`. The updated origin therefore selects
`https://github.com/0x1d1e/ocr-foundry.wiki.git`; the script needs no migration edit.
This update runs that publisher for the reviewed `wiki/` sources. Source wiki
edits are not deployed until the publisher runs. The v0.2 tag, package upload,
and GitHub Release remain pending.

## PyPI ownership and publication prerequisites

GitHub transfer does not transfer or rename PyPI projects. An authorized maintainer
must verify PyPI account access/2FA, project ownership or first-project creation
rights, and credentials for `ocr-foundry`. Do not infer any of these from GitHub
organization ownership or an HTTP 404. The existing repository token is present,
but its value, scope, expiry and authorization for a new project are unknown.
Verify those in account settings without logging the token.

The current workflow explicitly uses `uv publish --token` and is not a configured
Trusted Publishing flow merely because it requests `id-token: write`. A future
OIDC option requires a separately reviewed workflow/configuration change with
owner `0x1d1e`, repository `ocr-foundry`, workflow `publish.yml` and any chosen
release environment aligned in PyPI. A [pending Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
creates a project on first successful upload; it **does not reserve the name**.
Choose and validate a viable first-upload route before allowing a release tag.

Native acceleration is a separate distribution boundary. The main wheel is pure
Python. The `rust` extra declares `khocr-gen-core`, while the checkout's
`[tool.uv.sources]` resolves it locally from `rust/`. Public package installation
does not inherit that local path. The native manifests remain at version `0.1.0`
with a PyO3 `abi3-py312` extension; they need not share main-package version
`0.2.0`. Before advertising public extra installation, establish ownership,
build/platform coverage and actual index availability for the native distribution.
Alternatively, keep acceleration installation explicitly source-based using
`uv sync --extra dev --extra rust` in a checkout with Rust available. A missing
native index project blocks public-extra readiness, not pure-Python installation.

## v0.2.0 scope and compatibility

As of this 2026-11-11 plan, the package version is **`0.2.0`** and the intended tag
is **`v0.2.0`**. No release date is assigned. The pending
[changelog](../CHANGELOG.md) is the detailed feature inventory; this preparation
changes documentation and package URLs only.

- OCR Foundry identity and distribution `ocr-foundry`, with both `ocr-foundry`
  and `khocr-gen` console scripts targeting `khocr_gen.cli:main`. Imports remain
  `khocr_gen`; native package/crate `khocr-gen-core` and `KHOCR_GEN_*` settings stay.
  The old `khocr-gen` PyPI project is separate and is not an automatically updated
  alias. Review old dependency pins; do not promise a compatibility distribution.
- Opt-in RAQM multilingual whole-line shaping, cluster-aware font fallback,
  explicit normalization/direction, logical labels and JSONL provenance. Manifests
  record runtime/configuration/font identities and ingestion counts.
- Calibrated degradation recipe, glyph-ink masks and height guards, script/font
  intensity scaling and metadata. Guards measure line ink, not the smallest glyph.
- Offline `evaluate` and frozen-suite `benchmark freeze|verify|compare`, leakage
  checks, strata and Markdown comparisons. No OCR recognizer ships with the scorer.
- Transactional page layout, page geometry/transforms and opt-in schema v5 word
  boxes, vertical writing and paginated table hierarchy. Word/vertical modes need
  RAQM-enabled Pillow and shared libraqm linked to FreeType; validate fonts and
  runtime libraries on each release platform.
- Separate pure-Python/native development extras; CI matrix Python 3.12/3.13/3.14
  × native/fallback, strict lint/type/Rust checks and rendering smoke commands.

Reproducibility requires identical input bytes, fonts, configuration and software/
runtime. Seeded generation uses Python augmentation fallbacks and targets identical
per-sample images/labels across worker counts; changing font/dependency versions
can change output. Record font hashes, RAQM/FreeType/Pillow and other runtime
versions, configuration hash and inputs. Native unseeded RNG paths and changed
platform/runtime stacks are not a promise of byte-for-byte reproducibility.

The tracked `real_doc_v1` lock covers 103 lines from six documents, with placeholder
crop bytes and a Tesseract 5.5.4 prediction baseline. It supports fixture/harness
verification, not a fresh OCR run over real scans. Acquire rights-reviewed crops
and external predictions to evaluate a real recognizer. The separately reported
757-crop Model Version 6 experiment reported Arm C epoch-5 CER 50.02% versus 52.21%
for its pretrained-model baseline; inputs, predictions and checkpoints are not
tracked here. It cannot be reproduced from this checkout or compared directly
with the disjoint Tesseract cohort. A temporary visual-review catalog is not
independent, durable release approval. Keep these limits in published notes.

## Release gates, all pending on the final commit

All full repository checks below are **NOT RUN by this preparation plan**. Run
them on the exact final release commit, including the dated changelog edit, in
clean environments with the required fonts, RAQM/FreeType libraries and Rust
components. A previous successful CI run or a local docs-only build is insufficient.

For each supported Python version (3.12, 3.13, 3.14), first use a fresh environment
without the native package. Then use a separate fresh environment with Rust. The
commands below are future local gates; sync/build commands can update local
artifacts and are not part of the read-only observation block above.

```bash
# Pure-Python lane, repeated per Python version in a clean checkout/environment.
uv sync --extra dev --python 3.12
uv run python -c "from khocr_gen._rust_accel import HAS_RUST_ACCEL, _native; assert not HAS_RUST_ACCEL and _native is None"
uv run ruff check .
uv run ty check
uv run pytest --cov=khocr_gen --cov-report=term-missing

# Separate native lane, repeated per Python version.
uv sync --extra dev --extra rust --python 3.12
uv run python -c "from khocr_gen._rust_accel import HAS_RUST_ACCEL, _native; assert HAS_RUST_ACCEL and _native is not None"
uv run ruff check .
uv run ty check
uv run pytest --cov=khocr_gen --cov-report=term-missing

# In rust/.
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo build --release
```

Require all six Python matrix results, the Rust job and the existing CI CLI
rendering smoke commands for horizontal words/tables/transforms, vertical CJK and
mixed cluster fallback. Inspect skipped tests and environment diagnostics; missing
fonts or RAQM support are not accepted silently as proof that those modes work.
Confirm branch/ruleset required-check configuration independently of workflow steps.

Build fresh artifacts to a newly allocated temporary output directory with
`uv build --out-dir <temporary-directory>`. Inspect the wheel and sdist for:

- Wheel name `ocr_foundry-0.2.0-py3-none-any.whl`, metadata `Name: ocr-foundry`,
  `Version: 0.2.0`, Python requirement, license and destination project URLs.
- Both console entry points bound to `khocr_gen.cli:main`, packaged `khocr_gen`
  modules and README links; optional native requirement distinguished from the
  main wheel. No legacy-named distribution is produced.
- Sdist source, metadata, README, license and release documentation, with no
  local environments, secrets, datasets or stale `dist/` artifacts. Build/install
  from the sdist too so its inputs are sufficient outside the working tree.
- In a fresh environment outside the checkout, install the built wheel with real
  dependencies; verify `ocr-foundry --help`, `khocr-gen --help`, both version
  strings (`OCR Foundry 0.2.0 (ocr-foundry 0.2.0)` and `khocr-gen 0.2.0`),
  `khocr_gen` import/version and an unknown-command nonzero exit. Run a small
  licensed-font/corpus generation and inspect labels/output. Test native
  installation separately if it is part of the supported release path.

Record artifact SHA-256 values and actual check run/commit IDs. Rebuild from the
final commit if anything changes, including changelog or package metadata. Preserve
build-tool/dependency versions and artifact hashes for publication comparison.

### Publishing workflow risks and proposed future hardening

The current [publish workflow](../.github/workflows/publish.yml) triggers for
**any tag**, including unrelated names, or manual dispatch. It does not wait for
CI, constrain a tag to the package version or require a release environment. A
missing `PYPI_TOKEN` skips the upload and can leave a green workflow with no PyPI
release. It builds the main distribution only; it neither publishes the optional
native project nor creates a GitHub Release.

Before releasing with the current workflow, freeze the exact candidate commit,
require all final checks, verify credentials, confirm the intended tag/version and
inspect actual upload results. Proposed hardening for separately authorized work:
restrict release triggers, validate tag/package version, require successful checks
for that SHA, fail on missing credentials, protect the publishing environment and
consider Trusted Publishing. None of those workflow changes is implemented here.

## Execution order after separate authorization

1. Transfer and rename are complete; the verified record above is the identity,
   history and redirect check. Do not transfer again.
2. Verify organization access, Actions, rulesets, environments and secret access.
   Local origin is already set by this task. Resolve PyPI main-project ownership/
   first-upload and native-installation prerequisites.
3. Review v0.2 scope, evidence limits, candidate artifact checks and release notes.
   Keep the release undated while any required readiness gate is unresolved.
4. This content publication commits the transfer documentation and pushes local
   `main` so the transferred history is on the remote. It does not date the
   changelog. When ready and explicitly authorized for v0.2, change the single
   pending changelog section to `0.2.0` with the actual release date, commit that
   reviewed state and push the chosen release commit so CI can run on it. Require
   all local gates and all CI matrix/Rust/smoke results on that exact commit,
   then rebuild/inspect its artifacts.
5. Only with explicit release authorization, create the version-matching annotated
   tag `v0.2.0` at that commit and push it. A tag push triggers the current PyPI
   publishing workflow immediately; it is a publishing action, not a dry run.
6. Inspect the publish log for a real upload, then check PyPI version `0.2.0`,
   wheel/sdist filenames, hashes and destination URLs. Install from PyPI in a fresh
   environment and verify both commands and version strings. Publish the reviewed
   GitHub Release separately, tied to the same tag/commit with the notes below;
   verify its page, tag and any attached artifacts. An Actions run alone does not
   create this release.
7. This update publishes the reviewed wiki against
   `https://github.com/0x1d1e/ocr-foundry.wiki.git`. Check rendered home/install/
   development links and retained history. Record completion evidence for each
   external action rather than marking the whole plan complete on workflow success.

## Failure handling

Stop before tagging on permissions, collisions, identity mismatches, failed checks
or unresolved upload credentials. If transfer succeeds but rename/configuration
fails, use the actual transferred repository to resolve access; keep release and
wiki publication paused. Do not recreate either repository or reuse the old path.

If an upload is skipped, inspect token presence/access/scope without logging values.
If an upload fails or only some files appear, inspect PyPI's actual version/files
and hashes before choosing recovery. Do not overwrite/reupload changed bytes to
an existing PyPI filename/version or delete a release to reuse its number. Do not
move or repoint published tags. Corrected package content needs a new version and
new tag; a defective published version can be yanked through a separately
authorized action. If package publication succeeds but GitHub Release/wiki work
fails, complete those steps for the existing verified tag without triggering a
second changed package upload. Retain check/commit/artifact evidence for diagnosis.

## Draft GitHub Release notes

The following is a draft for `v0.2.0`, with no release date. Publication of the
release still requires the gates above.

> OCR Foundry v0.2.0 introduces the `ocr-foundry` distribution and primary command.
> Installing it supplies both `ocr-foundry` and the compatible `khocr-gen` command.
> Python imports remain `khocr_gen`; native `khocr-gen-core` and `KHOCR_GEN_*`
> settings keep their names. The old `khocr-gen` PyPI project is separate and does
> not automatically receive this release. Update dependency declarations to
> `ocr-foundry` when adopting v0.2.
>
> This release adds opt-in multilingual RAQM shaping and cluster-aware font
> fallback, explicit normalization and provenance/run manifests, calibrated
> degradation controls, offline OCR scoring and frozen benchmark comparisons.
> Transactional layout exports support page transforms and opt-in word annotations,
> vertical writing and paginated tables. New modes retain their documented runtime
> and font requirements; fixture coverage is not a universal language-quality claim.
>
> The main wheel runs without native acceleration. For native development, use a
> source checkout with `uv sync --extra dev --extra rust`; public native-package
> availability is a separate prerequisite. Seeded reproducibility depends on fixed
> inputs, fonts, configuration and runtime versions.
>
> The tracked `real_doc_v1` fixture includes placeholder crop bytes, not runnable
> scans. Evaluation requires external OCR predictions. The separate reported
> 757-crop experiment is not reproducible from this repository and does not establish
> quality on other datasets. See the evaluation guide and detailed changelog.
>
> Repository: <https://github.com/0x1d1e/ocr-foundry>. Publication of the release
> still requires the gates above.
