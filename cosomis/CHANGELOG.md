# Changelog

All notable user-visible and developer-facing changes are tracked here. The
format loosely follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

Version **v1.5.0** (01/01/2027, image `cosobenin/ldp-app:v1.5.0`) = the `[v1.5.0]` entry below.

Version **v1.4.1** (31/12/2026, image `cosobenin/ldp-app:v1.4.1`) = the `[v1.4.1]` entry below.

Version **v1.4.0** (29/11/2026, image `cosobenin/ldp-app:v1.4.0`) = every `[v1.4.0]` entry below, since v1.3.0 (commit `e3289519`).

## [v1.5.0] — 2027-01-01 (update from eDCC, new needs)

### Added

- `sync_edcc` (`--dry-run`): updates the localities, the planning cycle, the answers
  and the files from the API of eDCC, in one transaction. Needs, sub-projects,
  population, coordinates, aliases and sub-project photos are never changed; rows that
  did not change keep their id. Settings `EDCC_URL`, `EDCC_API_KEY`.
- New needs page (`/investments/new-needs/`, staff): the needs found every night in the
  answers wait there, and appear nowhere else, until someone adds them (category,
  funded or not) or marks them as already handled. Decisions are kept, can be undone,
  and the need is never proposed again. A need replaced by its facilitator is reported.
  The decisions of the Excel pipeline are taken over.
- The bell groups the new needs and the partner requests.
- The last update from eDCC, its changes and its failures at the bottom of the pages of
  superusers.

### Fixed

- Task pages failed when an answer had no matching question in the form.

### Removed

- `2_syncpriorities_bj` (it created again the needs renamed since), `5_synctasks_bj`,
  `7_updatetaskresponses_bj`, `9_syncattachments_bj` and
  `list_facilitator_with_specific_uncompleted_task_bj`.

## [v1.4.1] — 2026-12-31 (files served by the portal)

### Fixed

- Gallery, carousels, task pages, map popups and downloads showed no file any
  more: the portal used the address of another application, which now asks for
  its own login. The files are read from the object storage by the portal
  (`investments/stored_files.py`, route `attachment_file`) and shown to signed-in,
  approved accounts only. Saved addresses are understood as they are: no
  migration, no new synchronisation.
- Single and ZIP downloads no longer save an error page as if it were the file;
  two files with the same name are both kept in the ZIP.
- `9_syncattachments_bj` emptied the attachments before reading CouchDB. It now
  reads everything first, replaces only the files of the community process, in
  one transaction, and changes nothing if a database cannot be read. Each file
  gets the locality of its own task, instead of the first one of the facilitator.

### Added

- `check_stored_files`: checks that the server can read the files (read only).
- `fix_attachment_localities_bj` (`--dry-run`): gives the attachments already
  saved the locality of their task. The gallery filters by locality were wrong
  for the facilitators who work in several villages.

## [v1.4.0] — 2026-11-29 (legacy code, N6)

### Removed

- Administrative level creation page (`/administrative-levels/create/`,
  answered 500): the portal does not create localities, they come from the
  imports.
- Former dashboards (sub-project tracking and administrative levels: Togo
  waves, phases, CVD) with their helpers and Excel export; `/dashboard/`,
  `/dashboard/subprojects/` and `/dashboard/administrativelevels/` redirect
  to the dashboard summary.
- Geographical units (`GeographicalUnit`, `AdministrativeLevel.geographical_unit`,
  migration `administrativelevels` 0038 — it refuses to run if a database
  still holds some) and the leftover CVD code (the model was already gone).

## [v1.4.0] — 2026-11-29 (covered needs)

### Added

- Status "Couvert par un sous-projet financé" (`Investment.COVERED`) and
  `Investment.covered_by` (migration `investments` 0035): an unfunded 1.2a
  need whose arrondissement already has a funded 1.2a sub-project of the
  same sector. 170 market-rehabilitation needs on the local dataset
  (−15.3 billion FCFA of needs).
- `mark_covered_needs_bj` marks them (`--dry-run`, `--export`, `--revert`);
  needs in a partner cart or positioning are left alone.

### Changed

- `Investment.objects` hides covered needs (lists, totals, dashboards,
  carts); `Investment.all_objects` sees everything and is used by the admin
  and all management commands. The village profile lists covered needs with
  the sub-project that covers them.

## [v1.4.0] — 2026-11-29 (sector reclassification)

### Added

