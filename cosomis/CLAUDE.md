# CLAUDE.md — guidance for AI sessions in this repo

This file orients Claude (and humans) before touching the code. Skim it before
proposing changes. For local setup, see [README.md](./README.md). For change
history, see [CHANGELOG.md](./CHANGELOG.md).

## What this project is

A Django 4.1 web app for managing community-driven development data:
administrative hierarchies (country → … → village), investment proposals
("priorities"), funding packages, planning cycles, and per-canton/commune
profiles. Deployed against multiple country datasets — currently Togo and
Benin — that share schema but **not** vocabulary.

## Workspace layout

You'll usually be in `cosomis/` (the Django project root, where `manage.py`
lives). Anything above that is a thin GitLab-template shell.

```
cosomis/
├── administrativelevels/   # Hierarchy, search, profiles, maps
│   └── views/              # one module per theme (search, profiles, priorities, projects, attachments)
├── authentication/         # Login flows
├── cdd_funnel/             # CDD funnel views
├── cosomis/                # settings, root URLs, shared mixins/services
├── dashboard/
├── investments/            # Investments, packages, cart, moderator/investor
├── usermanager/            # Custom User + Organization
├── utils/
├── static/AdminLTE/        # Theme + plugins (Bootstrap 4 era)
├── locale/{en,fr}/         # i18n catalogs
├── templates/layouts/      # base/head/navbar/sidebar
└── requirements.txt
```

## Stack quick reference

- **Django 4.1.1** — pinned for the rest of the stack; do not bump casually.
- **Python 3.11** — the only interpreter the pinned `numpy==1.23.3` /
  `pandas==1.5.0` build for. 3.12/3.13 fail.
- **PostgreSQL 16** in production; SQLite locally if `env=dev`. The dev dump
  is custom-format and restores via `pg_restore` (see README).
- **Custom user model** `usermanager.User` (`AbstractUser` subclass) with
  `USERNAME_FIELD = "email"` — `createsuperuser` and `Client.login()` both
  take `email=...`, not `username=...`.
- **Frontend** is jQuery + Bootstrap 4 + AdminLTE + select2 + DataTables.
  Newer code mixes in **HTMX** (`django_htmx` in `INSTALLED_APPS`,
  `HtmxMiddleware` in `MIDDLEWARE`) — prefer it for new fragment-swap UX over
  hand-rolled jQuery `$.ajax`.
- **i18n** is mandatory: every user-facing string goes through `{% translate %}`
  / `gettext_lazy` / `blocktranslate`. URLs are language-prefixed (`/en/…`,
  `/fr/…`). Run `make generate-translations` after adding strings.

## Conventions that bite if you ignore them

### 1. Administrative-level `type` strings are dataset-specific

`AdministrativeLevel.type` is **not** a fixed vocabulary. Each country dump
labels the same logical level differently:

| Depth | Togo seed | Benin dump |
| --- | --- | --- |
| Root (0) | `Region` | `country` |
| 1 | `Prefecture` | `département` |
| 2 | `Commune` | `commune` |
| 3 | `Canton` | `arrondissement` |
| Leaf (4) | `Village` | `village` |

Casing differs too (`Village` vs `village`). The model exposes the right
primitives — **use them, never hard-code a literal**:

- `AdministrativeLevel.matches_type(stored, canonical)` — case-insensitive,
  alias-aware boolean test.
- `AdministrativeLevel.type_filter_q(canonical, field="type")` — `Q()`
  expression for ORM filters that matches every alias.
- `AdministrativeLevel.aliases_for(canonical)` — raw alias tuple.
- `is_village()`, `is_canton()`, `is_commune()`, `is_prefecture()`,
  `is_region()` — instance helpers.
- `AdministrativeLevel.get_hierarchy_labels()` — returns the dataset's own
  level names root-first, for UI labels.
- `TYPE_ALIASES` (on the model) — the canonical alias map; extend here when
  onboarding a new country.

For things that aren't a "which type is this" question but a "which level
is this in the hierarchy", **prefer position-based logic** (walk parents to
get depth, then map to one of the five fixed routes). The breadcrumb tag
and the summary-card detail-URL resolver both do this.

