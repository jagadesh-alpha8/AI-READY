# Publication controls: local vs live (17 Dec 2026)

Read-only investigation. Nothing was changed, published, withdrawn or written; no settings or containers touched.

## Comparison

| Investigation | Local (localhost:5173) | Live (ai.ingageedutech.com) |
|---|---|---|
| DEMO_MODE | **Off** (dev server, no `VITE_DEMO_MODE`) | **On** (bundle built with `{PROD: true}`, no override) |
| CAPABILITY_AUTO_PUBLISH | On (code default, not set in `backend/.env`) | **Off** (`/opt/ai-ready/.env`; backend and celery report False) |
| Assessment component | `pages/Assessment.tsx` | `workspace/AssessmentPage.tsx` |
| PublishPanel mounted | **No**, never was (only added to the demo page, commit 8860bd2) | **Yes**, for staff |
| Super Admin detected | Yes (`/auth/me` → super_admin) | Yes (`/auth/me` → super_admin) |
| Controls visible | **No** | **Yes**: Withdraw, 5 × Publish, 12 × Write buttons, Look at it on the screens |
| Runs API | 200 | 200 |
| Report readiness API | 200 for every run (not ready: outdated text) | 200 for every run (not ready: text missing or outdated) |
| Console errors | none | none |
| Deployed commit | A2 = main = `fa06c9f` (+ uncommitted font/menu changes) | `fa06c9f`; frontend image built 16 Dec 19:18 IST |
| Root cause | The non-demo page has no panel | No missing control. The panel is low on the page, and on narrow windows its buttons are cut off |

## Where the controls are on live

Assessment → Run and publish → scroll down past "Run the assessment", "How it works" and "Before you run or
publish" → **What the college sees** (about 1,140 px down at 1440 px width; 1,470 px in a narrower window).
The yellow notice at the top, "A newer result is not published… Choose what the college sees", links to it.

At a window about 890 px wide, 11 buttons (Publish, Look at it on the screens) run past the panel's right edge
and are hidden. At 1440 px every button shows.

## Live publication state (VISTAS, shown masked as "ABC University")

- Published: the Stage 1 result of 27 Nov 2026, 12:11 (890f2b7e), by sriharsha on 3 Dec 2026, 14:52.
- Its reports are not ready (outdated explanations-0.15 and next-steps-0.8), so the college cannot download them.
- A final result (24 Nov, 3e27483a) and newer Stage 1 results exist, unpublished.

## Proposed minimal fixes (not implemented)

1. Local: mount the existing panel on `pages/Assessment.tsx` for staff:
   `{staff && <PublishPanel sprintId={sprint.id} cap={cap} />}`. No new logic; run history stays.
2. Live and local: let the panel's row buttons wrap onto a new line on narrower windows (CSS only), so Publish is
   never cut off.
3. Optional: a "What the college sees" link near the top of Run and publish that jumps to the panel.

Screenshots: local-run-and-publish.jpg, live-run-and-publish-top.jpg, live-what-the-college-sees.jpg,
live-narrow-buttons-cut.jpg.

## Applied (17 Dec 2026, local only, not committed or deployed)

1. `pages/Assessment.tsx`: staff now get the existing PublishPanel ("What the college sees") above the run history,
   the same component the demo page uses. Verified locally as a disposable Super Admin: Withdraw, 3 × Publish,
   8 × Write buttons, run history still shown.
2. `workspace/ws-extra.css`: the panel's buttons wrap instead of running past its edge; below 1100 px each row stacks
   (text, then buttons). Verified at 900 px and 1440 px: no button cut off, no sideways scroll.

Screenshots: after-local-900px.jpg, after-local-1440px.jpg. tsc, lint, 91 tests and build pass.
