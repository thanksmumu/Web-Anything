# Ctrip transport-ticketing training mirror

## Site-wide continuation checkpoint

The current requested scope is site-wide Full, not transport-only. The inherited
transport scope descriptions below do not waive any required family. Both copies
of `coverage-manifest.json` retain all incomplete families and required states.
This checkpoint repairs low-price hotel result 126754829 using its official public
detail capture, room photos, and room-details dialog. Four captured hotel details
are available; this is not full hotel workflow coverage or site-wide completion.
`tools/hotel_repair_checks.py` records the eleven-step bounded replay and history
checks. `tools/hotel_detail_checks.py` records the 31-step entry-to-detail workflow,
sticky navigation, four information drawers, expansion, five room dialogs and
return paths. `tools/hotel_responsive_checks.py` covers overview, policy and review drawers
at 1366×768. Checks accept `WEBHARBOR_REPORT_DIR` and `WEBHARBOR_BASE_URL`.
`tools/finalize_hotel_checkpoint.py` and `tools/coverage_checkpoint.py` are historical
checkpoint/inventory generators, not continuation commands; rerunning them would
replace newer coverage. Run persistence acceptance before the final double reset.

The selected hotel detail matches inspected desktop and 1366×768 source evidence.
The room-dialog interior matches, including the source-observed gallery scroll.
The source's sticky navigation, public review/facility/policy/location drawers,
room-list expansion/collapse and per-room details are now reproduced. The subsequent
review-control checkpoint adds 16 public review tags and four sort modes with 64
source-captured result states and official photos. Review room/traveler filters,
pagination, gallery and reply expansion, full hotel control closure and source-safe
booking review are not established by these bounded replays.
Hotel safe pre-booking review and the other pending product families remain
required. No upstream order, payment, login, or account mutation is performed.

This is a local WebAnything simulation, not Ctrip and not a ticket issuer.
Only fictional local passengers, prices, orders, and refunds are used. The
single small environment badge identifies the simulation without interrupting
the task path. No real login, payment, booking, or refund request is submitted.

## Run and reset

`app.py` exports the Flask application as `app`. Run it on loopback with
`python3 -B app.py`, or use `tools/run_check_server.py` with a stop-file and port.
Dependencies are already vendored. Runtime traffic and assets stay local;
the application sends a restrictive self-only Content-Security-Policy.

POST `/api/reset` restores `instance.db` from the immutable `seed.db` and clears
the local session. `/_reset` is also available. The seed must never be migrated
or edited during a workflow. Booking details are created only in the runtime
database. The application clock is frozen at November 4, 2026, independently
of the host clock, so fixtures and validation remain deterministic.

## Grounding and limits

The homepage, train entry, train results, and authorization boundary reuse
captured official DOM, CSS, fonts, and images. `asset-provenance.json` records
the source URLs and hashes. Captures and browser evidence are in the enclosing
workspace's `evidence` directory; they are not screenshot-overlay page assets.

The public login boundary remains intact without accepting credentials or
inventing a signed-in identity. Earlier authorized train selection reached a
blank passenger/contact shell with `Failed to fetch` dialogs. A subsequent
passenger selector revealed saved personal information, so exploration stopped;
that private information is not evidence or fixture data. Safe passenger/review
presentation remains insufficiently observed. The train
passenger page now reuses that shell's captured DOM, CSS, icons, official branding,
and geometry. Its `新增乘客` control opens fictional local fields; price review,
order creation, order center, and refund transitions remain local extensions,
not observed authenticated Ctrip UX. `tools/repair_train_passenger.py` records the
bounded derivation from that existing capture without broad rediscovery.
The public flight home and read-only roundtrip search now have a loaded official
capture, reused for the local form, menus, branding, and layout. The resulting
official flight-results page remained unloaded after bounded checks; local flight
results, fares, and downstream booking are not claimed as observed flight UX.
Other Ctrip service families and ancillary account/payment services are excluded
from this transport-task reconstruction. Scope/help dialogs are not feature
coverage. The bounded `home-gap-b2-1793863690` source capture restores the missing
homepage promotional images, six hotel recommendation cards, and four hotel-guide
slides using official DOM and hash-recorded image assets. Carousel controls work
locally; hotel previews are outside the transport workflow and do not book rooms.
The previously selected hero image is retained as historical evidence, not used
as a replacement for the newly observed guide presentation.

