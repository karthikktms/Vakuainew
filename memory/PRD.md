# Product Requirements — Finvault Treasury OS

## Original Problem Statement
> Build an app for corporate customers which manages fixed deposits, loans and their related transactions like principal amount transactions, interest, accruals and currency exchanges and the revaluation of mark-to-market. Also need option for maintaining bank accounts and importing bank statements and performing reconciliation with system transactions.

## Architecture
- **Backend**: FastAPI (single `server.py`) + Motor (MongoDB async) + PyJWT + bcrypt + Pydantic v2
- **Frontend**: React 19 + React Router v7 + Tailwind + Recharts + Phosphor Icons + Shadcn primitives (for future use)
- **Auth**: JWT (custom email/password), token in httpOnly cookie AND localStorage (Bearer header)
- **Design**: Swiss / High-Contrast monochrome with Klein Blue (#0020C2) actions and Signal Red (#DC2626) for negatives. Cabinet Grotesk + Satoshi + JetBrains Mono.

## User Personas
- **Treasury Manager (admin)** — books FDs/loans, posts accruals, runs MTM, reconciles bank statements.
- **Operations Analyst** — uploads statements, accepts/rejects auto-match suggestions.
- **CFO / Reviewer** — reads dashboard KPIs, audit ledger.


## Implemented (Feb 2026 — fork: strict three-colour marketing refresh)
- **Marketing palette lockdown — Navy / Gold / Green only (Feb 2026)** — Removed the entire pastel band system (`#F9F3EA`, `#ECF1E6`, `#E6ECF6`, `#F4EBE0`, `#F1EAF1`, `#E4EFEB`, `#FFFDF7`) and the old gold `#9B7B2E` / indigo `#0020C2` across every marketing surface. New palette is strictly:
  - Navy `#0B1E3F` (primary ink, dark bands, primary CTAs)
  - Gold `#C8A24B` (italic accents, eyebrows, hover state, brand pill icons)
  - Green `#1F6B4A` (status dots/badges only)
  - White (neutral surface)
- **Files touched**: `components/marketing/editorial.jsx`, `components/marketing/MarketingLayout.jsx`, `components/marketing/DemoModal.jsx`, `pages/marketing/HomePage.jsx`, `pages/marketing/ProductsPage.jsx`, `pages/marketing/UseCasesPage.jsx`, `pages/marketing/PartnersPage.jsx`.
- **Copy & component removals** (per user-uploaded reference doc):
  - Removed top "Deploy Vakuai on your cloud of choice" cloud-host strip from `MarketingLayout`.
  - Removed "The Only AI for your organization" tagline (logo subtitle + hero badge + footer); replaced with "AI for finance".
  - Removed "Watch 90s Tour" link and "Get the deck" button from HomePage hero (DeckDownloadModal import dropped).
  - Replaced "SAP S/4HANA" with "Oracle EBS" in HomePage `INTEGRATIONS` list and `HeroNetwork` orbit chips.
- **New "Companies are using Vaku AI for…" section** — navy band on HomePage with an 8-card grid covering Reconciliation, Month-End Close, FP&A Forecasting, AP Automation, AR Collections, Variance Analysis, Document Intelligence, Compliance Monitoring. Each card has a gold icon pill and a green "LIVE" status dot.
- **Verification**: lint clean on `pages/marketing` and `components/marketing`; screenshots captured for `/`, `/products`, `/use-cases`, `/partners` — three-colour palette confirmed end-to-end.


## Implemented (Jun 2026 — fork)
- **Telecom Dashboards → DB-backed Real-Data Endpoints (Feb 2026)** — Replaced the 4 hardcoded mock-data Telecom endpoints with DB-backed, tenant-scoped collections:
  - New collections: `telecom_finance_bss`, `telecom_revenue_assurance`, `telecom_spectrum`, `telecom_slicing` — each carries `{tenant_id, kpis/summary/..., is_seed, updated_at, updated_by}`.
  - **Seed-on-first-read**: first GET for a tenant auto-seeds the realistic baseline payload so the UI is never blank on day one.
  - **Admin PUT endpoints** (`PUT /api/telecom/{key}` where key ∈ `finance_bss|ra|spectrum|slicing`): admins (or `product_admin`) replace the tenant's full payload with a JSON body. Wire BSS / network / spectrum pipelines to POST here, or edit via the Vakuai Database Explorer.
  - Response shape now includes `source: "seeded" | "live"` and `as_of` timestamp — the frontend `Callout` flips between the amber "Seeded baseline data" message and a blue "Live tenant data — last updated …" message accordingly.
  - **Tests**: new `tests/test_telecom_db.py` with 5/5 passing tests covering seed-on-first-read, PUT round-trip flipping `source` to `live`, unknown-key 404, empty-payload 400, and all 4 GET endpoints.

- **Inner Marketing Pages Editorial Polish (Feb 2026)** — Extended the cinematic editorial style from the homepage to `/products`, `/use-cases`, and `/partners`. Created a shared module `components/marketing/editorial.jsx` exporting reusable primitives: `fadeUp`, `stagger`, `Reveal`, `Overline`, `EditorialHero` (full-bleed navy hero with ambient gold/blue glows + serif H1 with italic gold accent), `SectionHeader`, `GlassCard`.
  - **ProductsPage**: Editorial hero + stacked rounded-glass capability cards with `Check` bullets + glass suite grid + 3-step "How Vaku works" cards + cream "See it run on *your data*" CTA.
  - **UseCasesPage**: Editorial hero + sticky left-nav with gold active-state + dark accordion with serif chapter titles + gold-numbered overlines + glass stat cards with massive serif gold numerals + cream CTA.
  - **PartnersPage**: Editorial hero + ERP integration glass cards + alliance program tiers + high-contrast cream application section with elevated rounded form card.
  - ProductTourPage left intact — it was already on the dark navy palette with a bespoke 90s slideshow that we don't want to disturb.
  - All `data-testid`s preserved (verified by lint + screenshots). Framer-motion reveals on every section using the cinematic `[0.22, 1, 0.36, 1]` easing.

- **Marketing Landing Page Redesign (Feb 2026)** — Reworked `pages/marketing/HomePage.jsx` from a flat two-column hero into a cinematic Isha-inspired editorial layout, per the design subagent's blueprint at `/app/design_guidelines.json`.
  - **Tagline**: removed all "powered by DigiTrans" copy from the logo subtitle, footer, hero badge, and Partners page. New tagline: "The Only AI for your organization" (short form in nav + hero badge) / "The Only AI for your organization, across applications, departments, integrations, reporting and analytics" (long form in hero body + footer).
  - **Hero**: full-bleed cinematic Unsplash background with multi-stop overlay + soft gold ambient glow, 1.12→1.0 scale-in animation, large Cormorant Garamond serif H1 with italic gold "Start speaking." accent, gold pill CTA "Book a Demo" with hover-lift shadow.
  - **Integrations strip**: `react-fast-marquee` of 7 ERP labels with gold-on-hover.
  - **Stats band**: three massive (`clamp(4rem,9vw,8rem)`) serif gold numerals with editorial section headline.
  - **Capabilities**: bento grid (`col-span-7`/`col-span-5`/`col-span-4`×3) of dark glass cards with gold icon pills + royal-blue glow on hover.
  - **Use Cases**: sticky-scrollytelling layout — left col holds an elegant finance-team image with gradient overlay, right col scrolls 6 scenarios with gold numbered overlines + serif headings + gold left-border.
  - **Pricing teaser**: high-contrast cream section with massive serif "See payback in *months*."
  - **Trust/Security**: new section with 3 capabilities (AES-256, audit trails, human-in-the-loop).
  - **Motion**: every section uses `framer-motion` `whileInView` reveals with stagger (`0.8s` duration, `[0.22, 1, 0.36, 1]` easing).
  - New deps: `framer-motion`, `react-fast-marquee`. New font: Cormorant Garamond (Google Fonts, mapped to `font-serif` in `tailwind.config.js`).


- **Vakuai Database Explorer (Feb 2026)** — New product_admin-only page (`/admin/database`) that surfaces every Mongo collection in the system as a tenant-scoped, searchable browser.
  - **Backend** (`/app/backend/routes/vakuai_db.py`):
    - `GET /api/vakuai-db/collections` — every collection with `{group, label, total_rows, tenant_rows}`. Grouped into ERP Agents / Telecom Solution / Treasury / Admin / Other via `COLLECTION_META`. `product_admin` can override scope via `?tenant_id=`.
    - `GET /api/vakuai-db/tenants` — distinct tenant_id values across `users` + sampling of data collections (product_admin only).
    - `GET /api/vakuai-db/collections/{name}/schema` — sampled top-level fields with type names.
    - `GET /api/vakuai-db/collections/{name}/rows?tenant_id&limit&skip&q` — paginated rows; `q` searches every string field via regex. Tenant override **forced back to caller's own tenant_id** for non-product_admin to prevent cross-tenant leaks.
    - Hides `erp_attachments` (binary), `lookup_cache`, and all `system.*` collections.
    - Special-cases `users` / `user_oracle_profile` / `currencies` / `fx_rates` etc. which don't carry `tenant_id`.
  - **Menu** (`erp_agents.py`): Added `vakuai_db` to `MENU_CATALOG` (product_admin_only). `_init_db` backfills it onto existing product_admin users via `$addToSet`.
  - **Frontend** (`VakuaiDataExplorerPage.jsx`):
    - Left sidebar lists collections grouped by domain with per-collection row counts (`tenant_rows/total_rows`).
    - Tenant filter dropdown (product_admin only) showing every known tenant.
    - Schema chip strip + paginated row browser (25/page) with first/prev/next/last buttons.
    - Cross-field search input + per-row JSON expander.
  - **Sidebar** (`AppLayout.jsx`): Added "Vakuai Database" entry inside the Admin Console group (gated by `canSee("vakuai_db")`).
  - **Tests**: `/app/backend/tests/test_vakuai_db.py` — 6 cases passing (list, tenants RBAC, tenant scope enforcement, 404, schema, non-pa filter forcing).

- **Main Menu Access Control + Invite/Role Management (Feb 2026)** — Product admins can now control which top-level sidebar groups each user sees, change their role inline, and invite/delete users from one place. Tenant filter on the user list was dropped so product_admin sees **all users across all tenants** (they are the SaaS owner).
  - **Backend** (`/app/backend/routes/erp_agents.py`):
    - `MENU_CATALOG` constant (5 groups: admin, erp_agents, finance_efficiency, telecom, treasury) + `default_menus_for_role(role)` helper.
    - `GET /api/erp-agents/menu-catalog` — catalog + role-aware defaults.
    - `GET /api/erp-agents/admin/users` — returns **all** users (sorted by created_at desc) with allowed_menus + Oracle profile + overrides.
    - `PUT /api/erp-agents/admin/users/{id}/menus` — replace allowed menus, filters unknown keys, product_admin always retains `admin`.
    - `PUT /api/erp-agents/admin/users/{id}/role` — change role; auto-adds `admin` menu when promoting to product_admin and strips it when demoting; blocks self-demote.
    - `POST /api/erp-agents/admin/users` — invite user with email/name/password/role/company; rejects duplicates; persists role-default menus.
    - `DELETE /api/erp-agents/admin/users/{id}` — delete user + cascade their `user_agent_overrides` and `user_oracle_profile`; blocks self-delete.
    - Tenant cross-checks on agent-override + menu setters removed (product_admin owns all tenants).
    - `_init_db` backfills `allowed_menus` on legacy users; seeds + register set role-appropriate defaults.
  - **Frontend** (`UsersAccessPage.jsx`):
    - Live search by email/name/company/role + "X of Y users" counter.
    - Inline **role picker** (color-coded select) per row.
    - **"Invite User"** button → modal (email/name/password/company/role) with inline error handling.
    - **Trash icon** per row with confirm-then-delete.
    - Drawer retains the existing "Main Menu Access" + "Per-Agent Overrides" sections.
    - `AppLayout.jsx` gates each sidebar group via `canSee(key)` with permissive fallback for legacy users.
  - **Tests**: `/app/backend/tests/test_user_menus.py` — 8 pytest cases (catalog, role guards, cross-tenant listing, invite→role→demote→delete flow, self-delete block, admin-role-cannot-invite). All passing.

- **Telecom Solution menu + 4 new sub-pages (Feb 2026)** — Renamed the "Asset Lifecycle" sidebar group to "Telecom Solution" (Broadcast antenna icon) with 2 sub-sections: **AI Insights** (4 new pages) + **Asset Lifecycle (ALM)** (the existing 12 links).
  - **Backend** — new `/app/backend/routes/telecom.py` with 4 mock GET endpoints returning realistic GCC-telco demo data:
    - `GET /api/telecom/finance-bss/kpis` — Oracle Fusion GL × BSS revenue join (ARPU, Billed vs Recognised, Unbilled AR, segment breakdown)
    - `GET /api/telecom/revenue-assurance/alerts` — 6 leakage alerts (Unbilled CDRs, Roaming, SIP minutes, etc.) with severity tones + AED 184K total leakage
    - `GET /api/telecom/spectrum/licences` — 6 spectrum licences (700 MHz / 1800 / 2100 / 3.5 GHz / 26 GHz mmWave + KSA CITC) with band/tech/renewal/utilisation
    - `GET /api/telecom/slicing/billing` — 7 active 5G slices (eMBB / URLLC / mMTC / Custom) for Etisalat / ADNOC / DEWA / Expo 2030 / RTA / Smart Dubai / Etihad — per-slice revenue + SLA tracking
    - Registered via `_safe_register("telecom", …)` in `server.py`
  - **Frontend** — single file `/app/frontend/src/pages/telecom/TelecomPages.jsx` exporting `FinanceBssPage`, `RevenueAssurancePage`, `SpectrumPage`, `SlicingPage`. Each page: PageHeader, 4 KPI cards, sortable table with the mocked data, and a coloured callout banner (amber/blue/purple). Routes wired in `App.js` under `/telecom/*`.
  - **Sidebar**: ALM group renamed to "Telecom Solution" with two sub-section labels ("AI Insights" + "Asset Lifecycle (ALM)") and 4 new nav links (testids `nav-telecom-finance-bss`, `nav-telecom-ra`, `nav-telecom-spectrum`, `nav-telecom-slicing`).
  - Verified: all 4 endpoints respond OK, all 4 page titles render via testid, sidebar shows the new structure exactly as designed.


- **ALM Geo · Live GPS + Linear Assets for Telecom (Feb 2026)** — Extended the Asset Lifecycle Management suite to track real-world location.
  - **Backend** (`routes/alm.py`):
    - New `GeoPoint` Pydantic model (`latitude, longitude, accuracy_m, captured_at, source ∈ {manual|device_gps|import|survey}`).
    - `ALMAssetIn` extended with `asset_form: 'point'|'linear'` + `coords` (for point assets like towers/cabinets/generators) + `start_coords/end_coords/route_coords/length_m/span_label` (for linear assets like fiber spans/cable trenches/pipelines/water mains).
    - **3 new endpoints**: `PUT /api/alm/assets/{id}/geo` (push a fresh fix — used by mobile techs; writes an audit row in `alm_geo_history`), `GET /api/alm/assets/{id}/geo-history`, `GET /api/alm/assets-map` (returns only geo-tagged assets, shaped for a map renderer).
  - **Frontend**: new page `/alm/map` (**Live Asset Map** sidebar entry under Asset Lifecycle). Uses `react-leaflet` + OpenStreetMap tiles. Point assets render as blue pins (towers); linear assets render as gold polylines (fiber spans, etc.) with start/end markers. Click any pin to see asset_tag/status/coords + a "Push fresh fix" button that calls `navigator.geolocation.getCurrentPosition` and PUTs the result. Filter buttons (All / Pins / Spans) + Refresh. Right-side list of every geo-tagged asset with km length for linear ones.
  - **Tests** — 6 new pytest in `tests/test_alm_geo.py`: point asset stored with coords, linear asset stored with start/end/length, PUT geo writes audit history, empty body 400, unknown asset 404, `/assets-map` filters out non-geo-tagged. **6/6 PASS**.
  - **Live-verified**: created TWR-001 (point, Dubai) + FIBER-SPAN-007 ("Burj Khalifa MDF → Etisalat Junction", 3.85 km) → opened `/alm/map` → Leaflet rendered both assets correctly on the Dubai map.
  - **Dependencies**: added `leaflet@1.9.4` + `react-leaflet@5.0.0` via yarn.


- **LLM Settings · Product + Tenant + BYOK + Whitelist (Feb 2026)** — Replaced the 3 hard-coded LLM picks with a fully configurable system.
  - **Backend** (`routes/erp_agents.py`):
    - `LLM_CATALOG` — 8 models across 3 providers: Claude Sonnet 4.5 / Opus 4.5 / Haiku 4.5, GPT-5.2 / 4o / 4o-mini, Gemini 3 Pro / 3 Flash, each tagged with `tier: premium|balanced|fast`.
    - `LLM_DEFAULTS` — built-in fallback (Sonnet for parse + insights, GPT-4o-mini for suggest).
    - New collection `llm_settings` — `_id="product"` holds product defaults + whitelist; `_id="tenant:{tid}"` holds per-tenant overrides + optional BYOK provider + Fernet-encrypted BYOK key.
    - `_resolve_llm_choice(tid, purpose)` — tenant > product > built-in fallback. Whitelist forces fallback if the picked model is blocked. BYOK key (Fernet-decrypted) replaces the Emergent universal key when set.
    - `llm_parse`, `suggest_fields`, `_llm_insights` all rewired — each calls `_resolve_llm_choice(tid, purpose)` and passes the resolved `provider/id/api_key` into `LlmChat`. No more hard-coded models.
    - **4 new endpoints** (product_admin only): `GET /llm-settings` (catalog + product + every tenant), `PUT /llm-settings/product`, `PUT /llm-settings/tenant/{tid}`, `DELETE /llm-settings/tenant/{tid}`. Unknown models/whitelist entries return 400.
  - **Frontend**:
    - New page `/admin/llm-settings` (sidebar item visible only to product_admin). 3-column "Product Defaults" grid for parse/suggest/insights with full description text. Whitelist chip row underneath (empty = allow all, chips tier-coloured). Below: Tenant Overrides table with [+ Override] flow and a drawer that includes BYOK provider + encrypted password input.
    - Added Brain icon import; new `nav-admin-llm-settings` testid.
  - **Tests** — 9 new pytest in `tests/test_llm_settings.py`: regular admin gets 403, defaults+catalog returned, product save round-trips, unknown model rejected with 400, unknown whitelist entry rejected, tenant override persists (BYOK key stored encrypted, never returned), delete works, nonexistent delete 404, whitelist behaviour. **9/9 PASS · 55/55** across all wizard+admin suites.
  - Live-verified: logged in as `product@digitrans.partners`, opened `/admin/llm-settings`, saw 3 product purpose dropdowns + 8 whitelist chips, created a tenant override flow (drawer shows 3 dropdowns + BYOK provider+password input). All testids present.


- **Layer C · Inline Autosuggest (Feb 2026)** — Wizard plan complete. While the user types in the natural-language prompt, the LLM extracts candidate values for every empty wizard field and shows them as one-click chips.
  - **Backend**: new `POST /api/erp-agents/{agent_key}/suggest` — read-only LLM call (gpt-4o-mini via Emergent key) that takes `{prompt, field_values}` and returns `{suggestions: [{field, label, value, validated, type, lookup}]}`. Skips fields the user already filled. Each suggestion is post-validated: lookup fields via Oracle exact-match (`ok` / `not_found` / `unverified`), date/number fields via format check (`ok` / `invalid`), free-text via `ok`. Short prompts (< 8 chars) and unknown agents return empty arrays. Pure read — never touches `erp_records`.
  - **Frontend** (`AgentRunModal`): debounced (600ms) `useEffect` on `prompt` fires `/suggest` whenever the user types in the textarea. Suggestion chips render in a blue panel directly under the prompt — colour-coded (green=ok, amber=unverified, red=not_found/invalid). Each chip shows `LABEL: value` + an icon. Click a chip → that field auto-populates in the wizard and the chip disappears. **APPLY ALL** button applies every non-invalid suggestion at once.
  - **6 new pytest** in `tests/test_suggest.py`: short prompt returns empty, LLM extracts 7 invoice fields from a rich prompt with correct validation, already-filled fields are skipped, dates always get validated `ok|invalid` (never silently `unverified`), unknown agent returns empty without crashing, never persists records. **6/6 PASS** · 46/46 across all wizard suites.
  - Live-verified: pasted "Create AP invoice for supplier ABC Corp, business unit Vision Operations, $5000 USD, invoice number INV-2026-042, dated 2026-04-15, NET30 terms" → 5 colour-coded chips appeared in 1.5s → clicked **APPLY ALL** → all 5 wizard fields populated in one click.


- **Attachments + Sales Order Booking (Feb 2026)** — Two features shipped together.
  - **File attachments on 4 agents**: Invoice Creation, Journal Creation, Purchase Requisition, Asset Addition. Backend: new collection `erp_attachments` (base64 content + metadata, 5MB cap, .pdf/.xlsx/.xls only). New endpoints `POST /api/erp-agents/attachments/upload` (multipart), `GET /api/erp-agents/attachments/{id}` (meta only), `DELETE /api/erp-agents/attachments/{id}`. `ATTACHMENT_SUPPORT` constant maps each of the 4 agents to its Oracle parent ID field + child resource path. After a successful parent record creation in `_execute_with_payload`, the new `_post_attachments_to_oracle` helper POSTs each file to the Oracle child attachments resource (`{parent}/{id}/child/{attachments|invoiceAttachments|assetAttachments}`) with the Oracle-required body (`FileName`, `Title`, `DatatypeCode=FILE`, `CategoryName=MISC`, base64 `FileContents`, `ContentType`). The run response now includes `attachment_results: [{attachment_id, file_name, http_status, status, preview}]`. Wizard schemas for the 4 agents gain an `attachments` field of `type='file'` with `accept=".pdf,.xlsx,.xls"` and `multiple=true`.
  - **Sales Order Booking agent** — New ERP agent `sales-order-booking` calling `POST /fscmRestApi/resources/11.13.18.05/salesOrdersForOrderHub`. AGENT_MAP entry includes the Oracle field schema (SourceTransactionNumber, SourceTransactionSystem, TransactionalCurrencyCode, BusinessUnitName, BuyingPartyName, TransactionTypeCode, lines array with SourceTransactionLineNumber, ProductNumber, OrderedQuantity, OrderedUOMCode, RequestedShipDate, SubmitForBooking). AGENT_FIELDS gives it 11 wizard fields (business_unit + customer + currency + order_number + order_date + ship_date + product_number + quantity + uom + payment_terms + submit_for_booking). Hint added to ErpContext, ShoppingCart icon added to AppLayout sidebar.
  - **Frontend**: WizardFields now renders `type='file'` fields as a dashed-border drop zone (`wizard-file-{name}`) with multi-file picker (`wizard-file-input-{name}`). Selected files immediately POST to `/attachments/upload`, then render as small chips (PDF=red FilePdf icon, Excel=emerald FileXls icon) with filename + KB size + remove (X) button. AgentRunModal maps the rich attachment-object array to plain ID list at submit time. Validation skips file fields (server-side trust on the attachment_ids).
  - **Tests** — 11 new pytest in `tests/test_attachments_and_sales_order.py`: PDF/Excel upload accepted, .txt rejected, oversize rejected (413), attachments field present on the 4 supported agents, NOT present on the others, sales-order-booking in catalog, agent-fields schema correct, validation blocks empty submit, run returns needs_input on empty, run passes attachment_ids through to `_execute_with_payload`. **29/29 PASS** across the 3 affected suites (attachments + validate + wizard).
  - Live-verified: Invoice Creation wizard now shows 9 fields with the **Attachments (PDF / Excel)** drop zone at the bottom; Sales Order Booking visible in the sidebar with the ShoppingCart icon.


- **Layer D · Dry-run Validation (Feb 2026)** — Pre-flight validation before any Oracle write. Catches bad inputs at the wizard level so users never burn an Oracle round-trip on a guaranteed-fail payload.
  - **Backend** (`routes/erp_agents.py`):
    - `_validate_lookup_value(lookup_key, value, …)` — cache-fast-path then live Oracle exact-match query. Returns `('ok' | 'not_found' | 'unknown')` — Oracle-unreachable becomes a *warning*, not an error.
    - `_validate_field_format(field, value)` — required-check, date format (YYYY-MM-DD), number-parse, and JSON-parse for `*_json` textarea fields (e.g. journal lines).
    - **`POST /api/erp-agents/{agent_key}/validate`** — runs every wizard field through both helpers, returns `{ok, field_errors, field_warnings, agent_key}`. Pure read — never touches `erp_records`.
  - **Frontend**:
    - `AgentRunModal` always validates BEFORE submitting. Three buttons: **Send to Oracle Fusion** (validate then run), **Dry-run validate** (validate-only), and **Submit anyway** (red, appears only when errors exist — bypasses validation, uses `force_run=true`).
    - `WizardFields` now accepts `fieldErrors` + `fieldWarnings` props and renders a red error / amber warning line **under the offending input**, plus the input border itself turns red on errors.
    - Top-level summary banner shows total error count (red) or warning count (amber).
  - **Tests** — 8 new pytest in `tests/test_validate.py`: empty payload returns required errors for all 6 required fields; bad date format flagged with "Use YYYY-MM-DD"; bad number format flagged with "Must be a number"; invalid JSON for journal `lines_json` flagged; non-existent supplier flagged either as error (when Oracle answers) or warning (when Oracle is unreachable); unknown agent 404; clean optional-only payload is `ok`; validate never persists an `erp_records` row. **8/8 PASS** · 38/38 across all wizard-touched suites.
  - Live-verified: Invoice Creation wizard — typed nonexistent supplier + valid amount/date → clicked **Dry-run validate** → got 1 red error ("Supplier required") + 1 amber warning ("BU could not be verified against Oracle"). Currency USD was validated against the cache (green ✓). Action row shows all 3 buttons with the red "Submit anyway" appearing on demand.


- **Interactive Agent Wizard (Phase 1: A + B) (Feb 2026)** — Turned every ERP agent into a guided form with Oracle-validated dropdowns + conversational gap-filling. Free-text prompt is now optional; the wizard fields are the source of truth.
  - **Backend** (`routes/erp_agents.py`):
    - **`LOOKUP_CATALOG`** — 16 Oracle lookup endpoints declared (suppliers, BUs, ledgers, currencies, payment_terms, customers, bank_accounts, departments, jobs, asset_categories/books/locations/assets, gl_periods, legal_employers, procurement_bus). Each spec carries `path, q, id, label, sub, cache='long'|'short', create_agent?`.
    - **`AGENT_FIELDS`** — Structured field schemas for ALL 23 agents (8 fields for invoice-create, full schemas for all 17 core + all 6 finance_efficiency agents). Each field declares `name, label, type, required, lookup?, default?, placeholder?`.
    - **`GET /api/erp-agents/agent-fields/{agent_key}`** — Returns the schema + per-user recent values + tenant defaults pre-seeded.
    - **`GET /api/erp-agents/lookups/{lookup_key}?q=&limit=`** — Searchable Oracle proxy with **hybrid caching**: long=24h (BUs, Ledgers, Currencies, Payment Terms, Jobs, GL Periods, …); short=60s (Suppliers, Customers, Bank Accounts, Assets). Falls back to **stale cache** when Oracle is unreachable; returns shaped rows `[{value, label, sub}]`.
    - **`GET /api/erp-agents/recent-values/{field_name}`** — Last 5 values used by this user per field (auto-populated on every run).
    - **`POST /api/erp-agents/{agent_key}/run`** now accepts `field_values` and `force_run`. Required-field gap detection returns `status: needs_input` + `missing_fields[]` instead of a 400/LLM-error blob. `force_run=true` keeps the legacy LLM-only path for back-compat (used by saved-query replay + tests).
    - Wizard-supplied values are merged into the LLM prompt as "Structured field values" + persisted as `user_recent_values` for next time.
  - **Frontend**:
    - **`WizardFields.jsx`** — New component. Renders structured fields above the textarea. Lookup fields use a searchable combobox (`MagnifyingGlass` icon, 200ms debounce, dropdown shows label + sub, recent-value chips shown when input is empty, "+ Create new" link when the lookup has a `create_agent`). Plain fields render as text/number/date inputs (or textarea for journal lines). Missing required fields render with `border-[#DC2626] bg-red-50`. Tenant defaults auto-fill on first load (BU, Ledger, Currency, Country, etc.).
    - **`AgentRunModal`** — Embeds `WizardFields`, manages `fieldValues` + `missingFields` state. Sends `field_values` with every run. Renders a red banner listing missing fields when status is `needs_input`. "Create new" link closes this modal and launches the linked create_agent (e.g. Supplier → supplier-create).
  - **Tests** — 10 new pytest in `tests/test_wizard.py`: schema returned for invoice-create, schemas exist for all 23 agents, no-fields submit returns needs_input, partial submit returns only the remaining missing, full submit persists recent values, unknown lookup 404, currencies lookup returns rows-or-status, recent-values endpoint, force_run bypasses needs_input, unknown agent 404. **All 10 PASS** · **25/25** across the 3 affected suites · **103/105** full backend (1 pre-existing email-case false negative; the second was an unrelated finance-account-overview test that was missing `force_run` and is now fixed).
  - Live-verified: opened Invoice Creation as admin — wizard shows 8 fields, BU+Currency auto-filled from tenant defaults, "ABC Corp" appeared as a recent chip under Supplier from earlier test runs, clicking Run with empty required fields shows the red banner listing 4 missing fields.


- **Tenant rename — Treasury Corp → Vakuai + email re-key (Feb 2026)** — Renamed the seeded company and admin emails across the codebase + live DB without losing data:
  - `.env`: `ADMIN_EMAIL=admin@digitrans.partners`, added `PRODUCT_ADMIN_EMAIL=product@digitrans.partners`.
  - `server.py`: seed names → "Vakuai Admin" / "Vakuai Product Admin", company → "Vakuai", default email fallbacks updated.
  - **Data migration** (`backend/scripts/migrate_vakuai_rename.py`, idempotent): renamed the 2 user rows, removed the stale old duplicates that had been re-seeded by an earlier .env restart, normalised company to "Vakuai", and re-keyed every `tenant_id` from `co:treasury corp` → `co:vakuai` across 15 tenant-scoped collections (`erp_records`, `erp_saved_queries`, `erp_schedules`, `tenant_agent_config`, `marketing_leads`, all 10 `alm_*`). 3 ERP records re-keyed live.
  - Updated all pytest references (8 files) to the new emails.
  - Updated `/app/memory/test_credentials.md`.
  - **72/72 PASS** across renamed test suites · **94/95** full backend regression (1 pre-existing case-normalised-email false negative, unrelated).
  - Verified live: login as `product@digitrans.partners`, Admin Console renders, both users show as `Vakuai Admin` + `Vakuai Product Admin` with `company: Vakuai`, no leaks of old `@treasury.com` or "Treasury Corp" anywhere.


- **Tenant Agent Config + Per-User Access (Feb 2026)** — Full admin console for tenant-scoped ERP agent governance. New `product_admin` role (seed: `product@treasury.com` / `product123`) is the only role that can configure the catalog. Existing `admin` role gets 403 on these endpoints.
  - **2 new MongoDB collections**: `tenant_agent_config` (`{id, tenant_id, agent_key, method, oracle_path, display_name, required_hint, category, hint, enabled, is_custom, …}`) and `user_agent_overrides` (`{user_id, agent_key, enabled, …}`).
  - **2 new helpers**: `_resolve_agent_cfg(tenant_id, agent_key)` returns the merged effective config (tenant override > baked-in `AGENT_MAP` default; works for custom agents that don't exist in `AGENT_MAP`). `_user_disabled_keys(user_id)` returns the set of per-user disabled agent keys.
  - **Resolution wired through every run path**: `run_agent`, `replay_saved_query`, `_run_one_schedule`, and `llm_parse` (now takes the resolved `cfg` dict instead of looking up `AGENT_MAP`). `run_agent` checks both tenant-disabled and per-user-disabled state — non-product-admins get HTTP 403 trying to run a hidden agent.
  - **`GET /api/erp-agents/catalog`** now per-user filtered: hides tenant-disabled + per-user-disabled agents for non-product-admins, includes tenant custom agents, and `product_admin` sees everything.
  - **8 new endpoints** (`product_admin` only):
    - `GET    /api/erp-agents/tenant-config` — every agent (baked + custom) with `effective` + `override` + `baked_in_default`
    - `PUT    /api/erp-agents/tenant-config/{agent_key}` — upsert tenant override
    - `POST   /api/erp-agents/tenant-config` — create custom agent (validates `agent_key` format + collision check)
    - `DELETE /api/erp-agents/tenant-config/{agent_key}` — revert baked-in to default OR delete custom
    - `GET    /api/erp-agents/admin/users` — list every user in the product_admin's tenant + Oracle profile state + per-user overrides
    - `PUT    /api/erp-agents/admin/users/{user_id}/agent-overrides/{agent_key}` — set per-user enable/disable
    - `DELETE /api/erp-agents/admin/users/{user_id}/agent-overrides/{agent_key}` — clear per-user override
  - **Frontend**:
    - `ErpContext` now fetches `/api/erp-agents/catalog` on login and exposes a dynamic `agents` array. Sidebar reads from this — disabled agents disappear automatically for non-admins.
    - New **Admin Console** group at the top of the sidebar, visible only when `user.role === "product_admin"` (testids `admin-group-toggle`, `nav-admin-agent-setup`, `nav-admin-users`).
    - **`/admin/agent-setup`** page — table of every agent + status badge (BAKED-IN / OVERRIDDEN / CUSTOM) + per-row Edit drawer (method, path, display name, required hint, prompt hint, category, enabled checkbox) + "Reset to default" or "Delete" + "+ New Custom Agent" header button.
    - **`/admin/users`** page — table of every tenant user with role badge, Oracle profile state, override count, and a "Manage agents →" drawer that toggles each agent per user (with a "clear override" button to fall back to tenant default).
  - Verified with **11/11 new pytest** in `tests/test_tenant_agent_config.py` (admin-only gating, list, disable hides from catalog, run is 403 when disabled, custom create, collision rejection, agent_key validation, reset reverts to baked-in, tenant users list, per-user override hides + run-403, unknown key 404). 43/43 across all ERP-related suites PASS.
- **Test Connection button on Oracle Pod URL (Feb 2026)** — Users can now verify their Oracle Fusion Pod URL + credentials BEFORE saving the profile. Backend: new `POST /api/erp-agents/test-connection` (model `TestConnectionIn`) probes the configured/passed URL with basic auth against the cheapest GET (`/fscmRestApi/.../invoices?limit=1&fields=InvoiceId`). Returns `{ok, http_status, latency_ms, message, base_url, probe_path}`. Empty body fields fall back to the saved profile, then to the env. Distinct, human-readable messages for: 200 (Connected), 401 (auth failed), 403 (no REST access), 404 (wrong URL), DNS/connect failure ("Cannot reach the host…"), timeout (15s). Verified with 5 new pytest in `tests/test_oracle_test_connection.py` (auth required, unreachable host returns ok=false, empty URL falls back to env, missing creds handled, saved-profile fallback). Frontend: added a **TEST** button to the right of the Pod URL input in `ProfileSetupModal` (data-testid `oracle-test-connection`), with an inline coloured result pill (`oracle-test-result`) that shows ✓/✗ + HTTP status + latency + the friendly message. Screenshot-verified against both an unreachable host (43 ms DNS fail) and the live env Pod (988 ms → real HTTP 401).
- **Home dashboard re-themed for ERP agents (Feb 2026)** — Replaced the Treasury KPIs/charts on `/dashboard` with an "Agent Command Center" view fed entirely by existing ERP endpoints (no backend changes). New layout:
  - 5 KPIs (`kpi-total-runs`, `kpi-success-runs`, `kpi-failed-runs`, `kpi-saved-queries`, `kpi-active-schedules`) computed client-side from `/api/erp-agents/records?limit=500`, `/api/erp-agents/saved-queries`, `/api/erp-agents/schedules`. Success rate shown as a sub-stat; "due now" count surfaced on the Active Schedules card.
  - **Top Agents by Runs** bar chart (`dashboard-runs-by-agent`) — Klein-blue `runs` + red `fail` bars stacked side-by-side per agent.
  - **Upcoming Runs** panel (`dashboard-upcoming-automations`) — next 5 enabled schedules with cadence string + live countdown.
  - **Latest AI Insight spotlight** (`dashboard-latest-insight`) — only renders when the most recent finance-anomaly/variance/narrative run has an insights block; surfaces the headline + first 3 bullets above the fold.
  - **Recent Agent Runs** table (`dashboard-recent-runs`) — last 8 runs with timestamp, agent label, category (core / finance_efficiency), prompt, HTTP status pill, and user email.
  - Oracle Profile banner + "Manage Automations" CTA link kept. Old treasury-flavoured KPIs (FD/Loans/Cash/MTM/Collateral) and charts removed from the home dashboard.
- **Per-tenant Oracle Pod URL (Feb 2026)** — Each user can now point Vaku at their own Oracle Fusion instance instead of relying on the server-wide `ORACLE_FUSION_BASE_URL` env var. Backend: `oracle_base_url` added to `UserOracleProfileIn` and persisted on `user_oracle_profile`; saved value is trimmed + trailing-slash-normalised. Both `GET /api/erp-agents/my-profile` and `POST /api/erp-agents/my-profile` now return `effective_base_url` (user override OR env fallback) so the UI can show what's actually live. `run_agent`, `replay_saved_query`, and `_run_one_schedule` all read `profile.oracle_base_url` and pass it down into the shared `_execute_with_payload(o_base=…)` helper that builds the Fusion URL. Frontend: `ProfileSetupModal` now shows an **Oracle Pod URL** input at the top of the form + a "Currently using: …" caption beneath it. Verified with 4 new pytest in `tests/test_oracle_base_url.py` (save + normalise, blank → env fallback, run targets the custom host, URL update preserves encrypted password). 82/83 total backend pytest PASS (1 pre-existing case-normalised-email false negative).
- **"Run now" per schedule (Feb 2026)** — Added `POST /api/erp-agents/schedules/{id}/run-now` (tenant-scoped, 404 on cross-tenant). Refactored: extracted `_run_one_schedule(s, now)` so both `_run_due_schedules_impl` (the 60-second tick) and the new endpoint share identical execution + bookkeeping (advances `next_run_at`, increments `run_count`, records `last_status`). Frontend: new **▶ Run now** button on each Automations table row (testid `automation-run-{id}`), surfaces the result in the existing tick banner. 9/9 schedules pytest PASS (+2 new cases for run-now + cross-tenant 404), 46/46 total backend pytest PASS.
- **Automations page (Feb 2026)** — New dedicated `/automations` route (linked from the bottom of the Finance Efficiency sidebar group). Single-screen audit of every schedule across every ERP agent for the current tenant:
  - **3 KPI cards** at the top: Total Schedules · Active · Due Now (orange when > 0).
  - **Sortable-ready table**: Agent label · Saved-query label · Cadence string (`Daily · 08:00 UTC`, `Weekly · Mon · 09:00 UTC`, `Monthly · day 1 · 09:00 UTC`) · ACTIVE/PAUSED badge · live next-run countdown (`in 26h 25m`, `in 17d`, `due now`) · last-status badge (OK / oracle_error / never run) · run counter · owner email · toggle (pause/resume) + delete buttons.
  - **"Run all due now"** header button calls `/api/erp-agents/schedules/run-due` and surfaces a banner showing how many were due + each per-schedule status.
  - 30-second auto-refresh keeps countdowns and last-status badges fresh.
  - Pure consumer of existing endpoints — no backend changes. New file `/app/frontend/src/pages/AutomationsPage.jsx`. Route + sidebar link added.
- **Schedule UI inside AgentRunModal (Feb 2026)** — On every saved-query row in the agent modal:
  - `+ Schedule` / `+ Add Schedule` link opens a tight inline picker (cadence dropdown → day-of-week or day-of-month → hour-UTC → Save). Helper text reminds the user the clock is UTC.
  - Existing schedules render as compact chips under the row: `Monthly · day 1 · 09:00 UTC`, a green **ACTIVE** / grey **PAUSED** badge, `next in 17d` countdown (recomputed from `next_run_at`), and a `last: ok/oracle_error/…` badge once the schedule has fired. Per-row toggle (pause/resume) + delete.
  - New helpers `timeUntil(iso)` (formats "in 17d", "in 4h 12m", "due now") and `describeSchedule(s)` keep the chip pure-display.
  - Loads schedules in parallel with saved queries when the modal opens; reloads after every mutation. No global state, no extra dependencies.
- **Scheduled saved queries (Feb 2026)** — A saved query can now be run automatically on a daily / weekly / monthly cadence. New `erp_schedules` collection (tenant-scoped, indexed on `(enabled, next_run_at)` for fast tick) + 5 endpoints under `/api/erp-agents/schedules`:
  - `POST /schedules` (validates owning saved query, computes `next_run_at` based on `cadence` + `day_of_week|day_of_month` + `hour_utc`).
  - `GET /schedules[?saved_query_id=…]` (tenant-filtered, sorted by `next_run_at`).
  - `DELETE /schedules/{id}` (cross-tenant returns 404).
  - `POST /schedules/{id}/toggle` (enable/disable).
  - `POST /schedules/run-due` (the tick: finds every enabled schedule whose `next_run_at <= now`, replays its saved query under the owner's Oracle profile, advances `next_run_at`, increments `run_count`, records `last_status`).
  - **Background worker**: `_run_due_schedules_impl` is returned from `register_erp_agents` and launched by a FastAPI `@app.on_event("startup")` task in `server.py` that ticks every **60 seconds**. Safe with hot reload (task dies on reload, recreates on next startup). When `erp_agents` fails to load, the scheduler is a no-op.
  - Verified with **7 new pytest** in `tests/test_schedules.py` (auth, monthly create with correct `next_run_at`, unknown saved query rejected, toggle flips enabled, run-due advances `next_run_at` + `run_count`, disabled schedules skipped, cross-tenant delete blocked). 44/44 total backend pytest PASS.
- **Saved Queries for ERP agents (Feb 2026)** — Star any successful run as a tenant-scoped saved query and replay it later with one click. Replay reuses the cached `parsed_payload` so there's no LLM cost; insights + email pipeline still fires on the replay. Endpoints:
  - `POST /api/erp-agents/saved-queries` (label + prompt + parsed_payload, tenant-scoped, rejects unknown `agent_key`)
  - `GET /api/erp-agents/saved-queries[?agent_key=…]` (tenant-filtered, 200 max)
  - `DELETE /api/erp-agents/saved-queries/{id}` (cross-tenant returns 404)
  - `POST /api/erp-agents/saved-queries/{id}/replay` (re-uses cached payload via `_execute_with_payload` helper; increments `run_count` and stamps `last_run_at`)
  - New collection `erp_saved_queries`, compound index `(tenant_id, agent_key, created_at)` + unique `id`. Extracted shared `_execute_with_payload` so `run_agent` and `replay_saved_query` share the same Oracle-call + insights + email path.
  - Frontend: `AgentRunModal` now shows an amber **Saved queries** strip at the top with Replay / Delete actions, plus a "Save as saved query" star button next to "Send to Oracle Fusion" that appears after a successful run (and not on replays). The replayed result is badged "Replayed from saved query".
  - Verified with **7 new pytest** in `tests/test_saved_queries.py` (auth, create, bad input rejected, tenant isolation, cross-tenant delete blocked, replay 404 on unknown id, replay reuses payload + increments run_count). 37/37 total backend pytest PASS.
- **SendGrid email send for `finance-narrative` (Feb 2026)** — Wired but inactive until creds are provided. When the LLM parses a `recipient_email` from the user's prompt, after the Oracle GL call + AI Insights pass, the backend automatically sends an HTML + plain-text email via SendGrid using the same narrative the modal renders. Helper is `_send_narrative_email` in `routes/erp_agents.py`; new env vars `SENDGRID_API_KEY` + `SENDGRID_SENDER_EMAIL` (currently blank in `backend/.env`). Returns `email_result: {sent, status, recipient, message}` on the agent run response — rendered in `AgentRunModal` as a green-success / yellow-skipped banner. **Currently dormant** (`status: "skipped"`) — set the two env vars and `sudo supervisorctl restart backend` to activate.
- **AI Insights layer for Finance Efficiency agents (Feb 2026)** — Added a second-pass LLM call (Claude Sonnet 4.5) on top of the raw Oracle response for `finance-anomaly`, `finance-variance`, and `finance-narrative`. Returns a structured `insights: {headline, bullets[], top_items[]}` object that's also stored on the tenant-scoped `erp_records`. Frontend `AgentRunModal` renders the block prominently above the raw JSON (border-left + headline + bulleted findings + key items table). Verified via direct LLM smoke (fake journals → "$497K total, weekend posting, AP duplicate reversal requiring drill-down" + 6 bullets + 3 top items). Skipped state is rendered gracefully if the LLM call can't produce valid JSON.
- **Finance Efficiency Agents (Feb 2026)** — New top-level sidebar group "Finance Efficiency" with **6 GL/subledger agents** that hit Oracle Fusion GL endpoints via the existing `/api/erp-agents/{key}/run` pipeline (LLM-parsed query → Fusion REST → tenant-scoped RAG store):
  - **Financial Account Overview** → `GET /fscmRestApi/.../ledgerBalances` (Trial Balance, COA, opening/activity/closing).
  - **Anomaly Intelligence** → `GET /fscmRestApi/.../journals` (outlier journals + drill to AP/AR/FA).
  - **Variance Review** → `GET /fscmRestApi/.../ledgerBalances` (Actual vs Budget, period-over-period, % materiality).
  - **Future Insight** → `GET /fscmRestApi/.../ledgerBalances` (last 6-12 periods to drive forecasts).
  - **Management Narrative** → `GET /fscmRestApi/.../journals` (MIS commentary; optional `recipient_email` for email send).
  - **Month End Closure** → `GET /fscmRestApi/.../accountingPeriods` (GL/AP/AR/FA/Intercompany period status).
  - Each entry in `AGENT_MAP` gets a `category: "finance_efficiency"` + `purpose` field; new `GET /api/erp-agents/catalog` returns agents grouped by category. Frontend `AGENTS` const carries the same `category` tag; sidebar splits it into 2 groups so adding more is data-only.
- **ALM Dashboard + Bulk CSV + PDF Export + Module health + Company-level tenancy (Feb 2026)** — 5 backlog items landed in one pass:
  - **`GET /api/health/modules`** — introspection endpoint listing the 10 loaded route modules; wired via a `_safe_register` wrapper so a broken module logs an error instead of crashing boot.
  - **Bulk CSV import** for ALM masters: `POST /api/alm/{products|sites|locations}/import-csv` (multipart). Dedupes on the unique field, returns `{imported, skipped, errors[:20]}`. Frontend: "Import CSV" file-picker button on Product/Site/Location Master pages.
  - **PDF asset register** at `GET /api/alm/assets/export-pdf` (reportlab, landscape A4) — 9-column tabular asset register with TOTAL row, returned as `application/pdf` Blob. "Export Asset Register (PDF)" button on the new ALM Dashboard.
  - **ALM Dashboard page** at `/alm/dashboard` (sidebar item added). 5 top KPIs (Assets, In Service, In Stock, Retired, Open Work Orders), a CSS-only conic-gradient donut for asset-status mix, and a Masters & Operations panel — all fed by `/api/alm/summary`.
  - **Company-level tenant id**: new `_tenant_id(user)` helper in `routes/erp_agents.py` returns `"co:" + user.company.lower()` if a company is set, else falls back to `user.id`. The 3 affected places (RAG fetch, record insert, list/delete) now use it. Tests updated to mirror this rule (`co:treasury corp`). Once a real orgs/teams system is added you just change this helper.
- **ERP Agent sub-tenancy + RAG store (Feb 2026)** — Every ERP agent run is now stored in a new tenant-scoped `erp_records` collection (`tenant_id = user.id`). Before each LLM parse the system pulls the last 5 successful records for the same `(tenant_id, agent_key)` and injects their summaries into the LLM system message — turning prior calls into RAG context (e.g. "if last InvoiceNumber was INV-0007, use INV-0008"). New endpoints `GET /api/erp-agents/records[?agent_key=…]` and `DELETE /api/erp-agents/records/{id}` are strictly tenant-filtered (404 on cross-tenant). Compound Mongo index `(tenant_id, agent_key, created_at)` added. Verified with 7/7 new pytest in `tests/test_erp_records.py` (auth, empty, invalid-agent rejection, tenant isolation, cross-tenant delete blocked, own-record delete, agent_key filter).
- **Dashboard hydration warning fix (Feb 2026)** — Added `translate="no"` on the base-currency `<select>` + `<option>` elements to prevent browser-extension `<span>` injection that was causing React's hydration mismatch warning.
- **Backend modular refactor (Feb 2026 — final pass)** — `server.py` reduced from 1991 → **386 lines** (81% smaller). 10 route modules under `/app/backend/routes/`, each exposing `register(api, db, get_current_user, **deps)` for no-circular-import dependency injection. Only auth routes, JWT helpers, Mongo client, and shared treasury helpers (`get_latest_rate`, `collect_active_collateral`, `compute_accrued_interest`, `post_transaction`, `initial_status`) remain in `server.py`:
  - `routes/alm.py` (496 lines) — Asset Lifecycle Management.
  - `routes/treasury.py` (423 lines) — Bank Accounts, Transactions, Fixed Deposits, Loans, Loan Repayment, Maturity.
  - `routes/erp_agents.py` (227 lines) — Oracle Fusion + LLM adapter (Fernet creds + AGENT_MAP).
  - `routes/statements.py` (147 lines) — CSV import, Lean Tech, Reconciliation.
  - `routes/currencies_fx.py` (128 lines) — Currencies, FX Rates, FX Deals, Bloomberg stub.
  - `routes/dashboard.py` (107 lines) — `/api/dashboard` KPI aggregator.
  - `routes/mtm.py` (91 lines) — `/api/revaluation/run` + `/history`.
  - `routes/users_approvals.py` (69 lines) — Users, Roles, Maker/Checker approvals.
  - `routes/trade_finance.py` (65 lines) — Bank Guarantees + Letters of Credit.
  - `routes/leads.py` (41 lines) — Public Book-a-Demo + admin list.
  Verified: 23/23 ALM pytest PASS + 17 endpoints smoke-tested + UI screenshot of Bank Accounts confirms full sidebar intact.
- **Asset Lifecycle Management (Feb 2026)** — New ALM module with 10 sub-screens accessible via a collapsible "Asset Lifecycle" group in the sidebar:
  - Backend (`server.py` lines ~1412-1889): models + CRUD for `alm_products`, `alm_sites`, `alm_locations`, `alm_procurement_plans`, `alm_receipts`, `alm_assets`, `alm_movements`, `alm_capitalizations`, `alm_maintenance`, `alm_retirements`. Lifecycle automation: receipts auto-create tracked assets (one per serial / qty), capitalization flips `in_service` and stores cost, maintenance flips `under_maintenance` and the `/complete` action restores `in_service`, retirement flips `retired` and computes `gain_loss = salvage_value - cost`, movement updates `current_location_id` while **preserving** higher-priority statuses (`in_service` / `under_maintenance` / `retired`). `GET /api/alm/summary` returns 10 KPIs.
  - Frontend (`/app/frontend/src/pages/alm/*Page.jsx`): 10 React pages mirroring the existing CRUD pattern (PageHeader + table + drawer form). Sidebar group toggle `alm-group-toggle`; nav testids `nav-alm-*`.
  - Tested: 23/23 backend pytest, full UI flow regression (iteration_4.json). Existing modules unaffected.
- **ERP AI Agents relocated to left sidebar** — removed the top dark `ErpAgentsBar`; 9 agents now a collapsible "ERP AI Agents" group in the sidebar (`AppLayout.jsx` + `ErpContext`).
- **Per-User Oracle Fusion Profile** — Fernet-encrypted `user_oracle_profile` collection (key derived from JWT_SECRET). New `GET/POST /api/erp-agents/my-profile`. Run-agent now merges per-user defaults over tenant defaults and uses per-user Oracle credentials (falls back to .env). `ProfileSetupModal` + `AgentRunModal` (`/components/erp/`), `AuthContext`-driven auto-fetch via `ErpContext`, soft yellow dashboard banner, and auto-open-setup-then-resume on first agent click when profile empty.
- **Bug fixed**: `llm_parse` referenced an undefined `d_text` var (tenant defaults never reached the LLM); now builds defaults text from merged user/tenant profile.
- **Cash-collateral linking (Jun 2026)** — BGs & LCs can be linked to a cash-collateral bank account with a collateral amount (`collateral_account_id`, `collateral_amount`). Active (non-expired) instruments lock cash. Bank Accounts page shows per-account Locked/Available; new dashboard KPI **Collateral Locked** (FX-converted to base). Endpoints affected: `POST /api/bank-guarantees`, `POST /api/letters-of-credit`, `GET /api/bank-accounts` (adds `locked_collateral`, `available_balance`), `GET /api/dashboard` (adds `kpis.collateral_locked`).

## Marketing website (Jun 2026)
- Public marketing site added in front of the app (light Swiss theme): **Home `/`, Products `/products`, Use Cases `/use-cases`, Partners `/partners`**. App login stays at `/login` → `/dashboard`; catch-all redirects to `/`.
- Hero: "One AI that talks to every ERP and EPM application". Integrations featured: Oracle Fusion, Oracle EBS, Microsoft Dynamics 365, IFS.
- **Lead capture**: public `POST /api/leads` (name/email/message/source) stores to `leads` collection + success state; `GET /api/leads` (auth) lists them. Book-a-Demo modal (MarketingLayout) + inline forms on Home & Partners. Testids namespaced: `modal-demo-*`, `home-demo-*`, `partner-demo-*`.
- Files: `components/marketing/MarketingLayout.jsx`, `components/marketing/DemoModal.jsx`, `pages/marketing/{HomePage,ProductsPage,UseCasesPage,PartnersPage}.jsx`. Tested: backend 6/6 pytest pass, all marketing flows + login regression pass (iteration_3.json).


## Deployment hardening (Jun 2026)
- **Crash-loop fix**: `startup()` now schedules DB init via `asyncio.create_task(_init_db())` so the server reports ready immediately (passes K8s readiness probe). All `create_index` + seeding (admin/currencies/fx) wrapped in try/except so an Atlas index conflict or duplicate-key never crashes the boot.
- Added health endpoints: `GET /api/health` and `GET /health` → `{"status":"ok"}`.
- **N+1 query elimination**: `list_bank_accounts`, `list_loans`, `dashboard`, and `revaluation/run` now batch-fetch transactions/repayments via a single `$in` query and group in memory (was per-item queries in loops). Deployment check: PASS / no blockers.
- New branding live on preview: split-screen login (left image bento: AI ERP / transactions / GCC skyline, right login form), vāku logo on login + sidebar + favicon, "Made with Emergent" badge removed, title "Vaku". 8 new ERP agents added (Purchase Requisition, Purchase Order, RFP, Bank Transfers, Bank Balance, Asset Addition/Transfer/Reconciliation).



## Implemented (as of Feb 2026)
### Iteration 2 (latest)
- **Maturity auto-postings** — `POST /api/maturity/run` settles all FDs/loans whose maturity_date ≤ today (idempotent). Posts principal_repayment + interest_payment. UI buttons on FD and Loans pages.
- **Loan Repayment** — `POST /api/loans/{id}/repay` with amount + interest_amount + value_date. Per-row "Repay" button opens a slide-over modal on the Loans page.
- **Maker/Checker workflow** — User roles: admin / maker / checker / user. When a maker creates an instrument or transaction, the resulting transactions land in `status="pending"`. Approvals queue at `/approvals` (`GET /api/approvals`) lets checkers/admins approve (`/approve`) or reject (`/reject`). Rejected txns are hidden from the ledger. Admin can change any user's role from the Approvals page (`POST /api/users/role`).

### Iteration 1 modules
### Backend modules
- Auth: register, login, logout, /me (JWT, cookie + Bearer)
- Currencies (8 seeded) + CRUD
- FX Rates: list, add manual, **stub** `POST /api/fx-rates/sync-bloomberg` (returns "unconfigured" until enterprise key/SDK provided)
- Bank Accounts: CRUD with computed current balance
- Fixed Deposits: CRUD + auto principal_disbursement transaction + `/accrue` posts delta accrual
- Loans (borrowed/lent): CRUD + auto principal transaction + accrual
- FX Deals: book deal, auto-post fx_deal transaction
- MTM Revaluation: aggregates exposure per currency, revalues to base, posts mtm_revaluation transactions, stores history
- Transactions (ledger): list with filters
- Bank Statement Import: CSV upload (auto-parses date/desc/ref/amount or debit+credit). **Stub** Lean Tech sync (returns "unconfigured")
- Reconciliation: auto-suggest by amount+date(±5d), match, unmatch
- Dashboard: KPIs + cash by currency + recent txns

### Frontend pages
- /login, /register
- /dashboard (4 KPIs, cash chart, accrual trend, recent txns)
- /fixed-deposits (table + slide-over form + per-row Accrue/Delete)
- /loans (table + slide-over form)
- /transactions (full ledger + type filter + CSV export)
- /fx (FX rates + add rate + book FX deal + MTM revaluation card with PnL)
- /bank-accounts (cards with live balance + create modal)
- /reconciliation (side-by-side workbench: bank lines + ledger txns + auto-match suggestions panel)

## Seed Data
- Admin: `admin@treasury.com / admin123`
- 8 currencies (USD, EUR, GBP, AED, INR, JPY, CHF, SGD)
- 16 sample FX rate pairs

## Integrations (Stubbed pending enterprise keys)
- **Bloomberg FX feed** — env vars: `FX_API_KEY`, `FX_API_PROVIDER`. Endpoint returns clear "unconfigured" message until set.
- **Lean Tech bank statement API** — env vars: `LEAN_APP_TOKEN`, `LEAN_CUSTOMER_ID`. CSV upload works as the immediate fallback.

## Backlog
### P1
- Real Bloomberg / FX API call once enterprise credentials are provided
- Real Lean Tech OAuth + transactions API call once `LEAN_APP_TOKEN` is provided
- Maturity / coupon scheduling (auto-post at maturity)
- Loan repayment screen (partial repayments)

### P2
- Multi-user roles (maker / checker)
- Export to PDF / Excel
- Custom FX revaluation schedules (daily / month-end)
- Webhook on reconciliation thresholds
- Email alerts via Resend

## Test Coverage
- `pytest` suite at `/app/backend/tests/test_treasury.py` — 15/16 endpoint groups (1 false-negative for case-normalised emails).
- Frontend smoke: login + 7 nav links validated by testing agent.

## EPBCS — Planning & Budgeting Cloud Services (added June 2026)
User uploaded "Vaku_Planning and Budgeting Cloud Services_Overview.docx" requesting a full EPBCS module with role-based access. User chose: own top-level module with sub-navigation (+ link banner in EPM plan tab), build full foundation end-to-end (Phase 1 live + scaffolds for all phases).

### Phase plan
- Phase 1 (DONE, tested iteration_8): Setup Masters (11 dimension types: entity, division, cost_centre, account, currency, scenario, version, driver, asset_category, grade, position), Budget Cycle config, Role Matrix (5 roles × 24 forms, perms none/view/input/approve/full), User Access assignment, demo seed (47 members). Backend: /app/backend/routes/epbcs.py. Frontend: /app/frontend/src/pages/epbcs/ (EpbcsPage, SetupSection, ScaffoldSections, common). Routes /planning/:section. Sidebar group "Planning & Budgeting" gated by allowed_menus "epbcs" (backfilled at startup in server.py).
- Phase 2 (NEXT): Revenue budgeting forms (Other/Driver/Contract — manual, increment %, driver, contract, trend methods) + OpEx forms (Contract/Driver/Other). Scaffolds already define POV + columns + formulas.
- Phase 3: CapEx WBS projects (auto project codes DEN_26_001), Capital Planning & Depreciation forecast, Non-project CapEx, Valid Combinations, CapEx review. Depreciation = (Cost − Salvage) / Useful Life; capitalisation date = latest task end date.
- Phase 4: Workforce — existing employees, new hires (auto compensation from Grade/Position pay scales), review by account.
- Phase 5: Budgeted Income Statement + Balance Sheet, approval workflow (First Pass → Assigned for Comments → Under Review → Approved/Rejected; actions: take ownership, save, assign, promote, approve, reject, reassign, comment), dashboards.

### Key API endpoints
GET /api/epbcs/forms · GET/POST /api/epbcs/role-matrix (+/reset) · GET /api/epbcs/users · POST /api/epbcs/user-roles · GET /api/epbcs/my-access · GET/POST/DELETE /api/epbcs/dimensions · GET/POST /api/epbcs/settings · POST /api/epbcs/seed-demo
Collections: epbcs_dimensions, epbcs_settings, epbcs_role_matrix, epbcs_user_roles. Writes require EPBCS admin (platform admin/product_admin always admin; others default viewer).

### Phase 2 — Revenue & OpEx budgeting (DONE, tested iteration_9, June 2026)
Live forms: revenue_other, revenue_driver, revenue_contract, opex_contract, opex_driver, opex_other under /planning/revenue and /planning/opex.
- Calc engine /app/backend/epbcs_calc.py: compute_series (manual + calculated with baselines prior_month/cy_budget/cy_actual/cy_avg × increment %), eval_formula (safe driver formula eval e.g. "DRV01 * DRV02" on account attrs.driver_formula), even_spread, demo_actual.
- Endpoints: POST /api/epbcs/budget-grid {form,pov} · POST /api/epbcs/budget-line · POST /api/epbcs/contracts/list · POST/DELETE /api/epbcs/contracts · POST /api/epbcs/actuals/seed-demo. Permission-gated via role matrix (view=read-only, input/full=edit, none=403).
- Collections: epbcs_budget_lines (keyed tenant+form+pov_key+code), epbcs_contracts, epbcs_actuals (tenant+entity+code+month, demo-seeded).
- Frontend: BudgetGrid.jsx (36-month grid, actual months grey, method/baseline/incr% per row, auto-save on blur), ContractForm.jsx (draft card, even/manual spread, totals footer), Phase2Sections.jsx, povUtils.jsx (PovBar/useDims).
- Cycle window from epbcs_settings: CY months (actuals_through year) + budget_start..budget_end. Keep tenant co:vakuai at 2027-01..2028-12, actuals_through 2026-07.

### Phase 3 — CapEx & Depreciation (DONE, tested iteration_10, June 2026)
Live under /planning/capex, 5 tabs: WBS Projects, Capital Planning, Non-Project, Valid Combinations, Review.
- WBS: auto project codes {CostCentre}_{YY}_{Seq} (e.g. CC200_27_001), embedded tasks (auto task_no, useful_life inherited from asset_category master, even/manual spread within budget window).
- Capital Planning (derived): capitalisation date = MAX task end_date per project; straight-line dep = asset_cost/life from cap month (depreciation_series in epbcs_calc.py).
- Non-Project assets: auto codes {CC}_{Seq}, asset_cost = units × rate, dep from capitalization_start, salvage supported.
- Valid Combos: epbcs_valid_combos pairs; CC with no combos allows all; validation 400 on task/asset create.
- Review: aggregated capex + depreciation by cost_centre × asset_category (WBS allocations + asset purchase month cost + all dep).
- Endpoints: POST /api/epbcs/projects[/list], POST/DELETE projects/{id}/tasks/{no}, POST /api/epbcs/capital-planning, POST /api/epbcs/assets[/list], GET/POST /api/epbcs/valid-combos, POST /api/epbcs/capex-review. Collections: epbcs_projects, epbcs_assets, epbcs_valid_combos. CapEx POV: entity|division|scenario|version.
- Frontend: CapexSection.jsx (tabs+WBS), CapexAnalysis.jsx. Demo data preserved: project CC200_27_001 + asset CC100_001 in POV E100/D30/BUD/V1.

### Phase 4 — Workforce Budgeting (DONE, tested iteration_11, June 2026)
Live under /planning/workforce, 4 tabs: Existing Employees, New Hires, Pay Scales, Review.
- Pay scales: epbcs_pay_scales {scale_type grade|position, code, employee_category, rates{acct:monthly}}. Hire compensation = grade rates overridden by position rates × headcounts, from start month.
- Employees: epbcs_employees (POV entity|division|scenario|version) with monthly{acct:amt} applied to all window months. Demo seed POST /api/epbcs/workforce/seed-demo {pov} (12 scales + EMP001-005).
- Review: per salary account (budget_method=workforce) existing/new_hires/total.
- Endpoints: GET/POST /api/epbcs/pay-scales, POST /api/epbcs/employees[/list], /api/epbcs/new-hires[/list], /api/epbcs/workforce-review, DELETE employees/{id}, new-hires/{id}. Frontend: WorkforceSection.jsx.

### Phase 5 — Financials, Approvals, Dashboards (DONE, tested iteration_11, June 2026)
- Income Statement (derived, POST /api/epbcs/income-statement): consolidates revenue/opex grid lines (all sub-POVs of entity/division/scenario/version, recomputed via calc engine incl driver formulas), contracts, workforce totals, capex depreciation. Actual months added once at entity level. net_income per month. 36-month view.
- Balance Sheet: reuses BudgetGrid with form fin_balance_sheet (Asset/Liability/Equity accounts; 6 seeded: 10100,12100,20100,21100,30100,30200).
- Approval workflow: epbcs_approvals per (pov_key 4-part, section in revenue/opex/capex/workforce/financials). Transitions: submit(first_pass|rejected→under_review, roles admin/preparer/alt_preparer), approve/reject(under_review→, roles admin/reviewer), reopen(admin). Approved ⇒ _assert_unlocked raises 423 in budget-line/contracts/projects/tasks/assets/employees/hires writes. Full audit history array.
- Dashboards: POST /api/epbcs/dashboard → KPIs (revenue/opex/workforce/capex/depreciation/net_income/headcount/new_headcount) + 24-month series; recharts UI (DashboardsSection.jsx).
- FinancialsSection.jsx (income/balance/approvals tabs). ScaffoldSections.jsx deleted — ALL 7 EPBCS sections now live.

### Oracle TB → EPBCS Actuals sync (DONE, self-tested, June 2026)
- POST /api/epbcs/actuals/sync-tb {entity, ledger_id?} (admin): loads epm_trial_balances/lines for actual months into epbcs_actuals (source oracle_tb). Latest TB per period wins; sign: Revenue/Liability/Equity = credit−debit, Expense/Asset = debit−credit; TB account segment must equal EPBCS account code; unmatched codes reported.
- GET /api/epbcs/actuals/status: coverage per entity×source.
- UI: Setup → Budget Cycle → "Actuals Sources" card (status table, entity+ledger selects, sync button, result banner). Verified end-to-end with manual TBs (340,000 = 345k cr − 5k dr flowed into grid Jan-26), then cleaned up and demo actuals restored (preview currently all-demo).

### EPBCS navigation restructure (DONE, self-tested, June 2026)
- Horizontal section tabs + pill sub-tabs removed. All navigation now in left sidebar under "Planning & Budgeting": 7 sections vertical, each with nested sub-menu items (auto-expand when section active). Routes /planning/:section/:sub (e.g. /planning/workforce/hires). Data-testids: nav-epbcs-{section}, nav-epbcs-{section}-{sub}.
- Section components accept `sub` prop (SetupSection, RevenueSection, OpexSection, CapexSection, WorkforceSection, FinancialsSection); old tab-bar testids (capex-tabs-*, workforce-tabs-*, financials-tabs-*, epbcs-setup-subtab-*, revenue-tabs-*, opex-tabs-*) REMOVED — future tests must use sidebar links.

### Email notifications + Excel exports (DONE, self-tested, June 2026)
- Approval emails (reuses email_helper.py M365 SMTP): submit → reviewers+admins; approve/reject → preparers/alt_preparers + last submitter (actor excluded). Sent via BackgroundTasks; response includes "notified" list; ApprovalsTab shows green info line. Branded navy/gold HTML template (_render_approval_email in epbcs.py). Verified real delivery to admin@digitrans.partners.
- Excel exports: POST /api/epbcs/export {report: income_statement|balance_sheet|capex_review, pov} → xlsx StreamingResponse (openpyxl added to requirements.txt; builders in /app/backend/epbcs_excel.py). Grid computation refactored into _compute_grid; capex review into _capex_review_data. Frontend ExportButton (povUtils.jsx, testid export-{report}) on Income Statement, Balance Sheet grid header, CapEx Review.

### Fix: EPBCS missing from Users & Access menu manager (DONE, June 2026)
- Root cause: MENU_CATALOG in /app/backend/erp_agents_catalog.py lacked "epbcs", so the Admin → Users & Access drawer couldn't show/toggle the Planning & Budgeting menu (main-menus count also excluded it).
- Fix: added {"key":"epbcs","label":"Planning & Budgeting (EPBCS)"} to MENU_CATALOG; defaults_by_role now include it. Verified drawer shows toggle ON for karthikk@digitrans.partners; PUT /erp-agents/admin/users/{id}/menus accepts epbcs.
- Note: karthikk's company is "Digitrans Partners" (tenant co:digitrans-partners), distinct from admin/product ("Vakuai" → co:vakuai). EPBCS data + Setup→User Access are tenant-scoped by company, so karthikk plans in his own tenant workspace unless his company is changed to Vakuai.

### EPBCS executive restyle (DONE, tested iteration_12, June 2026)
- "Executive Control Room" design per design_agent blueprint (/app/design_guidelines.json): navy #0B1E3F + gold #C8A24B accents, rigid rounded-sm corners, slate borders, tabular-nums.
- EpbcsPage: compact white header with gold breadcrumb (Planning & Budgeting / {sub}) + section title; full-width content on #F8F9FA.
- PovBar → divide-x toolbar with borderless bold navy selects; ExportButton → white secondary w/ green accent; Btn → navy w/ gold focus ring.
- BudgetGrid + Income Statement: sticky top headers (#F1F5F9) + sticky first column w/ shadow, zebra rows, amber (#FFFBEB/#C8A24B) editable-cell focus, grey actuals.
- Dashboards KPIs: border-l-4 colored cards, 26px light values, net income red when negative.
- Sidebar EPBCS group: gold left-border active states (section + sub items) instead of blue fills.
- All frontend flows regression-tested (iteration_12): sidebar nav, setup CRUD, grid editing persistence, contracts, capex, workforce, financials, approvals, dashboards, EPM + Admin pages. Data preserved.

### EPM + P2P executive restyle (DONE, self-tested, June 2026)
- Same Executive Control Room tokens applied to epm/EpmPage.jsx, epm/PlanTab.jsx, p2p/P2PCompliancePage.jsx (bulk: #0020C2→#0B1E3F, rounded-xl/lg/full→rounded-sm, gray→slate, blue-50→navy/5). EPM tab bar: gold underline active state.
- Shared PageHeader.jsx restyled (compact py-4, gold eyebrow, 2xl semibold title) — propagates the coherent look to ALL internal pages (Telecom, Finance Efficiency, Treasury etc).
- Verified via screenshots: EPM (COA + Trial Balances tabs) and P2P Compliance render correctly; functionality untouched (styling only). Marketing site untouched.

## Reporting Agent — Oracle Fusion BI Publisher (DONE, tested iteration_13, June 2026)
Standalone menu (key `reporting_agent` in MENU_CATALOG, backfilled to all users) with its own
Fusion connection (encrypted at rest, env ORACLE_FUSION_* fallback) — applicable across ERP, not
tied to EPM. All Fusion calls over SOAP PublicReportService / CatalogService v2.
- Backend: `/app/backend/routes/reporting_agent.py` + `/app/backend/oracle_bip_reporting.py`
  - GET/POST /api/reporting/connection, POST /api/reporting/connection/test
  - GET /api/reporting/catalog?folder= (lazy browse), POST/GET /api/reporting/scan (full walk, cached per tenant in `reporting_scans`)
  - GET /api/reporting/report/parameters?path=, POST /api/reporting/report/run (pdf/xlsx/csv/html/xml/rtf download)
  - GET /api/reporting/datamodel/sql?path= (downloads .xdm, extracts SQL datasets)
- Frontend: `/app/frontend/src/pages/reporting/` (ReportingPage, CatalogSection, QueriesSection, ConnectionSection, ReportRunner/SqlViewer), routes /reporting/:section, sidebar group in AppLayout. Navy/Gold executive design.
- Collections: `reporting_connections`, `reporting_scans`.
- Regression suite: /app/backend/tests/test_reporting_agent.py (8 cases, live Fusion).

### Backlog after Reporting Agent
- P1: LOV dropdowns for report parameters (Menu UIType) via getReportParameters value lists
- P1: Schedule/email report runs
- P2: Global command palette (Ctrl+K) across modules

### LOV dropdowns for report parameters (DONE, self-tested live, June 2026)
- get_report_parameters now parses listOfParamNameValues properly: lovLabels+values zipped into `lov:[{label,value}]` per param (e.g. "201 Ledger" → ledger ID).
- ReportRunner renders: single Menu → select with "— select —"; multi Menu → native multi-select (size 5); non-LOV multi → comma-split text. Empty params omitted from run payload.

### Reporting Agent — Ask AI (DONE, self-tested live incl. multi-turn, June 2026)
Natural-language report running: "GL balances for 201 Ledger, May-26 as excel" → AI picks report,
fills LOVs, prepares run plan.
- Backend: /app/backend/reporting_ai.py (2 LLM phases via emergentintegrations LlmChat, LLM_DEFAULTS.parse
  = claude-sonnet-4-5, Emergent key). Endpoints: POST /api/reporting/ai/chat {message, session_id},
  GET/DELETE /api/reporting/ai/history. Sessions in `reporting_ai_sessions` (per tenant+user, last 40 msgs).
- Flow: pick_report (catalog index from cached scan; actions run/clarify/chat) → get_report_parameters
  (live SOAP) → fill_params (hints keyed by real param names) → resolve_hints (Python match vs LOV
  labels/values, exact-first). Proposal = {path, name, format, values, resolved, unresolved}.
- Frontend: AiSection.jsx chat UI at /reporting/ai (default section), suggestion chips, proposal card
  renders prefilled ReportRunner (new initialValues/initialFormat props). Sidebar "Ask AI" link.
- Requires a catalog scan first (needs_scan reply if index empty).
- Verified live: single-turn (201 Ledger/May-26/xlsx resolved correctly), multi-turn ("same but for
  June 2026 as PDF" kept ledger, switched period+format), UI render + history restore.

### Reporting Agent — AI report analysis in chat (DONE, self-tested live, June 2026)
"Run & Summarize" button on AI proposal cards → POST /api/reporting/ai/analyze {path, name, parameters,
session_id}: runs report in best data format, converts to text, LLM (LLM_DEFAULTS.insights) produces
{headline, bullets, top_items} → AnalysisCard in chat, persisted to session.
- Format discovery: get_report_definition (SOAP getReportDefinition) returns parameters + allowed
  formats + default_format. /reporting/report/parameters now returns formats; ReportRunner dropdown
  restricted to allowed formats; AI proposal format validated against allowed.
- output_to_text converts csv/xml/html (strip), xlsx (openpyxl), excel .xls (xlrd — newly added dep).
  Analysis format preference: csv > xml > xlsx > excel > html.
- run_report no longer rejects unknown formats (pptx/docx added; octet-stream fallback).
- Verified live: Balance Sheet Report (MHI Ledger, Dec-25) → real variance analysis (retained earnings
  -87%, equity -65.8% YoY). Known Fusion-side quirks (not our bugs): 'GL Balance and YTD Report' fails
  with ORA-01427 (report SQL bug, fails in Fusion UI too); 'XXMHI Trail Balance Report' has fragile
  date parsing; very heavy reports may exceed the ~100s ingress limit (future: background job + poll).

## EPBCS Testing Feedback (user doc, July 2026) — phased fixes
Full feedback in Vaku_Planning and Budgeting_Testing.docx. Plan approved A→B→C→D→E.

### Phase A — Masters & validation (DONE, tested iteration_14 frontend 100% + backend curl, July 2026)
- upsert_dimension rewritten: create vs edit (by id); duplicate code → 400; code change blocked when
  referenced (_dim_referenced checks budget_lines/actuals/projects/assets/employees/combos/pay_scales etc.);
  mandatory: entity.base_currency (must exist in Currency masters), account.account_type (no None),
  asset_category.useful_life_months > 0.
- Employees: duplicate employee_code on create → 400; Basic Salary (account name ~ /basic/i,
  budget_method=workforce) mandatory > 0; negative salaries rejected. Pay scales: same basic+positive rules.
- Contracts: contract_value must be > 0. WBS tasks: total_budget/allocations >= 0. Assets: units/rate/salvage >= 0.
- Frontend: MastersTab edit flow (pencil, Code locked while editing, Cancel), Base Currency dropdown from
  Currency masters, required * labels, save disabled until required filled, sonner error toasts everywhere;
  employee edit (code locked) + save disabled without basic salary; contract value min=0.

### Remaining phases (NOT STARTED)
- Phase B: Baseline Methods engine for Rev/OpEx Driver & Other + Balance Sheet — Baseline Value LOV
  (Prior Month / CY Budget / CY Value / Avg of CY Value; Forecasting scenario: 3 options, Budgeting: 4),
  actuals+forecast blending per examples in doc; Increment % enabled only when Method=Calculated;
  pre-cycle months auto-filled with actuals read-only.
- Phase C: CapEx — WBS spread Even/Manual within task window only; valid combos ENFORCED incl. block when
  none assigned (note: _combo_ok exists, verify empty-assignment blocking); CapEx Review Total = full asset
  cost at Project / Asset Purchase level.
- Phase D: Approval assignment setup (Owner/Alt Owner/Reviewer per form × Entity/Division/Scenario/Version);
  Action button (Take Ownership/Assign/Promote/Approve/Reject/Reassign/Comment with tagging+attachments,
  visible in approval history); IS depreciation → GL account per asset category mapping.
- Phase E: Excel upload for masters + budget data with duplicate/member validation. ✅ DONE (July 2026)

### Phase B — Baseline Methods engine (DONE, unit-tested + curl + UI smoke, July 2026)
- compute_series (epbcs_calc.py) rewritten to feedback semantics: prior_month (chained ×factor);
  cy_budget (forecast months = stored CY value, budget months = stored CY same-month ×factor);
  cy_actual (budget months = CY value actual-or-forecast ×factor; CY forecast months = stored);
  cy_avg (forecast month = avg of preceding CY values; budget months = avg of all 12 CY values incl.
  forecasts). Unit tests pass exactly per doc examples.
- Scenario-aware LOV: _scenario_baselines — Forecast-type scenario excludes cy_actual (3 options),
  others get 4. budget-grid returns it; budget-line save validates it (400 on cy_actual in Forecast).
- BudgetGrid.jsx: labels renamed (Current Year Budget / Current Year Value / Average of CY Value);
  CY forecast cells editable for calculated rows with cy_budget/cy_actual baseline (they are the
  stored inputs). Increment %/Baseline already gated behind Method=Calculated (pre-existing).
- Applies to revenue_other/driver, opex_other/driver AND fin_balance_sheet (all use budget-grid).

### Phase C — CapEx fixes (DONE, tested iteration_15 frontend 100% + backend curl, July 2026)
- WBS spread: Even = auto-spread across task start–end (within budget window); Manual = month inputs
  ONLY within task period (frontend task-alloc-YYYY-MM inputs, Total Budget disabled = sum of months;
  backend drops out-of-period months and sets total_budget=sum). Task date-order validation.
- Valid combos ENFORCED (_combo_check): category required; no categories assigned to CC → creation
  blocked with clear message (tasks AND asset purchases); frontend filters category dropdowns to valid
  ones and shows amber warning when none (no-combos-*, asset-no-combos).
- CapEx Review restructured: rows per Project / Asset Purchase (source badge, code, name) with
  "Total Asset Cost" = full cost independent of monthly allocation; footer Total CapEx = sum of full
  costs. Excel export (wb_capex_review) updated to same shape.
- NOTE: testing agent may revert edits via git — after any test run, verify recent code edits persisted
  (one upsert_task edit from Phase A was silently reverted and re-applied in Phase C).

### Phase D — Approval workflow + IS depreciation mapping (DONE, tested iteration_16 92%→100% after
workforce button fix, July 2026)
- Workflow assignments: epbcs_workflow_assignments {section, entity, division, scenario, version,
  owner, alt_owner, reviewer}; CRUD GET/POST/DELETE /api/epbcs/workflow-assignments (admin, dup check,
  blank POV field = wildcard, most-specific match wins via _assignment()).
- approval_action rewritten: actions take_ownership / assign / reassign / promote(alias submit) /
  approve / reject / reopen(admin) / comment. Assignment-restricted: assigned forms promote=owner/alt,
  approve/reject=reviewer (admin bypass); unassigned falls back to roles. Entries carry comment, tag,
  attachments. Emails: promote→assigned reviewer; approve/reject→owner+alt (or role broadcast).
- Attachments: POST /api/epbcs/approvals/upload (multipart, 5MB cap, base64 in epbcs_approval_files),
  GET /api/epbcs/approvals/file/{fid}.
- Frontend: WorkflowActions.jsx ActionButton (+dialog with status/assignment info, action select,
  comment, tag, multi-file attach) mounted via PovBar `extra` prop on Revenue/OpEx grids (BudgetGrid),
  CapEx WBS, Workforce Existing, Financials Income. WorkflowSetupTab at /planning/financials/workflow
  (sidebar link added). Approvals history renders action labels, gold tag chip, 📎 attachment links.
- IS depreciation: _dep_by_account groups by asset category attr depreciation_expense_account
  (fallback 70100); income statement depreciation section = one row per GL account.
- INCIDENT: my WorkforceSection edit left stray tokens → frontend compile fail; testing agent fixed.
  Workforce ActionButton was missing → re-added + screenshot verified.

### Phase E — Excel Data Import (DONE, curl + UI E2E tested, July 2026)
- Backend: epbcs_upload.py (template builders + parsers). Routes in routes/epbcs.py:
  GET /api/epbcs/upload/template?kind=masters|budget (styled .xlsx; budget template has plannable
  month columns + Valid Forms sheet); POST /api/epbcs/upload/masters (admin-only, reuses
  upsert_dimension → duplicate-in-file AND duplicate-in-DB rejected, mandatory attrs enforced,
  currency-first ordering); POST /api/epbcs/upload/budget (unknown form/account/entity/division/
  cost centre/currency/scenario/version rejected, actual/closed months rejected, negative or
  non-numeric values rejected, merges into existing budget lines via save_budget_line).
- Frontend: DataImportTab.jsx at /planning/setup/import (sidebar "Data Import" under Setup &
  Masters). Two cards (masters/budget): download template, choose file, Upload & validate,
  imported/rejected counts + per-row rejection reason table. testids: data-import-tab,
  template-btn-*, file-input-*, upload-btn-*, import-result-*, import-error-*-{row}.
- Verified E2E (curl + Playwright UI): masters 3 imported / 3 rejected (dup-in-file E900,
  dup-in-DB E100, missing Base Currency); budget 1 imported / 5 rejected (unknown account,
  unknown entity, closed month 2026-05, negative value, bogus form). Test dims cleaned up after.
- GOTCHA: a search_replace edit to SetupSection.jsx was silently lost (webpack kept stale module);
  had to re-apply the view-list edit + restart frontend. Always grep the served bundle if a UI
  change doesn't appear.

### Planning & Budgeting AI Assistant (DONE, tested iteration_17 100%/100%, July 2026)
- User choices: full read scope + updates (budget values, master name/attrs, cycle settings),
  floating chat button on every EPBCS screen, confirm-before-apply for ALL writes,
  Claude Sonnet 4.6 via Emergent LLM key.
- Backend: /app/backend/epbcs_ai.py — run_agent JSON tool-loop (model replies ONLY JSON:
  {action:tool|final}; max 8 turns; history injected in system prompt). Model anthropic/
  claude-sonnet-4-6. Tools: get_context (cycle+settings+all dims incl parent_code+forms+role),
  get_budget_grid, list_contracts, list_capex, list_workforce, list_approvals, get_dashboard,
  get_role_matrix, propose_budget_update / propose_master_update / propose_cycle_update.
- Routes (routes/epbcs.py "AI Assistant" section, register now takes emergent_key, server.py
  passes EMERGENT_LLM_KEY): POST /api/epbcs/ai/chat {session_id,message} → {reply, proposals[]};
  GET /api/epbcs/ai/history?session_id; POST /api/epbcs/ai/confirm {proposal_id} (applies via
  save_budget_line merge / upsert_dimension / save_settings — existing perm checks enforce
  admin/input rights); POST /api/epbcs/ai/dismiss. Collections: epbcs_ai_messages,
  epbcs_ai_proposals (status pending/applied/dismissed).
- Proposal validation (_ai_validate_*): POV members must exist, months must be open
  (> actuals_through), values numeric >= 0, master must exist, cycle keys whitelisted + YYYY-MM.
- Frontend: /app/frontend/src/pages/epbcs/AiAssistant.jsx mounted in EpbcsPage — gold FAB
  (ai-assistant-fab), panel (ai-assistant-panel), input/send (ai-chat-input/ai-send-btn),
  thinking indicator, proposal cards (ai-proposal-{id}, ai-confirm-/ai-dismiss-), new chat
  (ai-new-chat-btn), session in localStorage epbcs_ai_session, **bold** rendering (no md tables).
- Testing: iteration_17.json — 7 backend pytest cases (/app/backend/tests/test_epbcs_ai.py,
  reusable) + full frontend flows, 100% both. AI calls take 15-90s; tests use 180s timeouts.
- Pre-existing non-blocking console hydration warning on masters Select flagged by tester;
  no span-in-option exists in source (dev-overlay artifact).

### Testing V2 feedback — Phases A-F (ALL DONE, July 2026)
User doc: Vaku_Planning and Budgeting_Testing_V2.docx. Executed A→B→C→D→E→F, all confirmed by user.
- Phase A (iteration_18): masters mandatory * (Code/Name everywhere, 4 GL accounts on asset
  categories mandatory, useful life positive integer); removed Division Code col (cost centres),
  Type col (scenarios/versions), Budget Year field (cycle); Base Currency = LOV of currency dim.
- Phase B (iteration_18): masters template/export = ONE SHEET PER DIMENSION (DIM_SHEETS in
  epbcs_upload.py, sheet name ↔ dim_type); per-form budget template (GET upload/template?kind=
  budget&form=X&<pov>) prefilled with valid accounts + POV; Template/Import buttons in every
  budget grid toolbar (ImportExportTools in BudgetGrid.jsx).
- Phase C (iteration_18) ENGINE CHANGE: per-row DUAL calc settings — baseline_fc/increment_fc
  (forecast window = CY months after actuals_through; LOV prior_month/cy_budget/cy_avg) and
  baseline_bud/increment_bud (budget window; + cy_actual). compute_series in epbcs_calc.py takes
  both pairs; _calc_cfg in routes/epbcs.py maps legacy single-baseline docs. Grid shows 4 columns.
  Manual values must be positive (400 + UI toast). grid response: baselines_fc/baselines_bud.
- Phase D (iteration_18): contracts — mandatory fields, manual spread restricted to contract
  period + monthly total MUST equal contract value (draft form has per-month inputs + live total
  indicator); WBS tasks — mandatory fields, manual outside task period → 400, project & task EDIT
  pencils; assets — useful life field REMOVED (always from category), units positive integer,
  mandatory fields, asset edit pencil.
- Phase E (iteration_18): employees — 5 mandatory fields + dup code rejected; new hires — all
  fields mandatory, headcounts positive integer.
- Phase F (iteration_19, 19/19 backend + full frontend): NEW approval state machine:
  draft → take_ownership → first_pass → (clarify ⇄ awaiting_clarification) → promote →
  under_review → approve→approved / reject→first_pass; reopen (admin) approved→first_pass;
  reassign transfers owner; legacy aliases assign≡clarify, submit≡promote; 'rejected' status
  mapped to first_pass. _assert_unlocked(tid, section, pov, user): under_review/approved →
  423 for all; first_pass → only owner/alt/admin edit; awaiting_clarification → only
  clarification assignee/admin edit. Item comments: /api/epbcs/comments (+/list, DELETE) stored
  in epbcs_item_comments keyed by item_key; ItemComments.jsx + useCommentCounts mounted on grid
  account rows (key form:code), project cards, task rows, asset rows, contract rows.
  WorkflowActions.jsx ACTIONS_BY_STATUS drives the action dialog; ApprovalsTab has Take
  Ownership/Promote buttons + Draft/Awaiting Clarification badges.
- Tests: /app/backend/tests/test_epbcs_phase_f.py (19 pytest cases, reusable).
- NOTE: auth/register rejects .test TLD emails (EmailStr).

### AI Agent Testing feedback (Vaku_Planning and Budgeting_Agent_Testing.docx) — ALL FIXED (July 2026)
7 test cases for the Planning AI assistant; TC1/3/4 already passed. Fixed:
- TC2 propose_master_create tool: new member creation with uniqueness check (duplicate code
  rejected pre-proposal), mandatory attrs via _validate_dim_attrs; confirm re-checks uniqueness.
- TC5 list_capex now accepts PARTIAL POV (any of entity/division/scenario/version → pov.{k}
  query) so "projects for E100" finds items across divisions; each result carries its full pov.
- TC6 propose_project_create (project+tasks, combo check per task, project_code auto CC_YY_Seq
  via upsert_project; tasks applied via upsert_task on confirm) and propose_asset_create
  (mandatory fields, whole-number units, combo check, asset_code + useful life auto).
- TC7 get_capex_summary tool → _capex_review_data: budgeted capex + depreciation by month/item.
- Also: list_valid_combos tool; system prompt now enforces GUIDED step-by-step creation
  (one question per turn, app field order, show valid options) and step-by-step POV gathering;
  MAX_TURNS 8→10; AiAssistant ProposalCard labels for new kinds.
- Self-tested E2E via curl: E100 project retrieval across POVs, capex+depn summary (468k/214k),
  CC950 creation+confirm, CC100 duplicate rejected with no proposal, asset CC100_002 created
  (life 36 from category), project CC100_27_001 with even-spread task. All test data cleaned.

### BUGFIX (July 2026): Non-Project assets white screen
- Cause: `const commentCounts = useCommentCounts("capex", pov)` line in AssetsTab
  (CapexAnalysis.jsx ~line 92) was SILENTLY LOST during a parallel edit while row JSX referenced
  commentCounts → ReferenceError → blank page whenever asset rows rendered (empty state was fine).
- RECURRING TOOL ISSUE: search_replace edits have been silently dropped 3x in this codebase
  (SetupSection view list, _calc_cfg helper, this hook). ALWAYS re-grep the file after batched
  parallel edits that add referenced symbols.

### Masters export round-trip (DONE, curl + UI E2E tested, July 2026)
- GET /api/epbcs/upload/export-masters — all current dimension masters pre-filled in the upload
  template format (build_masters_export in epbcs_upload.py). MASTERS_COLS/ATTR_MAP extended to 18
  cols for lossless round-trip: Driver Formula, Asset/Accum Deprn/CIP Cost Accounts, Unit, Formula
  Hint. useful_life_months coerced to int in parse_masters (Excel 240.0 would break int() consumers).
- POST /api/epbcs/upload/masters accepts optional form field mode=upsert: existing (dim_type, code)
  → update via upsert_dimension id path; response {created, updated, failed, errors}. Default
  create mode unchanged (duplicates rejected). Duplicate-in-file still always rejected.
- UI (DataImportTab masters card): "Export current masters" gold button (export-btn-masters),
  "Update existing members" checkbox (update-mode-checkbox-masters), "N updated" badge
  (updated-count-masters). Verified: export 53 rows → offline rename → upsert re-upload 53 updated,
  rename applied, attrs intact; create mode on same file → 53 rejected as duplicates.

### Commodity Asset Management module (DONE, fully tested — July 2026)
RightAngle-inspired CTRM for crude, refined products & biofuels. User confirmed full scope.
- Backend: /app/backend/routes/commodity.py (registered in server.py as "cam"). Endpoints /api/cam/*:
  masters (commodity/location/counterparty/transport_mode CRUD w/ duplicate-code rejection),
  deals (buy/sell, fixed/formula price, full validation, delete blocked if movements exist),
  movements (nominated vs actual, pipeline/vessel/rail/truck), tickets, reconciliation
  (ticketed vs actual, 0.5% tolerance → matched/exception/missing_ticket + orphans), inventory
  (opening + receipts − deliveries = closing, valued at market), dashboard (net positions,
  inventory value, recon stats), seed-demo (idempotent), AI agent (/cam/ai/chat|history|confirm|
  dismiss — reuses epbcs_ai.run_agent with CAM_PROMPT, proposal cards: deal_create/deal_update/
  movement_update). Collections: cam_masters, cam_deals, cam_movements, cam_tickets, cam_stocks,
  cam_ai_proposals, cam_ai_messages. Tenant = co:<company>.
- Frontend: /app/frontend/src/pages/commodity/ — CommodityPage.jsx (/commodity/:section),
  CamDashboard, CamDeals, CamMovements, CamInventory, CamReconciliation, CamMasters, camCommon.jsx
  (re-exports epbcs/common + Badge/KPI/Th/useMasters). Sidebar group "Commodity Asset Mgmt"
  (canSee("commodity"), menu key added to MENU_CATALOG + server.py backfill).
- AiAssistant.jsx (epbcs) parametrized: base/title/fabLabel/storageKey/placeholder/hint props;
  EPBCS uses defaults, CAM passes base="/cam/ai". EPBCS regression verified.
- Testing: iteration_20.json — 16/16 backend pytest PASS (/app/backend/tests/test_cam.py),
  100% frontend flows. Known: D-2026-0003 now 'scheduled' (AI confirm test).
- Dev-only note: visual-editor tooling emits <span>-in-<option> hydration warning on selects
  (not app code, absent in prod build).

## Remaining backlog
- P1: Global command palette — DONE (July 2026)
- P2: "My Tasks" workflow inbox — DONE (July 2026)
- Refactor (when stable): split routes/commodity.py (~700 lines) into cam/ submodules

### Global command palette Ctrl/Cmd+K (DONE, self-tested E2E — July 2026)
- /app/frontend/src/components/layout/CommandPalette.jsx: shadcn CommandDialog (cmdk), static
  CATALOG of all module pages grouped by menu key, permission-aware via canSee + isProductAdmin
  (admin/vakuai_db groups product_admin only). Navigation only per user choice.
- AppLayout: "Search… Ctrl K" trigger button (command-palette-trigger) above sidebar nav,
  paletteOpen state, palette mounted next to global modals. Hotkey listener in palette.
- Tested: trigger visible, Ctrl+K opens, typing "trade" surfaces Trade Capture, select navigates
  to /commodity/deals. testids: command-palette-input, palette-item-<route-with-dashes>.

### "My Tasks" workflow inbox (DONE, self-tested E2E — July 2026)
- Backend: /app/backend/routes/my_tasks.py (registered in server.py). GET /api/my-tasks aggregates:
  (1) treasury pending transactions for checker/admin/product_admin roles (→ /approvals),
  (2) EPBCS approval workflow items where user must act — under_review & user is matched assignment
  reviewer or admin ("Review & approve"), awaiting_clarification & user is clarification_assignee,
  draft/first_pass & user is owner ("Submit for review") (→ /planning/financials/approvals),
  (3) pending AI proposals raised by the user in epbcs_ai_proposals + cam_ai_proposals.
  Returns {tasks:[{source, source_label, title, detail, action_label, link, at, kind}], count}.
  Assignment wildcard-match logic replicated standalone (POV keys entity/division/scenario/version).
- Frontend: /app/frontend/src/pages/MyTasksPage.jsx (/my-tasks route) — grouped cards per source
  with counts, time-ago, deep-link buttons, "all caught up" empty state. Sidebar: pinned "My Tasks"
  NavLink under search button with live gold count badge (refetched on route change). Command
  palette: ungated "Workflow" group entry.
- Tested: curl (13 tasks: 12 treasury + 1 EPBCS first_pass owned by admin), screenshot (badge=13,
  2 groups, deep link → /approvals). testids: nav-my-tasks, my-tasks-badge, my-tasks-count,
  tasks-group-<source>, task-open-<source>-<i>.

### Refactor: routes/commodity.py split into package (DONE, regression-tested — July 2026)
- Deleted 694-line routes/commodity.py; new package routes/commodity/ with identical API surface:
  __init__.py (register orchestrator, same signature — server.py unchanged), helpers.py (tid_of,
  now_iso, constants, codes, next_no, validate_deal, upsert_deal, upsert_movement, inventory,
  reconciliation, dashboard — all take db as first arg), masters.py, deals.py, movements.py,
  backoffice.py (tickets + /cam/reconciliation), inventory.py (+/cam/stocks, /cam/dashboard),
  demo.py (seed data), ai.py (CAM_PROMPT, validators, tool exec, chat/history/confirm/dismiss).
- AI confirm now calls helpers.upsert_deal/upsert_movement directly (was route-fn call).
- Verified: 16/16 pytest regression (tests/test_cam.py) incl. AI proposal→confirm E2E.

### Voice agent for AI assistants — ElevenLabs (DONE, self-tested E2E — July 2026)
- User provided ElevenLabs API key (in backend/.env: ELEVENLABS_API_KEY; ELEVENLABS_VOICE_ID
  optional override, defaults to premade Rachel 21m00Tcm4TlvDq8ikWAM — do NOT call
  voices.get_all, first key lacked voices_read scope). User upgraded to PAID plan (free tier is
  blocked from datacenter IPs: "detected_unusual_activity").
- Backend: /app/backend/routes/voice.py (registered in server.py). POST /api/voice/transcribe
  (multipart audio → ElevenLabs scribe_v1 STT → {text}); POST /api/voice/tts ({text} →
  eleven_multilingual_v2 mp3_44100_128 → audio/mpeg bytes; strips **/bullets, 2500-char cap).
  SDK: elevenlabs 2.57.0 (AsyncElevenLabs), added to requirements.txt.
- Frontend: shared AiAssistant.jsx — push-to-talk mic button (MediaRecorder webm → transcribe →
  auto-send as chat message) + per-assistant-message "Listen" button (on-demand TTS playback,
  per user's "always ask" choice; Stop toggle, single-audio management). Works on BOTH Planning
  AI and Commodity AI (shared component). testids: ai-mic-btn, ai-listen-<idx>.
- Tested: TTS 200 (98KB mp3, 1.6s), STT round-trip transcribes TTS output verbatim (0.6s),
  external URL 200 both endpoints, UI Listen click → /voice/tts 200 via ingress.

### Voice picker & cloning in LLM Settings (DONE, self-tested E2E — July 2026)
- Key rotated twice: FINAL working key is unrestricted (in backend/.env). Restricted keys fail
  with missing_permissions (voices_read / voices_write / text_to_speech per scope).
- Backend routes/voice.py extended (register now takes db; server.py updated):
  GET /api/voice/voices (admin; library + selected), POST /api/voice/select (admin; persists to
  db.voice_settings {key:"tts_voice"}, cache invalidated), POST /api/voice/preview (admin; short
  TTS sample with any voice), POST /api/voice/clone (admin; multipart name+files →
  client.voices.ivc.create). _voice_id(): db → env → Rachel default. Upstream errors now
  HTTPException(500) not 502 (ingress/Cloudflare replaces 502 bodies with HTML).
- Frontend: /app/frontend/src/pages/admin/VoiceSettings.jsx mounted at bottom of LlmSettingsPage.
  Voice library list (preview play/stop, Use button, Active badge + "Active:" label since default
  Rachel may not be in account library), clone panel (name + multi audio upload).
- Tested E2E via curl: 21 voices listed, preview 200 (59KB), select persists (survives re-fetch),
  TTS uses newly selected voice, clone created voice KlPEaGhJHL4B6T7qTZB9 from a 360KB TTS-made
  sample (then deleted via direct API; selection restored to Rachel). Screenshot: section renders.
- testids: voice-settings-section, voice-row-<id>, voice-preview-<id>, voice-select-<id>,
  voice-active-badge, voice-active-label, clone-name-input, clone-files-input, clone-create-btn.

### ALLaM (SDAIA Arabic LLM) via IBM watsonx.ai (DONE, self-tested — Aug 2026)
- ALLaM 13B added to LLM_CATALOG as provider "watsonx" (id: allam-1-13b-instruct → sdaia/allam-1-13b-instruct);
  selectable for parse/suggest/insights at product + tenant level, whitelist-aware.
- New /app/backend/watsonx_llm.py: IAM token exchange (cached) + /ml/v1/text/chat call; system msg merged
  into user turn (ALLaM template safety). New endpoints: PUT /api/erp-agents/llm-settings/watsonx (shared
  encrypted key + project_id + region url, product_admin), POST .../watsonx/test (live connection check,
  errors returned as 400 — Cloudflare hijacks 502s).
- Key resolution: tenant BYOK (byok_provider=watsonx + byok_api_key + byok_project_id) > shared config in
  db.llm_settings _id:"watsonx". Emergent key NOT used for watsonx.
- _llm_send() helper in erp_agents.py branches watsonx vs emergentintegrations LlmChat for all 3 call sites.
- UI: WatsonxCard in LlmSettingsPage (key status badge, API key/Project ID/Region inputs, Save + Test
  connection); TenantDrawer BYOK now offers IBM watsonx (ALLaM) with Project ID field.
- NOTE: User has NO IBM key yet — credentials slots are empty; user will paste key in admin UI and hit
  Test connection. IBM lists allam-1-13b-instruct as deprecated in some regions; verify availability.

### Arabic mode for AI Assistant (DONE, self-tested E2E — Aug 2026)
- AiAssistant.jsx: EN/ع toggle in panel header (persisted localStorage vaku_ai_lang), full RTL (dir=rtl),
  Arabic strings dict STR for all chat chrome (empty state, placeholder, listen/stop, proposal card
  confirm/dismiss labels, toasts, thinking indicator). Applies to both Planning (/planning) and
  Commodity AI assistants since component is shared.
- Backend: run_agent(lang) in epbcs_ai.py appends ARABIC_ADDON (final replies in MSA Arabic, codes/tool
  JSON stay English). Both /api/epbcs/ai/chat and /api/cam/ai/chat accept body.lang.
- ALLaM pairing: when lang=ar AND shared watsonx creds configured, allam_arabic_polish() in
  watsonx_llm.py re-renders the reply via ALLaM (silent fallback to Claude's Arabic on any failure).
  Response + stored message carry engine:"allam"; frontend shows small ALLaM badge on those messages.
- BUGFIX: _extract_json in epbcs_ai.py now parses the FIRST balanced JSON object via raw_decode
  (previous greedy regex broke when model emitted multiple JSON objects in one turn — raw JSON leaked
  to user).
- NOTE: environment inotify watch limit keeps breaking hot reload — restart frontend/backend via
  supervisorctl after edits to be safe.

### Oracle Identity & Data Access in Users & Access (DONE, testing agent 100% — Aug 2026)
- Manage drawer (/admin/users) now has "Oracle Identity & Data Access" section per user: all identity
  fields (pod URL + Test, username, password keep-if-blank, procurement BU, BU, legal employer, ledger,
  currency, country) + multi-row Data Access table (columns: BU | Ledger | Inventory Org | Subinventory
  | Asset Book), add/remove rows, live Oracle lookup dropdowns with free-text fallback.
- Backend: user_oracle_profile.data_access list; UserOracleProfileIn.data_access (None ⇒ untouched, so
  self-service ProfileSetupModal POSTs never wipe rows). New endpoints (product_admin only):
  GET/POST /api/erp-agents/admin/users/{user_id}/oracle-profile. Helpers _profile_out/_save_oracle_profile.
- New LOOKUP_CATALOG entries: inventory_orgs (inventoryOrganizations), subinventories (subinventories).
- New component /app/frontend/src/components/erp/OracleIdentityPanel.jsx (exports OracleIdentityPanel,
  LookupInput — reusable typeahead).
- Test file: /app/backend/tests/test_oracle_admin_profile.py (13 cases). Report iteration_21.json.
- NOTE: testing agent overwrote admin@digitrans.partners oracle password with TEST value; username and
  defaults restored, but the Oracle password must be re-entered by the user if needed.

### Agent data-access enforcement (DONE, self-tested E2E — Aug 2026)
- ERP agents now respect user's data_access rows (users with NO rows = unrestricted):
  1. Hard block in _execute_with_payload (erp_agents.py ~1545): non-GET payloads scanned recursively;
     BU/ledger/inventory-org/subinventory/asset-book fields matched by key heuristics
     (_access_category_for_key). Violations → {"status":"access_denied", message with allowed values},
     blocked BEFORE Oracle call, logged to erp_records with status access_denied. Covers prompt runs,
     saved-query replays, and schedules (all go through _execute_with_payload).
  2. LLM steering: llm_parse(access_sets=...) appends "USER DATA ACCESS (STRICT)" section to system prompt.
  3. Lookup filtering: /api/erp-agents/lookups/{business_units|procurement_bus|ledgers|inventory_orgs|
     subinventories|asset_books} rows filtered to allowed values; response gains restricted:true.
- Frontend needs no change: AgentResultPanel renders status + message generically.
- Verified: forbidden BU run → access_denied; allowed BU run → passes to Oracle; user without rows →
  unrestricted; lookups restricted flag.
- GOTCHA (recurring): file-edit tail corruption appeared twice in routes/erp_agents.py (duplicated
  fragments after final `return _run_due_schedules_impl`). If backend fails with SyntaxError near EOF,
  truncate after that return. Also inotify watch limit keeps breaking hot reload — always
  `sudo supervisorctl restart backend/frontend` after edits and verify with ast.parse.
- NOTE: product@ my-profile oracle_username/data_access were cleared (had TEST_ pollution from testing
  agent). admin@ oracle password still needs re-entry by user.

### Access Denied banner in agent result panel (DONE, UI-tested — Aug 2026)
- AgentResultPanel.jsx: when result.status === "access_denied", renders amber warning card
  (data-testid=agent-access-denied) with per-violation rows (access-violation-{i}): offending value,
  category, field path, allowed-value chips, and "ask your administrator" hint. Generic message line
  suppressed for this status. Verified via Playwright with mocked /run response (real response shape
  verified by curl in the enforcement task).

### Qwen (Alibaba DashScope) for Planning & Budgeting chat (DONE, self-tested E2E — Aug 2026)
- /app/backend/qwen_llm.py: resolve_qwen_config(db) (decrypts db.llm_settings _id:"qwen" via JWT_SECRET
  fernet) + qwen_chat_messages (OpenAI-compatible POST {base}/chat/completions, default
  https://dashscope-intl.aliyuncs.com/compatible-mode/v1, model qwen-turbo).
- epbcs_ai.run_agent(qwen=cfg): when cfg present, full tool-loop runs on Qwen with local messages array;
  else falls back to Claude Sonnet 4.6 via emergentintegrations. Returns {reply, engine}. Only the EPBCS
  chat passes qwen (routes/epbcs.py ai_chat); CAM chat unchanged.
- Admin endpoints: PUT /api/erp-agents/llm-settings/qwen {api_key?, base_url?, model?} + POST .../qwen/test.
  GET llm-settings response gains "qwen" status block. UI: QwenCard in LlmSettingsPage under WatsonxCard.
- Chat messages carry engine:"qwen"; AiAssistant badge generalized (shows ALLaM/Qwen).
- Verified: no key → Claude fallback (engine ''); fake key → routed to DashScope (proper invalid_api_key
  401 from Alibaba = endpoint/auth format correct); test endpoint clean 400. Fake key cleared after test.
- USER ACTION PENDING: paste real DashScope key in LLM Settings → "Planning & Budgeting Chat · Alibaba
  Qwen" card, then Test connection.
- UPDATE Aug 2026: user supplied real DashScope key (saved encrypted in db.llm_settings _id:"qwen").
  Test connection OK; live P&B chat verified on Qwen incl. multi-turn session memory (engine:"qwen").

## Session 2026-08-27 — Planning & Budgeting updates per
`Vaku_Planning&Budgeting_MHI_Part 1.docx`, built in this user-confirmed order:

### 1. Product-Based Revenue Budgeting — DONE, tested
- New `product` dimension type (Setup & Masters → Products tab). Demo members
  PROD01/02/03 seeded via "Seed demo masters".
- New form key `revenue_product`. Grid = 3 rows per product (Quantity manual,
  Unit Price manual, Revenue = Qty × Price derived) — reuses existing
  `BudgetGrid.jsx` unmodified (backend shapes rows identically to other forms).
- Backend: `_compute_product_grid()`, wired into `/epbcs/budget-grid` and
  `/epbcs/budget-line` (rejects direct edits to `_REV` codes).
- Account `40150` (Product Sales Revenue SKU) rolls qty×price into the Income
  Statement automatically.

### 2. Hospitality Revenue Budgeting — DONE, tested
- New demo entity `E300` "Vaku Hospitality Group" / division `D40`
  "Hospitality" (AED), seeded from scratch per user's choice.
- New file `backend/epbcs_hospitality.py`: ~35-row catalog (Room & F&B drivers,
  Rooms/F&B/Heritage Village/Health Club/Other revenue) with a generalised
  "prior-month ratio" calc engine (CY forecast) and "same-month / avg / max
  PY-CY ratio" engine (Budget Year). `room_nights` & `avg_room_rate` are the
  only always-manual ("flat") planning assumptions, incl. across Budget Year —
  intentional simplification (a hotel plans its own room count/rate directly).
- Two forms: `revenue_hosp_form1` (CY Forecast, 12 months) and
  `revenue_hosp_form2` (Budget Year, 36 months PY+CY+BY). New frontend
  component `HospitalityGrid.jsx`. "Seed demo data" button populates realistic
  numbers; idempotent upsert.
- Endpoints: `/epbcs/hospitality/grid`, `/line`, `/seed-demo`.

### 3. SLA & Notification Setup + Budget Process SLA Setup — DONE, tested
- New `SlaSettingsTab.jsx` under Financials → "SLA & Notifications".
- SLA rules per status (first_pass / awaiting_clarification / under_review):
  sla_days + remind_before_days, plus a weekdays-only toggle.
  `GET/POST /epbcs/sla-settings`.
- Budget Process SLA Setup: Name + Start Date + linked approval workflows
  (chips from existing `epbcs_workflow_assignments`).
  `GET/POST/DELETE /epbcs/budget-processes`.
- `approval_action` now computes and stores a `due_date` (business-day aware)
  whenever a section enters first_pass / awaiting_clarification / under_review;
  shown as a "Due <date>" / "Overdue" badge on the Approvals tab.
- Background scheduler in `server.py` (5-min tick) sends real reminder emails
  (remind_before_days window) and overdue-escalation emails via existing SMTP
  helper (`email_helper.send_email`). Manual trigger:
  `POST /epbcs/sla-tick-now` (admin, for testing without waiting).

### 4. Approval relabeling + WBS bulk approve/hold — DONE, tested
- Confirmed existing approval engine wording already matches the doc
  (First Pass / Assigned for Clarification / Under Review / Approved /
  Rejected) — no engine change needed, per user's explicit choice.
- WBS Projects: checkbox per project (visible only to perm `full`/admin) +
  "Approve selected" / "On hold" bulk toolbar →
  `POST /epbcs/projects/bulk-status`, sets `wbs_status` + badge on the card.

### Bug fix (this session)
`_perm()` fallback: previously a saved tenant role-matrix missing a brand-new
form key resolved to `"none"` (locking everyone out of newly added forms).
Now falls back to the default matrix for that role/form when the key is
simply absent (does not override explicitly-saved "none" grants).

### Testing
- Backend: `backend/tests/test_epbcs_hosp_product_sla.py` — 40 passed / 1
  skipped (non-admin negative test skipped, no dedicated non-admin EPBCS user
  exists in the demo tenant).
- Frontend: manual Playwright pass — product grid cell edit → save → REV
  auto-computes (verified 25 × 400 = 10,000 on POV E200/D20); hospitality
  form1/form2 render with real seeded numbers across all months incl. Budget
  Year; SLA tab loads/saves. One apparent "save didn't work" was actually a
  pre-existing revenue-approval lock on POV E100/D10 from earlier sessions
  (423), not a regression — confirmed by testing on an unlocked POV.

## P1/P2 backlog (carried over, not started)
- Auto-speak replies toggle in AI chat panel (voice-submitted → auto TTS reply).
- Mark-to-market P&L on Commodity Dashboard.
- Email digests for "My Tasks" inbox.
- Chat model badge (show which LLM is powering the panel).


## Session 2026-08-28 — Self-service password management + prod investigation

### Self-service password management — DONE, tested (19/19 backend, 12/12 frontend)
- `POST /api/auth/change-password` (authenticated) — verifies current password,
  min 6 chars, updates hash.
- `POST /api/auth/forgot-password` — generic response regardless of whether
  the email exists (no enumeration); creates a 1-hour token in new
  `db.password_reset_tokens` collection (unique index on `token`); emails a
  reset link via existing SMTP helper (fire-and-forget, non-blocking).
- `POST /api/auth/reset-password` — consumes a valid unexpired token once.
- New `FRONTEND_URL` env var (backend/.env) used to build the reset link —
  **NOTE**: this is preview's URL; production needs its own `FRONTEND_URL`
  (`https://vakuai.com`) set in its own environment for reset links to work
  there once redeployed.
- Frontend: `ChangePasswordModal.jsx` (sidebar footer button), `/forgot-password`
  and `/reset-password?token=...` pages, `/login`'s "Forgot password?" link now
  wired (was previously a dead `#forgot` anchor).
- Bug fix found & fixed while building this: `routes/epbcs.py`'s SLA reminder
  tick was calling `await send_email(...)` on a non-async function (would
  raise TypeError after the sync call ran) — now uses `run_in_executor` like
  the rest of the codebase (leads.py/marketing.py convention).
- Backlog (not implemented, optional hardening flagged by testing agent):
  invalidate existing JWT sessions on password change, invalidate sibling
  reset tokens after a successful reset, rate-limit `/auth/forgot-password`,
  login brute-force lockout (pre-existing gap), tighten CORS `allow_origins`
  from `*` (pre-existing gap).

### Production investigation (vakuai.com) — UNRESOLVED, escalated to Support
- User reported `product@digitrans.partners` login failing on production even
  after a redeploy. Root cause found: production's "Vakuai Database" browser
  shows a **stale/legacy database** (`finvault-corp-treasury`, with old
  Treasury Admin/Maker/Checker roles that don't exist in the current
  codebase) — meaning production has never actually run the current
  `server.py` seed logic that creates `admin@digitrans.partners` /
  `product@digitrans.partners`.
- Escalated to Emergent Support (via support_agent) for infra-level
  investigation of production's actual Mongo connection / deployed build
  version, since this is outside what's accessible from preview/agent tools.
  **Follow up with user on Support's findings next session.**

### Password reference (see test_credentials.md for full detail)
- `admin@digitrans.partners` / `Karthik2030$`
- `product@digitrans.partners` / `Karthik2030$`
- `karthikk@digitrans.partners` / `Karthik2000$`


## Session 2026-08-30 — CapEx: New vs Existing Projects split (per Vaku_Planning&Budgeting_MHI_Capex.docx)
- Compared the doc against the app: WBS Projects (tasks, even/manual spread),
  Capital Planning depreciation, Non-Project assets, Valid Combinations,
  CapEx Review were ALREADY built and matched the doc closely.
- User explicitly chose: (1) leave project/asset code format as-is (no "FY"
  prefix change), (2) split the single "WBS Projects" tab into "New Projects"
  and "Existing Projects" per the doc.
- Backend: `_project_is_existing(proj, actuals_through)` — a project is
  "existing" if any task's start_date falls at/before the tenant's
  actuals_through month. Computed dynamically on every `/epbcs/projects/list`
  call (not a stored flag) so a project automatically reclassifies once a
  past-dated task is added. `upsert_project` (rename) and `delete_project`
  now return 400 if the target project is already "existing" — tasks can
  still be freely added/edited/deleted on it.
- Frontend: `WbsTab` now takes a `mode` ('new'|'existing') prop; sidebar has
  "New Projects" (`wbs_new`) and "Existing Projects" (`wbs_existing`) instead
  of one "WBS Projects" tab. Existing-project cards show an "EXISTING —
  LOCKED" badge and hide the project edit/delete icons (task actions and
  bulk approve/on-hold unaffected).
- Tested: `backend/tests/test_epbcs_wbs_split.py` (10/10 passed) + testing
  agent full pass (backend + frontend) — 100% pass, 2 minor polish items
  (badge contrast, server-side lock) already fixed above.



## Session 2026-08-30 (cont'd) — CapEx doc gap-fix, OpEx Hospitality Expense, Workforce Increment/Attrition

**CapEx (Vaku_Planning&Budgeting_MHI_Capex.docx gap review):**
- Split Non-Project assets into "New Asset Procurement" (`assets_new`) vs "Existing Assets" (`assets_existing`, read-only/locked) — mirrors the WBS Projects split (capitalization_start ≤ actuals_through = existing/locked; server-side blocks edit/delete of existing assets).
- Added bulk Excel import for CapEx WBS Projects & Tasks: `GET /api/epbcs/upload/template?kind=capex_wbs`, `POST /api/epbcs/upload/capex-wbs` (matches existing project by POV+name+cost_centre to avoid duplicates on re-upload; rolls back orphan projects if all their task rows fail validation). UI: 3rd card on Setup > Data Import.
- Fixed bugs found by testing_agent iteration_24: app-wide `<Toaster/>` was never mounted (fixed in App.js), orphan-project bug, duplicate-project bug, unsafe delete/download handlers without try/catch.

**OpEx (Vaku_Planning&Budgeting_MHI_Opex.docx — user chose default scope after skipping prioritization):**
- Built ONLY "Hospitality Expense Budgeting" (`opex_hosp_form1`/`opex_hosp_form2`), reusing the existing Hospitality Revenue ratio/flat/derived engine (`epbcs_hospitality.py`) tagged with `domain="expense"`. New rows: occupancy_rooms/available_rooms/occupancy_rate, rooms/fnb/hv/hc expense (ratio off guests/total_cc), admin/security/S&M/HR (flat), IS/engineering (ratio off occupancy_rate), total_hospitality_expense.
- BACKLOG (not built, out of scope this session): Material Cost (needs new BOM Master), Fuel Cost + Transportation Fleet (needs new Vehicle Master), Other Driver Based/Animal Feed (needs Animal Master), Contract Based Actual-months Method/Baseline/Increment% enhancement.
- Fixed HIGH bug found by testing_agent iteration_25: `is_expense`/`engineering_expense` were 0 in every calculated month because their ratio base `occupancy_rate` (a "derived" row) wasn't materialized yet when the ratio pass ran — fixed by special-casing `occupancy_rate` inline in the main loop (same pattern as pre-existing `total_cc`).
- Also fixed: seedDemo missing toast, ratio-unit rows (occupancy_rate, guests_per_room_night) rendering as "1" instead of decimals, stale CapEx/Revenue/OpEx route slugs in CommandPalette.jsx.

**Workforce (Vaku_Planning&Budgeting_MHI_Workforce.docx — user said "make the change as per workforce"):**
- Added 2 new forms: "Increment Assumptions" (`wf_increment`) and "Employee Attrition / Notice Period" (`wf_attrition`), both editing fields directly on the `epbcs_employees` doc (`increment_pct`, `increment_effective_from`, `serving_notice`, `last_working_date`) via `POST /api/epbcs/employees/increment` / `/attrition`.
- `_employee_month_value()` helper wires these into the existing-employee cost aggregation (Review + Financials): Revised CTC = Current CTC × (1+increment%) from effective-from month onward; cost drops to 0 from the month after Last Working Date if serving notice.
- `list_employees` now takes an optional `form` field to check wf_existing/wf_increment/wf_attrition permissions separately while sharing the same employee data.
- Fully tested by testing_agent iteration_26: 13 new pytest cases, 54/54 total regression pass, full UI flow verified (step-up at effective month, zeroing after LWD, validation errors, permission gating via code review).
- Also fixed LOW-priority polish: CommandPalette missing DialogTitle (a11y), sidebar auto-expand on /planning routes, hospitality demo occupancy seed clamped to stay ≤100%, ISO-date regex validation on increment/attrition endpoints.
- **Budget cycle drift fix**: tenant `co:vakuai` epbcs_settings had drifted to `budget_start=2028-01`/`budget_end=2029-12` (likely from an earlier automated test run) — reset back to `2027-01..2028-12` (`actuals_through=2026-07`) via `POST /api/epbcs/settings`.

**Known remaining LOW-priority items (not fixed, cosmetic only):**
- `<option>` inside `<span>` DOM-nesting console warning somewhere in epbcs pages — could not pinpoint exact source after 2 investigation attempts.
- Workforce sub-tabs (Increment/Attrition/Existing/Hires/Review) each keep independent POV state instead of sharing one across the section.
- Hospitality PY-2025 block shows 0 for the 6 new "Loaded" expense lines (window="cy_only" by design, consistent with equivalent pre-existing revenue rows — not a regression).
- Raw `<input type="date">` used instead of shadcn calendar across ~12 spots in epbcs pages.


## Session 2026-08-30 (cont'd 2) — Material Cost / Fuel Cost / Transportation Fleet OpEx (user-selected from backlog)

Built the remaining 3 OpEx sub-modules from Vaku_Planning&Budgeting_MHI_Opex.docx, per user's explicit pick "Material & Fuel Costs: Build the BOM/Vehicle master data forms so Material Cost and Fuel/Transport Fleet expenses can auto-calculate":

- **Material Cost Budgeting** (`opex_material`) + new **Material BOM Master** (`opex_bom_master`, Entity×FG×RM qty matrix, new `epbcs_bom_master` collection). RM Qty = FG Qty × BOM Qty (derived); RM Cost = RM Qty × RM Price (derived, flows to GL accounts 510001-510003).
- **Fuel Cost Budgeting** (`opex_fuel`): per-vehicle fuel qty rows + Diesel/Petrol price rows → Total Diesel/Petrol (derived) → Diesel/Petrol Expenses accounts (520001-520002).
- **Transportation Fleet Expense** (`opex_fleet`): per-vehicle × 4 expense-type (inspection/renewal/maintenance/GPS) rows → 4 GL accounts (530001-530004).
- Finished Goods / Raw Materials / Vehicles are just `driver` dimension members tagged with a new `role` attr (fg/rm/vehicle) + `fuel_type` — reuses the EXISTING generic Dimension Master CRUD, no new master UI needed for these. GL accounts got new `budget_method` values (material/fuel/fleet) + `raw_material_code`/`fuel_type`/`fleet_expense_type` attrs.
- All 3 grids reuse the EXISTING generic `BudgetGrid.jsx` component (zero new frontend grid code) by having `_compute_material_grid`/`_compute_fuel_grid`/`_compute_fleet_grid` return the same row-shape as the pre-existing `_compute_grid`/`_compute_product_grid`. Only new frontend component: `BomMasterTab` (FG×RM quantity matrix).
- Server-side blocks direct edits to derived rows (`*_QTY`, `TOTAL_*`, GL account codes) AND validates row codes against the actual FG/RM/vehicle master list (rejects typos/unknown codes with HTTP 400).
- **Fixed HIGH bug found by testing_agent iteration_27**: `_statement_data` called the grid functions with only the 4-dim statement POV (entity/division/scenario/version), but grids filter `epbcs_budget_lines` by the full 6-dim POV (incl. cost_centre/currency) — real UI-saved lines never matched, so Material/Fuel/Fleet costs silently vanished from the Income Statement. Fixed by grouping matching `epbcs_budget_lines` by `pov_key` (reconstructing each line's own full stored `pov` dict) and calling the relevant grid function once per matching sub-POV per form, summing account rows — mirrors the pre-existing `revenue_product` aggregation pattern. Verified: 2 cost centres' Material Cost correctly sums (750+750=1500) in the Income Statement.
- Also fixed (iteration_28): BOM Master qty cells now fully controlled (no stale display after clearing to 0), differentiated "BOM link removed" vs "BOM quantity saved" toasts, duplicate blank dropdown option removed from new Setup > Dimension Master attrs, `_statement_data` now only calls the ONE relevant grid function per form (was calling all 3 for every matching sub-POV, wasteful).
- Tested via testing_agent iterations 27/28: 18 new pytest cases (`test_epbcs_material_fuel_fleet.py`), full regression suite 72/72 passing, full UI flow verified end-to-end including Income Statement wiring.
- Demo seed data (via idempotent `POST /api/epbcs/seed-demo`): FG_BREAD (fg), RM_SUGAR/RM_COFFEE/RM_SPARES (rm), VEH001/VEH002 (diesel), VEH003 (petrol), 9 new GL accounts, 3 BOM rows for entity E100.
- **All 3 OpEx sub-modules from the original doc are now built.** Only remaining OpEx backlog item: Contract Based Actual-months Method/Baseline/Increment% enhancement (minor, not yet requested by user).

**Known remaining LOW-priority items (not fixed, cosmetic/code-quality only):**
- `_compute_material_grid`/`_compute_fuel_grid`/`_compute_fleet_grid` share ~80 lines of near-identical driver→total→account logic (could extract a shared helper).
- Derived GL account rows in these 3 grids look visually identical to driver rows apart from the formula-badge label (could add bold/tinted styling to distinguish them).
- `epbcs.py` is now ~3400 lines — still needs eventual modularization (pre-existing note, not addressed this session).