- Sectors "Couloir de passage / aire de pâturage" (Production animale,
  32 M), "Retenue d'eau / surcreusement" (Accès à l'eau, 32 M) and
  "Réhabilitation de marché d'arrondissement" (Infrastructure marchande,
  90 M), created by the new `reclassify_sectors_bj` command.
- `reclassify_sectors_bj` moves the matching needs (title keywords,
  sub-components 1.1 / 1.2a only) out of catch-all or wrong sectors — about
  880 on the local dataset. Work done by staff on the category review page
  is never overwritten (verified investments and any user-made sector change
  are skipped and counted); each move is logged without user and can be
  undone from that page. `--dry-run`, `--export file.xlsx`.

## [v1.4.0] — 2026-11-29 (estimated costs)

### Changed

- Flat estimated cost per sector revised from the median budget of the
  sub-projects COSO funded (dashboard 06/2026) and public Beninese
  benchmarks: group-support sectors drop (Production animale / Aménagement
  58.3 M → 3 M, Atelier 35 M → 3 M, Sport / Infrastructure 10 M → 3 M),
  under-priced works rise (Forage simple 12 M → 35 M, Forage + abreuvoir
  28 M → 42 M, Lits de maternité 10 M → 35 M, Éclairage public 15.4 M → 25 M,
  électrification 13.2 M → 40 M…), Hangar de marché 40 M → 25 M. Total of
  the needs: 346.9 → 228.8 billion FCFA.
- `SECTOR_ESTIMATED_COSTS` is keyed by category then sector, so the two
  "Aménagement" sectors (plant / animal production) get their own cost; look
  costs up with `estimated_cost_for(category, sector)`, which ignores stray
  spaces in stored names.
- `update_investment_estimated_costs_by_sector_bj` only writes the rows that
  change and its `--dry-run` lists old → new cost per sector with the totals.

## [v1.4.0] — 2026-11-28 (CouchDB code)

### Changed

- `no_sql_client.py` is no longer flagged as legacy: it is the live CouchDB
  client of the Benin sync commands and the new-needs pipeline.

### Removed

- `cdd_client.py` (no caller) and the five CouchDB / former-MIS facilitator
  functions of `cosomis/utils.py` (never called, one referenced a model that
  no longer exists). `cosomis/utils.py` keeps the template helper only.

## [v1.4.0] — 2026-11-28 (management commands)

### Removed

- 32 management commands (listed in `docs/code-supprime.md`): Togo versions
  replaced by the `_bj` ones and old planning-cycle syncs (11), commands
  unsafe on production data — fake endorsements, simulated funding, 100
  training accounts with a shared password, random dates (6), commands that
  no longer load (3), one-off fixes and imports already applied (12).

### Changed

- `docs/commandes-gestion.md`: the 25 commands kept, grouped by use (CouchDB
  sync, new-needs pipeline, funded sub-projects, data quality, geography).
- Real help texts for `1_syncvillagegeneral_bj`, `5_synctasks_bj` and
  `7_updatetaskresponses_bj`.

## [v1.4.0] — 2026-11-28 (views split)

### Changed

- `administrativelevels/views.py` (1,200 lines, 19 views) is split into the
  package `administrativelevels/views/`: `search`, `profiles`, `priorities`,
  `projects`, `attachments`, each with only the imports it uses (~160 unused
  imports dropped). `views/__init__.py` re-exports every view, so URLs are
  unchanged. No behaviour change (tests, 210 routes and query counts
  identical).
- `docs/workflow-branches.md`: how to port a change made to the old
  `views.py` on another branch; the file is listed in
  `docs/code-supprime.md` so it is not recreated by a merge.

## [v1.4.0] — 2026-11-28 (dashboard groups)

### Fixed

- Dashboard, "needs by sector" charts per group (youth, women, farmers,
  ethnic minorities, chiefdom): they counted a keyword in the description
  and now count the "endorsed by" boxes, like the filters of the other pages
  (`investments/filters.py`, `DASHBOARD_GROUPS`). The description only holds
  the name of the group and is empty for ~1,700 needs: 730 needs that carry
  a group were missing from the charts (youth 3,441 → 3,570, women
  3,283 → 3,370, farmers 2,240 → 2,597, chiefdom 1,621 → 1,778).
- 23 "ethnic minorities" needs imported after the last run of
  `populate_endorsed_booleans` had no box ticked; to run in production
  after deployment (`docs/deploiement-prod.md`).

## [v1.4.0] — 2026-11-28 (query tuning)

### Changed

- Carousel photos: the planning tasks of the locality are selected in a
  subquery instead of joining task / activity / phase for every attachment
  (35 ms → 5 ms on a commune; same photos, same order).
- Dashboard statistics: map pin photos are fetched with a subquery instead of
  a list of ~13,000 ids sent back to the database (same response).
- `AdministrativeLevel.get_hierarchy_labels()` (filter labels on the
  investments page, the dashboard and the gallery) reads the tree in one
  query instead of one per depth: 5 queries fewer per page.
- Indexes on the funding status, ranking, need status, task status and
  attachment order were measured on the Benin data (14k needs, 28k tasks,
  16k attachments): no noticeable gain (≤ 5 ms), so no migration added.
- `CLAUDE.md`: drop the reference to the removed `get_all_descendants()`.

## [v1.4.0] — 2026-11-28 (shared need filters)

### Changed

- **One definition of the need filters**: `investments/filters.py` holds the
  choices and the conditions of the "endorsed by", funding status and
  village ranking filters. The investments page, its API, the dashboard and
  the locality "Priorities" tab use it instead of their own copies (the
  "endorsed by" list existed in four versions, the funding list in three).

### Fixed

- Investments page: the third ranking option said "All priorities" but kept
  ranks 1 to 3 only; it now says "Priorities 1 to 3".
- Dashboard: the funding filter lacked "Funded — not started" (1,426 needs);
  it now offers the same four choices as the other pages, and its
  statistics endpoint applies them.
- Unused imports left in the investments and dashboard views.

## [v1.4.0] — 2026-11-28 (locality service)

### Changed

- **One service for the figures of a locality**:
  `administrativelevels/locality.py` (`Locality(level)`) walks the subtree
  once — one query per tree level, villages identified on the way — and
  serves the population, the needs summary, the planning completion, the
  carousel photos, the village coordinates and the children statistics. The
  generic profile view (village / department / country), the commune and
  arrondissement views, the search summary card, the gallery locality filter
  and the "Priorities" tab use it instead of their own walks and aggregates.
- The arrondissement page uses the same context keys as the others
  (`population`, `needs`); `CantonSummaryService`, `locality_stats.py` and
  `AdministrativeLevel.get_all_descendants()` are removed
  (`docs/code-supprime.md`). Department and country pages no longer compute
  the level's own planning cycle only to replace it.
- Figures checked against the previous values on the five levels (population,
  needs, costs, funded, planning completion): unchanged. Queries: country
  41 → 24, department 39 → 24, commune 31 → 25, arrondissement 28 → 20.
- `CLAUDE.md`: go through `Locality` for any figure of a locality.

## [v1.4.0] — 2026-11-28 (repository root)

### Changed

- UX sprint notes (`UX-SPRINT.md`, `sprint-plan-ux*.md`,
  `design-improvements.md`, `UX-IMPROVEMENTS-REPORT.md`) archived in
  `docs/archives/sprint-ux/`; the new-needs sync protocol moved to
  `docs/protocole-synchro-nouveaux-besoins.md`.
- One-off scripts (`match_new_subprojects.py`, `export_forage_abreuvoir.py`)
  moved to `scripts/ponctuels/` (with a README); their output files
  (root-level `*.json`, `*.csv`) are no longer tracked by Git (ignored, kept
  locally). The stray root `messages.mo` is removed.

## [v1.4.0] — 2026-11-28 (dead code)

### Removed

- Functions, classes, template filters and modules called nowhere (~450
  lines), the `administrativelevels.api` package (disabled), the old e-mail
  helpers `usermanager/utils.py` and their templates, the unused
  `administrativelevels/libraries` service modules, Togo sub-project helpers
  in `cosomis/utils.py` that referenced models that no longer exist, the
  `django_unicorn` app, ~200 lines of commented-out code, and the unused
  imports left behind. Everything is listed in `docs/code-supprime.md`.

### Changed

- The CouchDB / MIS code of earlier versions (`no_sql_client.py`,
  `cdd_client.py`, facilitator helpers of `cosomis/utils.py`) is marked
  "LEGACY (to be arbitrated)" and kept as is.

## [v1.4.0] — 2026-11-28 (error pages)

### Changed

- **Custom error pages are active**: `400.html`, `403.html`, `404.html` and
  `500.html` at the template root (where Django looks for them), on a shared
  `layouts/base_error.html` with the programme name and links back to the
  home page / previous page. The former root `403.html` said "your user is
  still under validation", which no longer applies (pending accounts get
  their own page; partners get a 403 on staff pages): the 403 now says the
  page is not available, with a specific message for partners. The unused
  `common/*.html` pages are removed (listed in `docs/code-supprime.md`).
  Visible when `DEBUG=False` (production).