**Past incidents** caused by hard-coded type strings, all fixed:

- `adm_breadcrumb` rendered every ancestor as plain text on Benin because
  `url_map.get(item.type)` missed (`'Village'` vs `'village'`,
  `'Canton'` vs `'arrondissement'`).
- `AdministrativeLevelSearchListView.get_queryset` filtered `type='Village'`
  and returned zero rows on Benin.
- `VillageSearchForm.region` queryset was empty for the same reason.

### 2. `.env` lives at `cosomis/cosomis/.env`

`settings.py` calls `env.read_env()` with no args; `django-environ` resolves
the path relative to the file calling it, so the `.env` must sit **next to
`settings.py`**, not at the project root. The repo `.gitignore` covers both
locations.

### 3. The investments page uses server-side DataTables

`/investments/` builds a DataTable in JS using `datatable_config` from the
view, with `serverSide: true` and AJAX-loaded totals. Two totals AJAX calls
fire on load (`init_total_values`, `sum_subprojects`); both now paint
skeleton placeholders in `beforeSend` rather than leaving stale `0`s on
screen. If you add metrics, follow the same pattern (skeleton in
`beforeSend`, real value in `success`, `—` in `error`).

### 4. Don't write multi-line `{# ... #}` template comments

Django only supports single-line `{# ... #}`. Use `{% comment %}…{% endcomment %}`
for anything longer. (Multi-line `{# ... #}` renders as literal text in the
output, which already shipped to a user once.)

### 5. Custom user model is email-keyed

```python
User.objects.create_superuser(email="x@y.com", username="x", password="…")
# In tests: Client().login(email="x@y.com", password="…")
```

### 6. Translation catalogs (`locale/fr/LC_MESSAGES/django.po` / `.mo`)

A line-based merge of `develop2` once broke the French catalog: duplicate
entries made `msgfmt` refuse the file, the committed `.mo` silently froze,
and reviewed translations were overwritten. Rules:

- **Run `make setup-git` once per clone.** It registers the merge driver
  declared in `../.gitattributes` (`scripts/git-merge-po.sh`): on merge, the
  **current branch's translations win** and entries that only exist on the
  other branch are added — no duplicates, no overwritten translations. The
  `.mo` keeps the current branch's version and must be recompiled.
- GitHub's merge button does **not** run custom drivers: merge branches that
  touch the `.po` locally.
- After any merge or string change: `make generate-translations`, then
  review new/`fuzzy` entries **one by one** — never strip `#, fuzzy` in bulk
  (that is how "Available" became "Pas disponible").
- `cosomis/tests/test_translations.py` fails if a `.po` does not compile or
  the committed `.mo` is out of sync with it.

### 7. Partner accounts are whitelisted, not blacklisted

Accounts in the `Partenaire` group (`usermanager/roles.py`: `is_partner`,
`can_moderate`) only reach the routes listed in
`usermanager/partner_access.py` (`PartnerAccessMiddleware` answers 403 for
everything else). **A new page is hidden from partners until you add its
route name there** — add it only if partners should see it, and keep write
actions out of their reach server-side, not just in the template.

- Only partners have a cart (`investments/cart.py`); staff browsing never
  creates a `Package`.
- A submitted cart is a *positioning*: accepting it records the agreement,
  it never changes `Investment.project_status` / `funded_by` (funding stays
  driven by the staff imports).
- Moderation (accounts, organizations, positionings) = superuser or legacy
  `is_moderator` (`can_moderate`), at `/partners/` and `/investments/positionings/`.
- Account / positioning e-mails go through `usermanager/emails.py`
  (`send_html_email`), never from model signals. They are off unless
  `PARTNER_EMAILS_ENABLED` (no mail service in production yet).
- An organization has partners (one `is_focal_point`, set by the moderator)
  and projects / funding sources (`Project.kind`, `Project.status`); a cart
  line may carry one (`PackageFundedInvestment.project`, optional).
- **When partner features change, update `docs/role-partenaire/role-partenaire.md`**
  (non-technical guide, history table at the end) and rebuild the PDF with
  `docs/role-partenaire/build.py`.

### 8. `Investment.objects` hides covered needs