The latest one-way flight search was submitted through the source form. Its
results body remained empty after the retry; source logs show allowed POST
queries and a connection-closed resource error, not a confirmed authorization
or risk-control boundary. Populated flight/fare, safe passenger/review, and
order/refund-preview fidelity remain incomplete. Local replay success does not
establish source fidelity or release acceptance.

## Checks

Run the bounded transport persistence acceptance in a disposable synthetic-seed
copy, never against an existing runtime or account database:

```sh
WEBHARBOR_REPORT_DIR=/absolute/path/to/reports \
  /tmp/webanything-coupled/cn10-ctrip/source/.venv/bin/python -B \
  tools/isolated_acceptance_checks.py
```

The runner checks the test/server database paths and inodes, binds a dedicated
loopback server with outbound networking denied, and explicitly runs the existing
browser fixture workflow before persistence assertions. It verifies generated
IDs and fields, closes browser contexts, performs two byte-identical resets of
both databases, stops its server, and removes the disposable copy. The ordinary
`acceptance_checks.py` persistence check otherwise expects the preceding
`browser_replay.py` fixture workflow; running it alone on reset seed bytes cannot
pass persistence. These are bounded local checks, not sitewide source-fidelity or
independent release verification.

The date-selector continuation keeps the captured calendar DOM and official CSS,
and restores month navigation, two-click ranges, selected/hovered ranges, footer
previews, the observed 31-night validation, weekday/night summaries, year crossing,
outside-click dismissal and query/reload behavior. The source retains the calendar
on Escape and begins a new two-click range from either date entry; those observed
behaviors are preserved. `tools/hotel_date_checks.py`,
`tools/hotel_date_responsive_checks.py`, and `tools/compare_hotel_dates.py` record
the bounded desktop/responsive acceptance. The local clock stays frozen at the
imported November 5 baseline; later live-source default dates are not silently
substituted. Later holiday/festival templates, list-page date-picker controls,
destination/star validation and full hotel workflow closure remain incomplete.

The guest-selector continuation restores the source-observed child ages, live
guest summary, ten-room limit, and room-linked adult minimum using the captured
official DOM and existing official CSS. Guest counts and ages survive the local
search query and reload. `tools/hotel_guest_checks.py` and
`tools/hotel_guest_responsive_checks.py` replay the bounded public form at
1920×992 and 1366×768. This does not close hotel date/star/destination validation,
map/filter/pagination, or pre-booking coverage. Adult and child upper limits were
not found within the bounded source probe (32 adults, 12 children); no maximum
for those controls is claimed as source-verified.

The review-control continuation adds `tools/capture_review_states.py`,
`tools/prepare_review_states.py`, and `tools/hotel_review_checks.py` for the
source-observed public review tags and sort modes. Capture uses only the external
worker; the released Flask runtime serves localized fragments and never calls
the source. `hotel-review-asset-provenance.json` preserves asset hashes and capture
provenance. Review pagination, room/traveler filters, gallery, reply expansion,
useful votes and deselection edge cases remain incomplete, not accepted features.
Use `tools/finalize_review_checkpoint.py checks` only after the fresh browser
checks, then stop the server and sessions before its `report` phase. Historical
checkpoint finalizers must not overwrite this newer manifest or acceptance.

`tools/browser_replay.py` exercises the recorded local train, flight, order,
and terminal-refund workflows through the external browser worker.
`tools/acceptance_checks.py` checks routes/resources, validation, filters,
sorting/history, keyboard focus, the login boundary, SQLite persistence,
and 1920×992 browser runtime isolation. Neither script launches a browser.
Both use the workspace's authorized browser-worker client. The replay mutates
local state; always finish with a double reset and exact seed/runtime comparison.
`tools/check_home_repair.py` checks the restored homepage controls and six
1440×992 responsive routes through the same worker.
Fresh run reports are written outside this candidate in the supplied report
directory. Independent verification belongs to the following controller stage.