## [v1.4.0] — 2026-11-28 (dead templates)

### Removed

- 38 templates included or rendered nowhere (~6,500 lines): old
  profile pages (region / prefecture / canton / village copies), CVD and
  geographical unit pages, the `django_unicorn` priorities pages, the old
  cart / package / moderation pages, and the components only they used.
  Each file is listed in `docs/code-supprime.md`; every parameterless route
  answers as before (two routes already failed before this change and are
  noted in the cleanup backlog).

## [v1.4.0] — 2026-11-28 (gallery queries, stable pagination)

### Performance

- Gallery: the village and the task of each card are loaded with the
  attachments (59 → 23 queries); filtering by a locality collects its
  subtree with one query per level instead of one per node
  (`get_all_descendants`). Cards keep the carousel order (completed
  sub-projects first, newest first) with a stable tie-break.
- Stable default ordering for the gallery and the investments API
  pagination (Django's "unordered object_list" warning is gone); the
  DataTables column sort still applies.
- The investments page was measured at 56 ms once warm (12 ms of SQL): the
  ~390 ms seen before was the first request compiling the templates.

## [v1.4.0] — 2026-11-28 (profile pages: SQL queries)

### Performance

Measured on the local Benin data (queries / response time):

| Page | Before | After |
|---|---|---|
| Country | 1,197 q / 719 ms | 41 q / 180 ms |
| Department | 401 q / 398 ms | 39 q / 109 ms |
| Commune | 108 q / 140 ms | 31 q / 136 ms |

- The generic profile view walked every descendant recursively (one query
  per node) to build `children_services_infrastructures`, which no template
  displays: the walk, its two templates and the `InfrastructurePercentage`
  filter are removed (listed in `docs/code-supprime.md`).
- `AdministrativeLevel.get_villages_coordinates()` uses one query per tree
  level plus one for the villages, instead of one per node.
- Commune "Villages" tab: the arrondissement of each village is loaded with
  the villages (`select_related`); villages are sorted by arrondissement,
  then name.

## [v1.4.0] — 2026-11-28 (removed-code registry)

### Added

- `docs/code-supprime.md`: registry of code removed on purpose (files, URL
  names, other elements) with the reason and the commit, so a merge from
  another branch does not bring it back.
- `cosomis/tests/test_removed_code.py`: fails if a file or URL name of the
  registry exists again.

## [v1.4.0] — 2026-11-28 (deployment guide)

### Added

- `docs/workflow-branches.md`: Git workflow for the Benin deployment —
  `benin-main` is the reference branch, one `benin/<type>-<topic>` branch per
  task merged with `--no-ff`, how to bring in changes from `main` /
  `develop2`. `CLAUDE.md` and `README.md` point to it.
- `docs/deploiement-prod.md`: production deployment procedure (checks before
  the build, image build / verification / push, VM steps, rollback,
  running an import command with a mounted folder, non-secret environment
  variables, what to do for the next version, version history).

### Changed

- `.dockerignore` leaves out the data files of the one-off import scripts
  (Excel, CSV, root-level JSON, photo and shapefile folders) and the docs:
  they are not needed to run the app.

## [v1.4.0] — 2026-11-28 (UserToken defaults)

### Fixed

- `UserToken.expires_at` defaulted to a date computed once at import time:
  every token created by the same process shared one expiry, and
  `makemigrations` proposed a new usermanager migration every time. It now
  uses a callable (`default_token_expiry`).
- `UserToken.refresh_token` (a text field never written by the code)
  defaulted to a date; the default is removed and migration
  `usermanager.0013_usertoken_defaults` clears the dates stored there.

## [v1.4.0] — 2026-11-28 (partner structure: organizations, focal point, projects)

### Added

- **Projects and funding sources**: `Project.kind` (project / funding source —
  financing that belongs to no project), `status` (approved / pending review /
  rejected) and `submitted_by`. Existing projects (e.g. COSO) are approved.
  `Project.objects.usable_by(user)`: approved projects of the user's
  organization plus the ones they proposed that are still pending.
- **"My organization"** for partners (`/investments/my-organization/`):
  members with the focal point, the organization's projects / funding
  sources, a form to **propose** one (pending until the moderator approves
  it), and the **positionings of colleagues** (read-only; a colleague's
  positioning detail is viewable, not editable).
- **Focal point** (`User.is_focal_point`): the person the moderator calls to
  check what the organization submits; one per organization, set by the
  moderator (giving the tag removes it from the other members).
- **Contact details** on accounts (`User.job_title`, `User.phone`), edited on
  the profile page and shown to the moderator (users list, proposals,
  positioning review).
- **Per-need project / funding source in the cart** (optional,
  `PackageFundedInvestment.project`): one select per line, or "assign to
  selected". A **warning** (not a block) when the needs attached to a project
  cost more than its amount. A badge flags needs a colleague of the same
  organization already has in a cart or a positioning.
- `Package.organization`: the partner's organization at submission time, kept
  if they change organization later; used by the staff filters and summaries.
- **Partner management** (`/partners/`): proposed projects / funding sources
  in "Requests" (approve / decline) and a reminder of the positionings
  waiting; a **Users** tab for every account (partners and staff): search,
  role filter, link to an organization or **create one on the fly**, focal
  point tag, enable / disable; organizations can be created with **existing
  projects attached**; a **Projects and funding sources** tab (status, type,
  organization). The bell also counts pending projects.
- Staff positionings: "By project or funding source" summary; the project of
  each need on the review page; the partner's phone on the review page.
- Password confirmation when the moderator creates a partner account.
- `PARTNER_EMAILS_ENABLED` setting (default `False`): partner-flow e-mails
  are ready but not sent until a mail service exists in production; the
  bell is the notification channel. The pending page wording follows it.
- **Documentation** for non-technical readers: `docs/role-partenaire/`
  (`role-partenaire.md`, `role-partenaire.pdf`, screenshots, Graphviz
  diagrams); `build.py` regenerates the diagrams and the PDF from the
  markdown.

### Changed

- **"My profile"** (`/investments/profile`, formerly "User"): for every
  account, name / job title / phone, organization, role badges, and a
  password change that needs no e-mail (Django's password change form; the
  former e-mailed-code flow cannot work without mail). The old investment
  statistics (based on staff packages) are gone. Partners reach it too.
- The cart lists cart lines (need + project) instead of needs; submission no
  longer takes a single project for the whole cart.
- The sidebar shows "Partner" (and "Focal point") as the role of partner
  accounts; "Add to Cart" is translated "Ajouter au panier" (was "Ajouter une
  priorité").

## [v1.4.0] — 2026-11-28 (partner accounts)

### Added

- **Partner role** (`Partenaire` group, created by migration
  `usermanager.0011_partner_roles`; helpers in `usermanager/roles.py`).
  Partners only reach the investments home page, the locality profiles,
  the dashboard (`dashboard-summary/`) and the gallery, read-only, plus their
  cart, their positionings, the Excel exports and their account pages. The
  list of allowed routes lives in `usermanager/partner_access.py` and is
  enforced by `PartnerAccessMiddleware` (403 otherwise). The gallery has no
  bulk (ZIP) download for partners.
- **Sign-up as a partner** (`/register/`): first and last name, email,
  password and an organization chosen from the approved list, or a new one
  proposed for review. The account lands on a **"request pending" page**
  (`/pending/`) instead of a bare 403 until it is reviewed. The person gets a
  "request received" email and the moderator(s) a notification.
- **Organizations**: `status` (approved / pending review / rejected) and
  `submitted_by`; the sign-up form only offers approved ones.
- **Partner management** (`/partners/`, superuser — or legacy
  `is_moderator` — only, sidebar entry "Partner management", bell badge):
  approve / decline (with or without email) account requests, approve /
  decline / merge proposed organizations, manage the list of organizations,
  enable / disable partner accounts and change their organization, and
  **create a partner account directly** (approved at once, with or without
  organization, no email) — e.g. a demo account to show the partner view.
- **Partner cart** (`/investments/my-cart/`): needs added from the home page
  or the profiles' "Priorities" tabs, with filters (search, department,
  commune, sector, funding status), totals, removal, and **submission as a
  positioning** (optional message and project). Needs funded in the meantime
  are left out at submission. The partner and the moderator get an email.
- **Partner positionings** (`/investments/my-positionings/`, detail page):
  status of each submitted positioning and the answer per need; new answers
  are flagged until opened (bell badge).
- **Staff view of the positionings** (`/investments/positionings/`, every
  non-partner account): filters by status (incl. carts not submitted),
  organization, partner and need filters; key figures; three tabs —
  positionings, **needs targeted** (with "only needs targeted by 2+
  partners" and who positioned on each need) and **summaries** by
  organization / sector / department (needs, partners, cost, accepted cost,
  each need counted once per line). The detail page lets the moderator
  accept or decline all or selected needs, with a comment; the partner is
  emailed once every need has an answer. Accepting a positioning does **not**
  change the funding status of the needs.
- **Excel exports**: "Export (Excel)" on the investments page (all results of
  the current filters) and in the "Priorities" tab of the locality profiles
  (same filters). Columns: department → village, need, raising group,
  sector / type, estimated cost, funding status, funder, endorsing groups,
  climate contribution, execution rate; internal ids for staff only
  (`investments/export/xlsx.py`).
- Migration `investments.0033_partner_positionings` (`Package.submitted_at`,
  `partner_note`, `reviewed_at`).
- E-mails of the flow in `usermanager/emails.py` (programme name from
  `PROGRAM_NAME`, absolute links from `FRONTEND_URL_ROOT`), new neutral
  templates `usermanager/templates/email/partner_*.html` and
  `positioning_*.html`. Tests: `usermanager/test_partners.py`.

### Changed

- **Cart only for partners**: cart icon, "Add to cart" buttons (home page,
  profiles) and the cart endpoints are partner-only; staff keep the row
  checkboxes for selection totals. Adding to the cart no longer sets
  `funded_by` on the needs nor requires a project; "select all" now takes the
  results of the current filters (it used to take every unfunded need).
- The menu follows the role (partner: home, profiles, dashboard, gallery,
  my cart, my positionings). The bell shows what the moderator has to review
  (accounts, organizations, positionings) or, for a partner, the new answers.
- Old cart / package / notification / moderator review URLs redirect to the
  new pages; the former views, forms (`InvestmentsForm`,
  `PackageApprovalForm`, `UserApprovalForm`) and templates are removed.
- The "welcome" email sent on every user creation (staff included, from a
  `post_save` signal, with another programme's wording) is gone; the
  package-status email signal (crashed without a project, wrong link) is
  replaced by the explicit submit / review emails.
- The cart counter no longer creates an empty cart for every account on
  every page view.

### Fixed

- The investments Excel export now requires an approved account.
- The gallery ZIP download requires an approved, non-partner account.
- Removed an unused attachment-download route that fetched any URL given in
  its path.

## [v1.4.0] — 2026-11-28 (profile carousel)

### Changed

- **Profile carousel** (village, arrondissement, commune, department,
  country): up to 12 photos instead of 5, ordered like the gallery —
  completed sub-projects first, then in progress, then the community process,
  newest first in each group. It used to take at most 3 completed photos and
  fill with community-process ones. Scanned documents (type "Document", e.g.
  minutes) are no longer shown even when they are images. Photos after the
  second are lazy-loaded. Shared code: `administrativelevels/carousel.py`
  (`CAROUSEL_SIZE`), used by the three profile views and
  `CantonSummaryService.get_carousel_images`.

## [v1.4.0] — 2026-11-28 (locality profiles: single "Priorities" tab)

### Changed

- **One "Priorities" tab** on the arrondissement, commune, department and
  country profiles, first tab of the page. It lists the needs of every village
  below the level, funded or not (the separate "Sub-projects" tab, which showed
  the funded subset of the same rows, is gone), with:
  - a **cascading administrative filter** limited to the profile's subtree
    (country: department → commune → arrondissement → village);
  - sector → type, funding status (incl. "funded — not started"), village
    ranking, endorsed-by group, climate contribution and a title search;
  - totals for the current filters (needs, villages, estimated cost, funded),
    server-side pagination (25 per page) and add/remove-from-cart in place.
  Shared code: `administrativelevels/locality_priorities.py`,
  `LocalityPrioritiesView` (`/administrative-levels/<id>/priorities/`, HTMX
  partial), `shared/locality_priorities.html`. Village profiles are unchanged.
- Removed `CommunePrioritiesMixin`, `CantonPrioritiesMixin`, their partial
  views/URLs/templates and the cart/filter POST handlers of the commune and
  arrondissement detail views (now handled by the shared partial).
- Department and country pages no longer load every investment of the
  subtree into the page (13,572 rows for the country).
- `AdministrativeLevel.label_for_type()`; `Investment.FUNDED_STATUSES`.
- **Filters aligned with the investments page**: funding status, sector, type
  and endorsed-by are select2 multi-selects (OR within a filter). Funding uses
  the same four choices and status mapping as `/investments/`
  (`Investment.FUNDING_FILTER_STATUSES`, now shared): unfunded, funded — not
  started, funded — in progress, funded — completed. The previous single
  "Funded" option matched the `F` status, which no Benin investment has.
- **Profile stats** (`administrativelevels/locality_stats.py`), computed from
  the villages of the subtree on every level: "Needs identified" (with "in X of
  Y villages" above the village level), "Needs funded" (count and amount) and
  total estimated cost replace "Priorities identified", which read
  `identified_priority` — a date never filled, so it showed 0 / 0/848.
  The commune planning card shows the completion of its villages' tasks
  (it read the commune's own tasks: "- %"); its empty phase/activity/task rows
  are gone. The 4th commune tile is "Needs identified" again.
- Population breakdowns that are not recorded (all 0 in the data: young,
  elder, disabilities, …) show "—" instead of 0. The CVD row of the
  arrondissement is hidden when there is none.

### Fixed

- Arrondissement priorities query filtered on the literal type `'Village'`
  and returned nothing on the Benin data (the tab was also commented out).
- Commune population was multiplied by the number of investments per village
  (investments joined in the same aggregate): Kouandé showed 1,752,397 people
  instead of 143,231.
- "Invested capital" in the villages tabs only counted the `FUNDED` status;
  it now counts every funded status (in progress, completed, …).

## [v1.4.0] — 2026-11-28 (Benin level vocabulary)

### Changed

- **Benin vocabulary everywhere in the UI**: "Canton" → "Arrondissement",
  "Prefecture" → "Department" (Département), and the root level ("Region") →
  "Country" (Pays). Source strings and the French catalog are updated; the
  internal names (`CANTON`, `CantonDetailView`, `canton-filter`…) are unchanged.
- The arrondissement profile moves to `/administrative-levels/arrondissement/<id>/`
  (and its `planning-summary/`, `map/`, `priorities-partial/` sub-pages); the
  old `canton/<id>/…` URLs redirect permanently, query string included.
- `AdministrativeLevel.get_hierarchy_labels()` returns the translated level
  name when a stored type matches a known level ("country" → "Pays").
- Filter badges on the investments pages are translated.
- Migration `0036_level_labels_benin` (choice/verbose labels only, no schema change).

### Fixed

- Package, cart and project tables showed the arrondissement under
  "Commune", the commune under "Prefecture" and the department under
  "Region": columns are now Village / Arrondissement / Commune / Department.
- Moderator package review: the level dropdowns were empty and the level,
  sector and category filters raised an error (they queried fields that
  don't exist on `PackageFundedInvestment`, and literal Togo type names).
  They now go through the investment and `type_filter_q`; the village
  dropdown follows the selected arrondissement; the sub-population filter
  only accepts the four known fields. Its "Region" column showed the country.
- Legacy dashboards (`dashboard/forms.py`, waves and sub-projects tables)
  filtered on literal Togo type names and showed the country where the
  department was expected.

## [v1.3.0] — 2026-10-29 (category review page)

### Added

- **Category review page** (`/investments/category-review/`, staff only:
  sidebar entry for `is_staff` accounts, 404 for everyone else). Staff browse
  investments as mobile-first cards (title, raising group — stored in
  `description` —, village/commune, category › sub-category, funding and
  verification badges), filter them (category / sub-category with cascade,
  search in the title, "exclude funded" on by default, to verify / verified /
  all) and fix misclassified ones inline. Everything after the first load is
  HTMX fragments (`investments/views_category_review.py`, templates under
  `investments/templates/investments/category_review/`).
- **Correction rules** (`investments/category_review.py`): moving an
  investment to another sub-category sets its `estimated_cost` from
  `SECTOR_ESTIMATED_COSTS` (same rule as
  `update_investment_estimated_costs_by_sector_bj`) and marks it verified;
  the card offers **Undo**, which restores the exact previous sector and cost.
- **History**: new `InvestmentSectorChange` table (who, when, old → new
  sector and cost, `undoes` for undo entries), written only on corrections and
  never joined by the listing; shown per card on demand and in the Django
  admin (read-only).
- **Verification tracking**: `Investment.category_verified_at` /
  `category_verified_by`. A correction verifies the investment; "Validate the
  N investments shown" verifies the rest of the page in one click (already
  verified ones keep their first verifier). A progress bar shows verified /
  total for the current filters. Migration `0032_category_review`.
- `PageMixin` no longer tracks HTMX fragment requests as Mixpanel page views.

### Fixed

- `static/js/disableOnSubmit.js` disabled the submit buttons of every form on
  submit, assuming a full page reload. HTMX forms (`hx-get` / `hx-post`) swap
  a fragment instead, so their button stayed disabled and the form could not
  be sent twice (category review filters, canton/commune priorities tabs).
  HTMX forms are now skipped.

## [Unreleased] — 2026-10-29 (French translations)

### Fixed

- **French catalog rebuilt.** The 2026-06-19 merge of `develop2` (c94a1fb8)
  left `django.po` uncompilable (duplicates) and, compared with the last good
  `.mo`, had dropped 76 translations still used in the code and degraded 22
  ("Available" → "Pas disponible", lost `%(rank)s` / `%(leaf)s`
  placeholders). The `.mo` had stayed frozen since, so strings added by that
  merge ("Cart", "Cancel", "Back", confirmation dialogs…) showed in English.
  The `.po` is rebuilt from the last good one (573f4af9) plus the entries
  only `develop2` had (`msgcat --use-first`), resynced with the code
  (`makemessages`), its 17 fuzzy and 33 untranslated entries translated by
  hand, and recompiled: 880 translations, none lost or changed against the
  previous `.mo` except the intended fixes.
- `cdd_funnel/templates/_stage_villages.html`: the plural branch of the
  village counter used `{{ counter|intcomma }}` inside `blocktranslate`
  (filters aren't allowed there), so the number disappeared ("villages
  currently at this stage"). Now formatted through a `with` variable.

### Added

- Merge driver for `.po` files (`.gitattributes`,
  `cosomis/scripts/git-merge-po.sh`, enabled per clone with `make setup-git`):
  the current branch's translations win and entries only present on the
  other branch are added. See `CLAUDE.md` § 6.
- `cosomis/tests/test_translations.py`: fails if a `.po` does not compile or
  the committed `.mo` is out of sync.
- `make generate-translations` now ignores `venv/` and keeps source
  locations (it used to scan the virtualenv and strip them).

## [Unreleased] — 2026-10-29 (funding filter)

### Added

- **"Funded — not started" option in `/investments/`' funding-status filter**
  (`funded_not_started` → `Investment.FUNDED_NOT_STARTED`). 1,426 investments
  carry this status (set by `import_new_funded_investments` and, for funded
  new needs, `import_new_needs_bj`) and could not be filtered until now.

### Fixed

- `locale/fr/LC_MESSAGES/django.po` had 3 duplicate entries ("Gallery",
  "All Statuses", "Cantons", identical translations) that made `msgfmt` fail.

## [Unreleased] — 2026-10-29 (performance & security)

### Security

- **`/investments/ajax/datatable/` allowed anonymous writes.**
  `InvestmentModelViewSet` was a full `ModelViewSet` with DRF's default
  `AllowAny` (no `DEFAULT_PERMISSION_CLASSES`): anyone, logged in or not,
  could list, create, update and **delete** investments (verified: anonymous
  `DELETE` → 204). Now a `ReadOnlyModelViewSet` restricted to approved users
  (`usermanager.permissions.IsApprovedUser`, the DRF twin of
  `LoginRequiredApproveRequiredMixin`); the `adm-levels`/`sectors` cascade
  endpoints get the same permission.

### Changed

- **Mixpanel no longer blocks requests.** Each call took ~0.6s from the prod
  VM and `PageMixin.dispatch` made two per page view (four when applying a
  filter: POST + redirected GET). Calls now go through a background thread
  with a bounded queue, a 2s timeout and no retries (library default: no
  timeout, 4 retries); nothing is sent when `MIXPANEL_TOKEN` is empty or
  the `test` placeholder; the user profile (`people_set`) is sent once per
  session; `PageMixin` tracks GET page views only (explicit business events
  such as `PackageSubmitted` are unchanged).
- **`/investments/` DataTable query** uses `.only()` on the rendered columns
  (Postgres sorted ~5KB rows across 5 joined tables, now ~270 bytes) and
  `InvestmentSerializer` lists its fields instead of `'__all__'`. Local
  median for a 10-row page: 56ms → 30ms.
- **Totals** (`results` / `total-results`) are computed in one `aggregate()`
  instead of three queries; the `results` call is skipped client-side when
  nothing is selected (always the case on page load).
- **Admin-level dropdowns** are only rendered when their parent is selected
  (the AJAX cascade fills them otherwise): page HTML 240KB → 109KB, 993 →
  45 `<option>` elements on the Benin dataset.
- Tests: `cosomis/tests/test_mixpanel_tracking.py`,
  `investments/tests/test_ajax_permissions.py`,
  `investments/tests/test_list_performance.py` (query-count guards).

## [Unreleased] — 2026-10-29

### Added

- **Multi-select on every remaining `/investments/` filter**, completing the
  category/sector work below:
  - **Funding status** (`is-funded-filter`): several states OR-ed
    (`project_status__in`), via `InvestmentModelViewSet.FUNDED_FILTER_STATUSES`.
  - **Endorsed by** (`subpopulation-filter`): "endorsed by at least one of the
    selected groups" (OR of `Q(endorsed_by_x=True)`). Today a BJ need is
    endorsed by exactly one group, but the query stays correct if that changes.
  - **Administrative levels** (prefecture → village; the root/region select
    stays single, it is hidden on Benin): ids within a level are OR-ed,
    levels are AND-ed (picking a commune narrows the selected departments to
    it). `FillAdmLevelsSelectFilters` returns the children of every selected
    parent; the page's pre-loaded dropdowns do the same.
- `getlist` template filter (`custom_tags.py`) — string counterpart of
  `getlist_int`, used to pre-select string-valued multi-selects.
- `investments/tests/test_list_filters.py` — first tests for the
  `/investments/` filters (queryset, cascade endpoint, template
  pre-selection, badges, `IndexListView.post()` merge). Replaces the empty
  `investments/tests.py` stub.

### Fixed

- **Clearing a multi-select did not remove its filter.** A `<select multiple>`
  with nothing selected submits nothing, so `IndexListView.post()` kept the
  old value from the URL (affected category/sector since 2026-10-08). Each
  multi-select is now preceded by `<input type="hidden" name="…" value="">`.
- **`subpopulation-filter` was passed straight to `.filter(**{value: True})`.**
  Now restricted to `SUBPOPULATION_FILTER_FIELDS`. `IndexListView.get_queryset()`
  held a dead copy of every filter (it ended in `.none()`) that still raised
  `FieldError` (HTTP 500) on an unknown value — reduced to `.none()`.
- **Filter badges** showed only the last value of multi-valued keys, showed
  the raw field name for "Endorsed by", and never showed admin-level badges
  on Benin (hard-coded Togo `type` strings). They now list every selected
  value, use `type_filter_q`, add the missing canton badge, and hide the root
  badge on single-root datasets.
- Village dropdown pre-load read the misspelt `cantons-filter` key and so
  always listed every village.

## [Unreleased] — 2026-10-08

### Added

- **New-needs sync pipeline (BJ).** Seven read-only management commands
  under `investments/management/commands/` (`extract_new_needs_bj` →
  `match_candidates_against_db_bj` → `match_candidates_against_excel_bj` →
  `apply_capacity_cap_bj` → `categorize_candidates_bj` → `build_review_file_bj`
  → `lock_in_resolved_needs_bj`) take a `synctasks` CouchDB sync and turn it
  into a single arbitrated Excel (`new_needs_review_bj.xlsx`) listing exactly
  which besoins are genuinely new vs. already in the DB under a renamed
  title. Only the eighth command, `import_new_needs_bj`, writes to the
  database — it is the only one meant to run in production, and only
  against the already-arbitrated review file. Full protocol, decision
  thresholds, and known limitations documented in
  `NEW_NEEDS_SYNC_PROTOCOL.md` (now `docs/protocole-synchro-nouveaux-besoins.md`).
- **`config_data/resolved_needs_bj.json` ledger.** Every besoin arbitrated by
  the pipeline above (whether created, already-in-DB, or excluded) is keyed
  by a stable `no_sql_id` (`<couchdb_doc_id>:<sub_component>:<ranking>`).
  `extract_new_needs_bj` consults it and skips anything already resolved, so
  a repeat `synctasks` sync never re-surfaces the same besoins for
  arbitration — this was the main point of building the ledger.
- **Multi-select on `/investments/`'s Sector/Category filter.** The
  `category-filter` and `sector-filter` `<select>` elements are now
  `multiple` (select2 already auto-initializes every `<select>` on the page
  via `base.html`, so no new JS library work was needed). Picking several
  categories unions their sectors in the cascading dropdown and filters the
  DataTable/totals on `sector__id__in=`/`sector__category__id__in=` instead
  of an exact match.
  **Admin-level filters (région → village) are NOT yet multi-select** — this
  was deliberately scoped to category/sector first. To extend: the pattern
  to replicate is `getlist_int` (new filter in
  `administrativelevels/templatetags/custom_tags.py`) for template
  pre-selection, `__in` filtering in `InvestmentModelViewSet.get_queryset()`
  (investments/ajax_views.py), a union-by-multiple-parents rewrite of
  `FillAdmLevelsSelectFilters` (ajax_views.py:20-47, mirrors the
  `FillSectorsSelectFilters` fix), and reading `select_input.val()` (not
  `.find(":selected").val()`) plus `traditional: true` on the `$.ajax` call
  in `change_adm_levels_selects` (investments/templates/investments/list.html)
  the same way `change_sectors_selects` was fixed. `IndexListView.post()`'s
  querystring merge (views.py) and the `selected_investments_data_querystring`
  build (views.py) already handle multi-valued keys generically — no further
  change needed there for the admin-level extension.

### Changed

- **`IndexListView.post()` (investments/views.py) rewritten.** The old
  GET/POST querystring-merge logic iterated `QueryDict.items()`, which only
  ever returns the *last* value for a multi-valued key — any multi-select
  filter would have been silently collapsed to one value on every filter
  submission. Rewritten to `setlist()` each submitted key's full value list
  against a copy of the existing GET querystring, correctly preserving
  filters from the page's *other* independent filter forms untouched.
- **`selected_investments_data_querystring`** (views.py) now built with
  `QueryDict.urlencode()` instead of a manual `.items()` join — same
  multi-value fix, needed so the DataTable's own ajax URL and the totals
  endpoints' URLs carry every selected category/sector id.
- **Gunicorn (`run.sh`)**: `--workers 4` alone → `--workers 4 --worker-class
  gthread --threads 4 --timeout 60`. The default 30s sync-worker timeout was
  the likely cause of the intermittent "DataTables warning: Ajax error" on
  `/investments/` reported in prod (see Fixed).
- **`DATABASES['default']['CONN_MAX_AGE'] = 60`** (cosomis/settings.py),
  hardcoded (not an env var, per team preference) — `/investments/` alone
  fires 3 near-simultaneous queries per page load, each previously opening a
  fresh DB connection.
- **`/investments/` DataTable no longer double-fetches on page load.**
  `list.html` used to let DataTables auto-fetch on init, then immediately
  mutate the ajax URL and call `table.ajax.reload()` to inject `project_id`
  — firing the heaviest query twice every time. `project_id` is now injected
  via an `ajax.data` callback instead, so the one automatic initial fetch
  already carries it.
- Reviewed `update_investment_estimated_costs_by_sector_bj` — it
  unconditionally overwrites `estimated_cost` for every `Investment`
  regardless of funded status. Confirmed with the user this is intentional
  (team wants costs uniformized by sector across funded and unfunded
  investments alike) — left as-is, not a bug.

### Fixed

- **`/investments/` DataTable column `administrative_level__type_with_...` (index 2) could 500.**
  It's wired as orderable but maps to a `SerializerMethodField`, not a real
  model field/relation — sorting by it raised an uncaught `FieldError`.
  Marked `'orderable': 'false'` in `investments/views.py`.
- Root-caused the intermittent prod "DataTables warning: Ajax error" on
  `/investments/` to gunicorn's default 30s timeout + 4 sync workers + no DB
  connection reuse, under the load of 3 near-simultaneous AJAX calls per
  page load (DataTable list + two totals POSTs). Addressed via the Gunicorn/
  `CONN_MAX_AGE`/double-fetch changes above; nginx-side `proxy_read_timeout`
  still to be confirmed against real VM logs (nginx config lives outside
  this repo, directly on the VM — the `.ebextensions/` folder here is
  Elastic Beanstalk leftovers and does not reflect the actual manual
  Docker-on-VM deployment).

## [Unreleased] — 2026-05-17

### Added

- **Live summary card on `/administrative-levels/search/`.** Selecting any level
  in the cascading filter (or a leaf radio) now fades in a sticky card on the
  right with the entity's name, type badge, ancestor breadcrumb, direct-child
  count using the dataset's own next-level vocabulary (e.g. "10 Arrondissements"
  on Benin, "10 Cantons" on Togo), total descendant villages, **total
  population** rolled up across the subtree, **total priorities**
  (`investment_status = PRIORITY`), **projects funded**
  (`project_status != NOT_FUNDED`), identified-priority date, coordinates and
  code where available, and an "Open *<type>* profile" CTA that links to the
  correct detail page (`AdministrativeLevelSummaryAjaxView` at
  `administrativelevels:utils:administrative_level_summary`).
- **`AdministrativeLevel.get_hierarchy_labels()`** classmethod that walks one
  branch root → leaf and returns the dataset's actual level names. Drives the
  search-page form labels, select2 placeholders, and "Choice the X in Y" /
  "Open X profile" copy.
- **Skeleton-shimmer loading affordances on `/investments/`.** The six metric
  cards (available + selected totals) render animated placeholders instead of
  static `0` / `0 FCFA` until the AJAX totals resolve, and refreshes (filter
  change, select-all, checkbox toggles) re-paint skeletons in `beforeSend`.
- **Centered DataTable overlay on `/investments/`.** Replaces DataTables'
  built-in corner "Processing…" badge with a 44 px spinner + "Loading
  investments…" copy, wired to the `processing.dt` event.

### Changed

- **Breadcrumb tag (`adm_breadcrumb`) is name-agnostic.** Was looking up the
  detail URL by `item.type` against the Togo English constants — every
  ancestor link broke on the Benin dataset. Now maps each ancestor to one of
  five fixed routes (`region_detail` → `village_detail`) by position in the
  parent chain. Works for any dataset whose hierarchy uses different
  terminology and survives shorter chains (e.g. canton-rooted pages).
- **Search page (`/administrative-levels/search/`) revamp.** Two-column layout
  with cascading filters and village radios on the left, sticky summary card
  on the right; the search box moved into the left card body; per-row "Check"
  buttons removed (the card's CTA replaces them). The "Choice the village in
  canton" heading and "See village" button now use `blocktranslate with` so
  they reflect the dataset's leaf and parent-of-leaf labels.
- **`VillageSearchForm`.** `region` queryset is now `parent__isnull=True`
  (top-level entities, name-agnostic) instead of `type="Region"` (the original
  matched 0 rows on Benin). `prefecture`/`commune`/`canton` start as
  `objects.none()` since the cascading AJAX populates them at runtime. Added
  `hierarchy_labels=` constructor kwarg so the view can override the four
  field labels with the dataset's actual names.
- **`AdministrativeLevelSearchListView` & `AdministrativeLevelsListView`
  queryset.** Both `get_queryset()` methods now filter `type__iexact=` instead
  of `type=`, and added `order_by("name")` to silence
  `UnorderedObjectListWarning` and stabilise pagination.

### Fixed

- **Search page returned empty results on the Benin dataset.** The view
  filtered `type="Village"` while the data stores `"village"` (lowercase) — 0
  matches. Fixed by switching to `type__iexact` in both list views.
- **Cascading region dropdown was empty on Benin.** Same root cause in the
  `VillageSearchForm.region` queryset; switched to `parent__isnull=True`.
- **Redundant "Villages" row on arrondissement-level summary cards.** Hidden
  when the direct-children row already represents villages
  (`next_level_label == "Village"`).

### Developer

- Added `venv/` to `cosomis/.gitignore`.