A need already delivered by a funded sub-project (typically the market
rehabilitation of its arrondissement, sub-component 1.2a) has
`project_status = Investment.COVERED` and `covered_by` = that sub-project.
The **default manager `Investment.objects` excludes them**, so every list,
total, dashboard and partner cart ignores them without extra filtering.

- Use **`Investment.all_objects`** where covered needs must be seen: the
  admin (already done), **every management command** (imports dedupe on
  `no_sql_id` — with `objects` they would re-create covered needs), and the
  village profile (lists them as "Couvert par le sous-projet de …").
- They are marked / reverted by `mark_covered_needs_bj` (`--revert`).

### 9. New needs wait outside `Investment`

`NewNeed` holds the needs found by `sync_edcc` until a staff member decides
(`investments/new_needs.py`). Never count or list the pending ones anywhere but on their
page, and never delete a decided one: it is what stops the need from coming back.

## How work usually ships

- **Benin deployment: `benin-main` is the reference branch.** For every task,
  branch `benin/<type>-<topic>` from `benin-main` (one topic per branch), run
  the tests and `makemigrations --check`, update `CHANGELOG.md`, then
  `git merge --no-ff` into `benin-main`. Full procedure (and how to bring in
  changes from `main` / `develop2` without resurrecting removed code):
  `docs/workflow-branches.md`.
- `main` / `develop2` are the shared multi-country branches; don't work on
  them directly for Benin.
- Code removed on purpose is listed in `docs/code-supprime.md`;
  `tests/test_removed_code.py` fails if a listed file comes back.
- Commits use Conventional Commits style: `feat(scope): …`, `fix(scope): …`,
  `i18n: …`, etc. See `git log` for examples.
- Management commands kept for Benin, by use: `docs/commandes-gestion.md`
  (add a line there when you add one).
- Production deployment (Docker Hub image + VM): `docs/deploiement-prod.md`.
  Keep its "next version" section (migrations, variables, post-deploy steps)
  up to date as work lands, and never write secret values in it.

## External integrations to know about (mostly stubbed locally)

`settings.py` reads many env vars with no defaults — locally these point at
`example.invalid` / placeholders and the calling code swallows the resulting
exceptions:

- **Mapbox** (`MAPBOX_ACCESS_TOKEN`) — maps fall back gracefully if blank.
- **eDCC** (`EDCC_*`) — the facilitators' work, read every night by `sync_edcc`
  (`administrativelevels/edcc.py`, `edcc_sync.py`). It must never write what the
  portal adds afterwards: see `docs/commandes-gestion.md`.
- **CouchDB** (`NO_SQL_*`) — the former source, still read by
  `1_syncvillagegeneral_bj` and `extract_new_needs_bj` through `no_sql_client.py`.
- **S3** (`S3_*`) — `DEFAULT_FILE_STORAGE` is S3-backed; locally uploads
  will fail. Most flows don't touch uploads.
- **Mixpanel** (`MIXPANEL_*`) — `Error tracking event: Mixpanel error: $token,
  missing or empty` in logs is benign.
- **GRM** (`GRM_*`) — the administrative-level detail view tries to fetch
  complaints; expect `Error fetching data from GRM API: …` in the log.
- **MIS** (`MIS_*`) — similar.

These shouldn't block local development; if your task needs one of them, set
the corresponding env var.

## Testing the UI

There is no headless E2E suite wired up for this app. After a change, hit the
affected page with `Client().login(email=…)` + `c.get(…)` from
`manage.py shell` to confirm status codes and rendered fragments. For browser
verification, use the dev server and check the actual page — type-coupling
bugs surface only against a real dataset.

## When you're unsure

- Figures of a locality (population, needs, planning completion, photos,
  village coordinates, children stats) come from
  `administrativelevels/locality.py` (`Locality(level)`), which walks the
  subtree once. Don't re-walk parents / children in a view or a service.
- Read the model first — many methods (`is_village()`, `get_villages_coordinates()`,
  `type_filter_q()`) already exist.
- Check `administrativelevels/templatetags/custom_tags.py` for existing
  template-tag patterns before adding a new one.
- Default to **position in hierarchy** over **type string** for any logic
  that conceptually means "what level is this".