The hotel-level continuation repairs the existing entry dropdown to use the
source-observed multi-select behavior, official SVG checkmark, ordered live
summary, reset, confirm and outside dismissal. Escape retains the open panel,
as observed. `starlist` survives search/reload, with source-classed result
checkboxes and removable chips filtering the inherited deterministic inventory.
`tools/hotel_level_checks.py` replays this bounded path and responsive states.
`hotel-level-provenance.json` pins public source evidence and runtime hashes.
This does not establish complete hotel search, destination/keyword validation,
all result filters, or safe pre-booking coverage. No new upstream dependency,
private data, authentication ceremony, or booking mutation is introduced.

The destination continuation uses captured official city/history, Shanghai
suggestion, no-match and blank-search fragments. It preserves the source's
choice, Enter selection, outside/Tab dismissal and Escape-retained panel
behavior. Captured history contains only fictional public-search parameters;
clearing it is page-local, not persistent. `hotel-destination-provenance.json`
pins the fragments and runtime. `tools/hotel_destination_checks.py` replays
23 bounded actions, including desktop and 1366×768 states. Only Shanghai
suggestions are populated; other inventories, destination-specific results,
keyword closure and full hotel booking remain incomplete. Finish fresh browser
checks, double reset, session/server cleanup and visual inspection before using
`tools/finalize_destination_checkpoint.py report` for the current checkpoint.

The global-search history continuation restores the observed Shanghai history
row and empty focused-search popup using official captured DOM and existing CSS.
`search_history.py` stores this public-query fixture in `search-seed.db` and
`search-instance.db`, leaving the imported ticketing seed unchanged. Both reset
endpoints restore both database pairs. History selection remembers Shanghai;
local clearing persists across reload. Clearing was not submitted upstream, so
its local mutation is fixture behavior rather than a verified upstream state
transition. History and district links open the observed Shanghai guide in a
new page; ordinary submit/Enter retains the existing same-page path.
`tools/search_history_replay.py` checks15 bounded actions, persistence and
source-matched popup geometry. Unknown-query fallback destinations and the
remaining product families are still incomplete; no site-wide pass is implied.

## Vacation error-state continuation

The retained tour detail and fixed November 9 workflow remain unchanged.
`/vacations/detail/p3541461?state=error` selects the public network-error
presentation observed on the same official tour route. Its official illustration,
header, footer and CSS are localized. The source-observed refresh control retries
into the retained populated fixture; Enter also activates it. No order is submitted.
Fresh checkpoint checks and limitations are recorded in
`sdk-output-auto-b2-1794160827`. The 900px vacation landing retains the source
fixed-width composition and still fails the no-overflow acceptance gate; the family
is not verified and remaining product families retain their existing statuses.

## Vacation source-state and comparison continuation

`/vacations/results?state=loading` preserves the observed anonymous partially
loaded Shanghai results, including the original skeleton modules. It remains a
stable fixture because source data requests were blocked; there is no invented
successful transition. `/vacations/results?state=error` preserves the distinct
observed results network-error page without inventing a refresh control. Existing
populated result, detail, selection and review routes are unchanged.
`vacation-results-state-provenance.json` records selected official resources.
Analytics pixels are not selected site assets and are not packaged.

Frozen desktop reference PNGs carry Display-P3 ICC profiles while current worker
screenshots are untagged sRGB. `tools/color_managed_comparison.py` converts copies
to sRGB for comparison, preserving original bytes/hashes and raw diagnostics.
It never changes runtime CSS, sets a passing status, masks regions or changes an
acceptance threshold. The missing official `group_list_pc` font and responsive
overflow remain failed gates; site-wide coverage is still incomplete.

## AI planner continuation (incomplete)

