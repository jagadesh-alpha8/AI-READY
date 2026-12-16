# Results › Reports: simplified college view (16 Dec 2026)

## Summary
A college login now sees only four report cards on Results › Reports, in two sections:
- **Stage 1 result · Document review**: Leadership report and Detailed report.
- **Final result**: Leadership report and Detailed report.

Each card shows a status badge from real data, plus Open and Download buttons. Super Admin and staff keep their own view (Draft reasons, publication state, technical appendix and the evidence register). The old outputs grid, Audit report versions, Generate report and Sample R-07 were removed for staff too, at the user's request (the live build already hid them).

## Changed files
| File | Change |
|---|---|
| `frontend-new/src/pages/Reports.tsx` | `Reports()` routes a college login to `CollegeReports`. In the staff view, the old outputs grid, Audit report versions, Generate report, R-07 and the `listReports` call are removed; the evidence register stays. |
| `frontend-new/src/components/ReportStates.tsx`, `utils/reportStates.ts`, `workspace/OverviewPage.tsx`, `workspace/PublishPanel.tsx`, `types/capability.ts` | The staff badge now says "Reports being prepared" only while a writing job runs; otherwise it says "Reports not ready" (red). |
| `frontend-new/src/pages/CollegeReports.tsx` (new) | The four-card college view. |
| `frontend-new/src/pages/CollegeReports.css` (new) | Equal card heights and buttons aligned at the bottom; one column at ≤1000px (existing `ws-cards-2` rule). |
| `frontend-new/src/utils/collegeReports.ts` (+ `.test.ts`, 3 tests) | Maps each stage to its run and works out each card's status. |
| `backend/apps/scoring/capability/report_preparation.py` (new) | Whether a run's report text is being written now (an `explain`/`next_steps` job queued or running for that stage), or whether its last attempt failed. |
| `backend/apps/scoring/capability/views.py` | `report-readiness` also returns `preparation: {running, failed}`. It returns only two booleans: no job ids, errors or costs. |
| `backend/apps/scoring/test_report_preparation.py` (new, 2 tests) | Running/failed per stage; a final job doesn't count for Stage 1; an unpublished run still returns 403 to a college. |

## Before / after (college login)
| Before | After |
|---|---|
| Showed only the shown run(s), with the generic text "Your reports are being written" whenever the reports were not ready (even when nothing was writing them). | Always four cards, each with an honest status. |
| Locally (non-demo build): the six output cards, Audit report versions with Generate, Sample data R-07 and its disabled buttons. Opening the page also called the staff `listReports` endpoint. | All of these are hidden from colleges, and no `/reports` call is made. |

## Statuses
| Badge | When |
|---|---|
| Waiting for publication (grey) | Nothing is published for this stage: not completed, not published, ready but unpublished, or withdrawn. |
| Reports being prepared (amber) | Published, and a report-writing job is actually queued or running. |
| Available (green) | Published **and** ready. This is the only status where Open and Download are enabled. |
| Report temporarily unavailable (red) | Published, not ready, and no job running (failed, missing or out of date). |
| Unable to load report status (red) | The run list or readiness call failed. A notice with "Try again" is shown. |

Additional rules:
- Stage 1 stays available after the final result is published, because the server opens the final result's Stage 1 run.
- Stage 1 buttons use the Stage 1 run and final buttons use the final run.
- The page shows the publication date when the server has one.
- One open or download runs at a time, with "Opening…"/"Downloading…" text and an inline error on failure.
- Refresh: every 20 s only while a card is "being prepared", and when the window regains focus. Nothing else polls.
- The view is remounted per assessment, so there is no carry-over between assessments.
- The page starts nothing: no generation and no assessment.

## Test results
| Check | Result |
|---|---|
| Frontend unit tests (all) | **Pass**: 86/86 (3 new) |
| Type check, lint, production build | **Pass** |
| Backend: `test_report_preparation` | **Pass**: 2/2 |
| Backend: `test_publication` regression (with the 2 new) | **Pass**: 14/14 |
| Real VISTAS data, college login | **Pass**: both stages "Report temporarily unavailable". The staff view confirms why: the explanations and next steps were written by earlier versions, and no job is running. Buttons disabled. |
| API: published but not ready, college PDF | **Pass**: 409 |
| API: unpublished run, college readiness/PDF | **Pass**: 403 |
| Stage 1 published + ready, final not published | **Pass**: Available ×2, Waiting ×2 |
| Final published, final writing | **Pass**: Stage 1 Available, final "being prepared", buttons off |
| Final job failed | **Pass**: "temporarily unavailable" |
| Nothing published | **Pass**: Waiting ×4 |
| Run list fails / readiness fails | **Pass**: "Unable to load report status" with notice; Try again recovered to Available |
| Double-click Download | **Pass**: one request |
| Run/audience mapping | **Pass**: final Detailed → `f1 … audience=detailed`; Stage 1 Leadership → `p1 … audience=summary` |
| No `listReports` call in the college view | **Pass** |
| Mobile 375 px | **Pass**: one column, no horizontal overflow |
| Super Admin view | **Pass**: no outputs grid, versions, Generate or R-07; no `/reports` call. Draft reasons, technical appendix and evidence register are present. VISTAS badge reads "Reports not ready". |
| Successful Open/Download of a ready report | **Not tested**: no ready, published report exists locally, and making one would mean regenerating reports, which was out of scope. The buttons call the same functions as before. |
| College with no assessment | **Not tested** separately: the existing `RequireSprint` empty state handles it. |

The state rows used stubbed responses inside the browser tab only. No record was changed. The two disposable accounts and their tokens were deleted afterwards.

## Screenshots
- `college-desktop-vistas-real-data.jpg`
- `college-desktop-stage1-available-final-preparing.jpg` (stubbed state)
- `college-mobile-375.jpg`
- `super-admin.jpg`

## Limitations
- **"Report temporarily unavailable" covers several causes:** "failed", "missing" and "out of date" are not told apart to the college, by design, since no internal reasons are shown.
- **Older servers:** a server without the new `preparation` field shows a neutral "Not available yet" and never claims preparation is running.
- **Live site:** the badge shows "being prepared" only while a job runs. With `CAPABILITY_AUTO_PUBLISH` off and nobody pressing *Write explanations*, a published, out-of-date result stays "temporarily unavailable" until InGage rewrites it.

## Architecture
Unchanged. The old report-version backend (`/reports`) is untouched, only no longer shown. The change adds one read-only field to an existing endpoint and a separate college component. Publication, readiness gates, permissions, staff pages and the report generation flow are untouched.