`/ai-planner` reproduces the observed anonymous official AI planner using
captured DOM/CSS/fonts/branding. Public destination validation/empty suggestions,
preferences, flexible-day/departure panels and a three-day selection are retained.
Manual creation and login reach `/signin`; no credential submission or generated
itinerary is fabricated. Preference text stays in the signed local Flask session
and reset clears it; immutable SQLite seeds are unchanged.

The exact official empty-result illustration was omitted by worker export;
a direct CDN navigation attempt was denied and not bypassed. The resulting
missing image, 900px overflow and unclosed map/calendar/location controls are
failed acceptance, not a family pass. `ai-planner-provenance.json` lists selected
assets and excludes analytics. Fresh attraction entry/list/directory observations
show a blank official page behind blocked query requests; no replacement page
is invented. Vacation font/overflow and prior baseline fidelity failures persist.

Fresh AI source-to-local review also finds the departure-search magnifier missing:
the official `crn_font_trip_super_map2024.ttf` loaded upstream but was omitted by
worker export. It is not replaced by another font. AI entry/preferences/day-panel
comparisons do not waive either missing resource or the overall incomplete gate.

## b5 calendar continuation

The source-observed AI date dialog now supports calendar/flexible tabs, range selection, month arrows, local confirmation and history, independent month/day choices, a 1–90-day input and increment/decrement controls. The b5 calendar replay covers 28 actions. Stale display:none suggestion components are no longer carried into unrelated states; the visible no-result illustration is still missing and remains a failed resource gate. Exact vacation/departure fonts and responsive overflow remain unresolved. No family-wide or release pass is claimed. Fresh evidence and reports are in `sdk-output-auto-b5-1794190901`.

## Bus and ferry desktop boundaries (b6 continuation)

`/buses` and `/ferries` preserve the freshly observed official desktop bus and
ferry pages, including their distinct official background and phone/QR assets,
header, navigation and footer. The phone search fields belong to those official
images: neither source route exposes a desktop product-search form. No invented
bus/ferry search, seat, cabin, purchase or login workflow is added. The shared
transport menu opens `/buses`; its two links switch between the public boundaries.
Browser history, local sign-in boundary and shared global search remain usable.

`transport-boundary-provenance.json` records source captures and original hashes.
`tools/transport_boundary_checks.py` checks the bounded desktop and 1366px paths.
This is not a verified family or full-site pass: shared-shell ancillary controls,
other transport variants and narrower responsive coverage still need acceptance.
The original 13 required families and additional corporate family remain intact.
Vacation's unavailable exact icon font and narrow-width overflow, AI missing
resources/overflow, baseline state mismatches and remaining family gaps persist.

## Resume b1 car-service checkpoint (incomplete)

`/cars/rental`, `/cars/transfers` and `/cars/charter` preserve freshly captured
official desktop app/QR boundaries and selected branding, CSS and phone imagery.
The car sidebar supports cross-route navigation and browser history. No desktop
booking form or app workflow is invented. Overseas rental is blank on two source
visits with blocked queries and remains unimplemented rather than replaced.

The domestic rental QR canvases are absent from the source export. The resulting
local loading image is a concrete failed visual gate, not QR acceptance. Transfer
and charter screenshot comparisons are bounded evidence only. Vacation's exact
font remains unavailable, and previous baseline/AI/responsive failures and pending
required families still prevent a Full pass. Fresh reports are in
`sdk-output-auto-b1-1794230324`; the independent Verifier is the next controller
stage and is not invoked by this checkpoint.

## Resume b2 exact-resource repair (incomplete)

The missing vacation `group_list_pc` icon font and AI departure font are now
recovered from the exact official `@font-face` URLs. The official AI empty-result
illustration is recovered through the browser worker and rendered locally. See
`resource-repair-provenance-b2.json` for source paths, URLs and SHA-256 hashes.
Earlier missing-resource descriptions above are historical, not current failures.

The 1920×992 vacation results and AI empty/departure states have fresh matching
comparisons. Vacation/AI 900px overflow remains a failed gate; no clipping,
geometry hiding or threshold waiver is introduced. Original ticketing/hotel
runtime code and seeds are unchanged. Gift-card homepage, electronic-card detail,
quantity and safe pre-buy error are captured, but are not implemented or counted
as verified. The browser worker blocks the source `/service/checkprebuy` POST.

Current reports are in `sdk-output-auto-b2-1794245129`. The root manifest retains
all 13 required families plus the corporate-information supplement. No family or
Full/release pass is claimed. Independent verification remains the next stage.


## Resume b3 gift and finance checkpoint (incomplete)

The preserved vacation/AI exact-resource repair remains in place. This checkpoint
adds captured official gift-card home, electronic-card 471 quantity/custom-amount
selection and the observed pre-buy network-error dialog at `/gifts` and
`/gifts/virtual/471`. Purchase never creates an upstream order or invents a
successful payment. Gift query parameters retain selection across reload/history.
100 official captured assets and their source hashes are inventoried in
`gift-asset-provenance.json`. The unused source IE9 `url(###)` sentinel is removed
from localized CSS rather than exempted from the resource checker.

`/finance` preserves the observed public finance landing, three hero slides and
three personal-finance tabs with 74 official captured assets. Source video is
not downloaded or served; the source poster remains. No loan/application/payment
or private financial information is accessed. The business-travel home button
remained on the source homepage while the worker blocked its
`customGrayNoLogin` query; this is recorded, not a family-wide exclusion.

Gift desktop comparisons have matched checked geometry; gift at 900px still
overflows, as do vacation/AI. Finance landing samples at 1920 and 900 have matched
checked geometry. Pixel metrics are diagnostics, not independent visual acceptance.
Other gift products, shopping, membership, finance/business workflows, account/
service and corporate families are not complete; 128 gift links and unresolved
legacy CSS references remain explicitly inventoried. Baseline fidelity and car QR
failures are not waived. No family is verified and Full remains incomplete.

Fresh bounded replays, reset/resource checks and final reports are in
`sdk-output-auto-b3-1794255287`. The canonical root manifest and candidate copy
retain the original 13 families plus corporate-information supplement. Independent
Verifier and release acceptance are subsequent controller stages, not Builder
self-checks and not invoked here.

## Continuation b7 — attractions boundary

The official desktop attractions entry, list and directory URLs now converge on an app/mini-program banner with no desktop booking controls. `/attractions` preserves the captured DOM, official CSS and the byte-identical official banner PNG. It is not a screenshot overlay. Unused icon-font declarations are removed so no external font request is made. The global `门票·活动` control opens this route; browser history returns to the originating page.

This repairs a formerly dead entry, not the Full attractions workflow. The worker still blocks the recorded `getHotDestination` POST, and downstream app workflows are not inferred. The official fixed minimum content width remains source-matched at 900px; strict no-overflow acceptance remains failed. See `attractions-boundary-provenance.json` and `sdk-output-auto-b7-1794281755` at the workspace root for fresh checks. Overall Full coverage is incomplete, with no required family promoted to verified.

## Anonymous account-menu continuation (b8)

The header order dropdown now preserves the six observed official menu entries,
CSS classes, icons and geometry. Each public entry reaches the captured sign-in
boundary locally; no credentials are accepted or source account data copied.
The existing synthetic ticketing order pages and state machine remain unchanged.
Source-observed compact sidebar classes also apply on the homepage at <=1280px.
`tools/account_menu_checks.py` records click, hover, keyboard, history, all six
links, desktop geometry and the 900px comparison. The narrow official dropdown
clips at the viewport edge; matching that source state is not a responsive pass.
The captured public customer-service landing remains unimplemented. Site-wide
coverage, independent acceptance and release remain incomplete.

## Public support continuation (b3, 2026-11-11)

`/customer-service`, `/help`, `/help/search` and `/help/guide` preserve the captured legacy service/help DOM, official banner and icon sprites. The shared header now opens the observed customer-service menu, not a custom transport help dialog. Keyword search replays the observed zero-results boundary; the representative password-query guide retains the empty category view caused by the worker-blocked `getDetailContent` source request. No FAQ answers, account data, chat conversations or signed-in identity are invented. Uncaptured help destinations and live-chat entries remain unimplemented and are listed in `support-asset-provenance.json`; they do not count as working controls or a full-family pass. Original 13 required families and the corporate-information supplement remain in the unchanged denominator.

Run `tools/support_checks.py` and `tools/support_boundary_checks.py` with `WEBHARBOR_REPORT_DIR` and `WEBHARBOR_BASE_URL` set for repeatable external-browser replay. Desktop visual matching does not waive the retained fixed-width responsive failures or sitewide incomplete states. Runtime remains local-only, uses the existing deterministic SQLite fixtures, and resets through `POST /api/reset`.

## Help beginner navigation repair (2026-11-17)

The source-observed `新手上路` link now opens `/help/new-user` in a new tab, preserving the captured lesson overview, official banner/thumbnail sprites, and existing global shell. Lesson links retain their observed IDs under `/help/tutorial?leId=…`. Train lesson17 is the representative source-captured boundary: the read-only worker rejects `getTutorials` and `getChildMenu`, so its lesson body and sidebar remain empty. The overview arrow likewise has no observed populated result; no accordion, lesson steps, video playback, or FAQ answers are invented. These data boundaries and the inherited900px overflow remain incomplete, not verified coverage. The existing ticketing/hotel workflows and SQLite schemas are unchanged. `help-beginner-provenance.json` records the public captures and hash-verified official bitmap assets.

### Help bulletin continuation (b3-1794944755)

The public latest-announcement and More links now open the captured notice detail/list pages at `/help/notices` and `/help/notices/{1,4,8,6}`. The four-item list, article text, dates, breadcrumbs and original Help CSS come from public source captures; see `help-notices-provenance.json`. Unknown article IDs return404. Notice8 has an observed empty body, not invented QR/media. Article6 retains its six official outbound Weibo anchors; third-party navigation is excluded from local Ctrip workflow coverage and was not followed. The page loads only local resources. No upstream account activity or writes are reproduced. Fixed-width900px overflow remains failed; no responsive reflow, clipping or waiver is introduced. Required family coverage remains unverified. Fresh bounded results are in `sdk-output-auto-b3-1794944755`.

### Domestic-hotel Help guidance (b4-1794947491)

The source-observed 国内酒店 / 查找酒店 quick-guidance link now opens the existing selected sidebar-topic and empty question panel, and its Help breadcrumb returns to the original page. Captured public source POSTs for question content are blocked by the read-only worker; no answers or deeper data are invented. See `help-hotel-guidance-provenance.json`. Source geometry and900px overflow are unchanged, not waived. Other quick-guidance controls and full family coverage remain unverified.

## Help password-guidance checkpoint b5-1794948838

The public 会员服务 → 密码查询 quick-guidance shortcut now selects its source-observed sidebar topic at the same Help URL instead of navigating to `/help/guide`. Only the captured empty question-data boundary is reproduced; the source answer-data POSTs remain blocked. The existing legacy route remains available. No login/password-reset ceremony, CSS reflow, overflow hiding, asset or SQLite changes. Matched900/1920 evidence and current checks: `help-password-guidance-provenance.json` and `../../sdk-output-auto-b5-1794948838/`. Help900 overflow and full-site gaps remain; required coverage stays12 implemented,0 verified, with account/service pending and corporate-information retained.

## Customer-service member FAQ checkpoint b6-1794949745

Restores the public 常见问题 → 会员服务 link to `/help?menuId=1`, with the source-observed new-tab target. This Help query selects the first member-service topic (会员注册) and the captured empty question panel; it is not an account-registration form. Original source data POST restrictions remain intact. No CSS/official asset/SQLite change, layout hiding or invented reflow. Current900/1920 evidence and bounded checks: `service-member-provenance.json` and `../../sdk-output-auto-b6-1794949745/`. Responsive clipping remains a failure, not waived because source is fixed-width. Required coverage remains12 implemented,0 verified, with account/service pending and corporate-information retained.

### Help initial bulletin checkpoint b7 (2026-11-17)

Corrects the public Help initial bulletin to the retained official label “携程帮助中心全新改版上线啦~” and existing notice1 route. Source captures and exact bounds are recorded in `help-initial-bulletin-provenance.json`. Notice8 remains reachable through the notice list. No CSS, responsive reflow, assets, seed fixtures or ticketing/hotel logic changed. This does not fix or waive900px overflow, prove bulletin rotation timing, or promote any required family to verified. Fresh run reports: `../../sdk-output-auto-b7-1794951897/`.

### Help member-registration guidance checkpoint b8 (2026-11-17)

Restores only the public Help quick-guidance “会员注册” topic control. Official900/1920 click evidence shows member service expanded, the first help topic selected, and an empty 常见问题 panel—not a registration or login form. Existing sidebar/breadcrumb logic, CSS and official assets are reused. Source answer-data POST restrictions and900px overflow remain explicit. No seed, account, ticketing/hotel, evaluator or source-write changes. Provenance: `help-member-registration-guidance-provenance.json`; fresh reports: `../../sdk-output-auto-b8-1794952866/`.

### Help hotel-order guidance checkpoint b9 (2026-11-17)

Restores only the public 国内酒店 “订单填写” quick-guidance HELP shortcut, reusing the observed selected-topic/empty-question-panel/breadcrumb behavior at900/1920. This is not an order-entry form. No CSS, official assets, seed, ticketing/hotel booking logic or evaluator changes. Source question-data restrictions and900px overflow remain unresolved, without waiver or family verification. Provenance: `help-hotel-order-guidance-provenance.json`; fresh reports: `../../sdk-output-auto-b9-1794953711/`.

### Customer-service hotel FAQ checkpoint b10 (2026-11-17)

Restores only public “酒店相关” FAQ navigation to `/help?menuId=4` in a new tab. Official900/1920 evidence selects 国内酒店 / 闪住 and an empty question panel; it is not booking. Existing sidebar and breadcrumb logic reused; no CSS, official assets, seeds, booking code or evaluator changes. Source popup inspection uses exact observed href; source question-data requests remain restricted. Customer-service/Help900 overflow remains failed without waiver; family verification unchanged. Provenance: `service-hotel-provenance.json`; fresh reports: `../../sdk-output-auto-b10-1794954450/`.


## Public airport resource checkpoint (2026-11-23)

`/flights/airports` is connected to the existing flight navigation's 机场攻略 link.
It preserves the official airport directory DOM and official CSS/images, with
20 distinct captured domestic airport introductions. Hongqiao and Pudong also
have full introduction, transport and phone pages (six information subpages).
Stable identities are the official airport codes and source URLs; the detail
sidebar links use observed aliases mapped to those identities. More-airports
and browser Back/Forward restore the collection. No screenshot is page content.

`airport-guide-provenance.json` records the27 capture/template routes,31 added
assets and unresolved control links. `tools/airport_guides_replay.py` replays
all20 entries and six subpages at1920×992 and900×992 through the Browser Worker.
`tools/airport_final_checks.py` runs bounded regressions, SQLite search-history
persistence and byte-identical double reset; run the checks after browser use.
These checkpoint tools use loopback port5023 and report directory
`../../sdk-output-auto-b1-1795454520` relative to the candidate.

This is a partial resource, not a complete flight reconstruction:295 of315
domestic directory details and33 international details are uncaptured; only two
of the20 airports have all three information tabs. Airline/timetable and other
uncaptured controls remain gaps, not generic substitute pages. The matched900px
source has fixed-width clipping; candidate scrollWidth1174 still fails responsive
acceptance and is not waived. Both manifests preserve13 required families and
corporate-information, with no family promoted to verified. Independent
verification and release acceptance remain outstanding.
