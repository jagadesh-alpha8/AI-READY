# Assessment Setup page: audit, fixes and tests

Date: 16 Dec 2026. Page: `frontend-new/src/pages/SprintSetup.tsx` (Institution › Assessment setup, InGage staff only).
Branch A2, nothing committed. Tests ran against the local database with disposable records, which were removed
afterwards. No AI service was called.

## 1. Issues found, causes and fixes

| # | Issue (before) | Root cause | Fix (after) |
|---|---|---|---|
| 1 | Completion showed the stored `completion_percentage` (e.g. 0%) next to a published final result. | The card read a stored field that follows the old sprint statuses, not the journey. | The card derives the figure from the journey: 20% for each completed step. A staff preview stays at its step and is never counted as published. Nothing is written back. A failed load shows "—" with Try again, not a step. |
| 2 | Evidence owners counted **owner roles** (`by_role.length`), not people. | Wrong field. | Counts distinct assignee user ids from `by_assignee`, each person once. Unassigned items are shown apart. A failed load shows "Could not load", not 0. |
| 3 | Open decisions = pending facts + open gaps, counting one decision two or three times (a fact, its "unconfirmed" gap, and the conflict that settles it). | No de-duplication. | New server field `decisions` (`apps/facts/work_summary.open_decisions`) counts each decision once, using foreign keys only. A conflict absorbs the pending facts it links. A pending fact absorbs its unconfirmed or low-confidence gaps. Missing documents and other gaps stay independent. Overdue counts the decisions that have any overdue record. The card shows the breakdown. VISTAS: 482 records → 213 decisions. |
| 4 | "Days remaining" used `toISOString()`, the UTC day, which is wrong in India before 05:30. Duration counted the same day as 0 days. Reversed dates showed a negative duration. | UTC date and an exclusive difference. | Local calendar day. Duration includes both ends (same day = 1 day). "Due today", "N days remaining" and "N days past the target date" use correct plurals. Partial and reversed dates show "—" with the reason. |
| 5 | A target date before the start date was only refused by the server. | No check in the form. | Inline error under the date fields, and Save is disabled. The server check is still there and was verified. |
| 6 | Timeline: one vertical list, and only 4 columns where a workspace rule applied. | The shared `.ws .timeline` rule has 4 columns. | Page-scoped CSS: five steps in one row with a joining line on desktop and tablet, one column on phones. |
| 7 | Checklist: whitespace-only scope counted as done; failures and loading counted as "not done"; the benchmark, team and dates items claimed more than the data shows. | Truthy check; two-state item; labels. | Scope is checked after trimming. Each item has four states (done, not done, checking, could not be checked) plus a retry. Labels now match the data: the benchmark item names the college's newest cycle and says cycles aren't linked to a sprint; the team item says "IQAC Coordinator invited and active" and shows the invitation state; the dates item says "Start and target dates planned"; documents are counted for this sprint only. The subtitle separates baseline readiness from progress. |
| 8 | Save: a fast double click could send two requests; the form kept the previous assessment's values after a switch, so saving could write them to the newly selected one. | Busy state only; the form wasn't reset on a switch. | One request at a time (a ref guard). The whole page body remounts when the assessment changes. On failure the error says "not saved" and the typed values stay. |
| 9 | An archived plan could still be edited from the page. | The form was always shown. | Archived: notice, form hidden. **The server still accepts edits to an archived sprint**; see section 5. |
| 10 | After Delete, the success message disappeared as the page moved on to another assessment. | The message lived inside the remounted body. | "SPR-… was deleted." is kept above the body. |
| 11 | Switching quickly between assessments could show the previous one's data, and the page could fall back to another college's data. | Shared loader issue, fixed earlier today in `hooks/useResource.ts` (outside this task); stale form state was fixed here (#8). | Verified with a delayed response: nothing leaks. |

## 2. Changed files

| File | Why |
|---|---|
| `frontend-new/src/pages/SprintSetup.tsx` | The page: derived progress, owners, decisions, dates, checklist states, save guard, archived read-only, remount per assessment, delete message. |
| `frontend-new/src/pages/SprintSetup.css` (new) | Page-scoped timeline and checklist styles. |
| `frontend-new/src/utils/sprintSetup.ts` + `.test.ts` (new) | The page's pure calculations (dates, progress, owners, breakdown, checklist state), unit-tested. |
| `backend/apps/facts/work_summary.py` | Additive `decisions` field in GET /sprints/{id}/work-summary. Existing fields are unchanged, and only this page reads the endpoint. |
| `backend/apps/facts/test_open_decisions.py` (new) | Tests for de-duplication, overdue subset, settled records and distinct assignees. |

No shared hook, shared component, global style, permission or other page was changed for this task.

## 3. Test results

### Automated

| Check | Command | Result |
|---|---|---|
| Page logic tests (8) | `node --test src/utils/sprintSetup.test.ts` | Pass |
| All frontend tests | `node --test $(ls src/utils/*.test.ts src/*/*.test.ts \| sort -u)` | Pass (83 of 83) |
| TypeScript | `npx tsc -p tsconfig.app.json --noEmit` | Pass |
| Lint | `npx eslint src` | Pass |
| Production build | `npm run build` | Pass |
| New backend tests + ownership | `manage.py test apps.facts.test_open_decisions apps.facts.test_ownership` | Pass (19) |
| Backend regression | `manage.py test apps.facts apps.gaps apps.sprints apps.reports` | **Pass**: 409/409 |

### Browser (built-in browser, signed in as a disposable Super Admin on localhost)

| Scenario | Result | Evidence |
|---|---|---|
| New assessment (test A): first step and progress | Pass | 20%, "Step 2 of 5: Documents"; timeline Set up done, Documents current |
| Final result published (VISTAS, read-only view) | Pass | 100%, "Final result published", five steps done |
| Empty college assessment (Preview College) | Pass | Its own values, no other college's data |
| Target before start | Pass | Inline error; Save disabled |
| Save, then reload | Pass | 31 days, 15 days remaining; dates kept |
| Double-click Save | Pass | One PATCH in the network log |
| Failed save | Pass | "The sprint plan was not saved: …"; typed scope kept |
| Whitespace-only scope | Pass | Stays unticked; ticks once real text is saved |
| Save leaves status, stored completion and score unchanged | Pass | API: status draft, completion_percentage 0, overall_cri null |
| Owners: repeated user, unassigned | Pass | 2 people (one with 3 items), 2 unassigned items |
| Decisions: linked facts, conflict, independent gaps | Pass | 4 = 1 fact · 1 conflict · 1 missing document · 1 other gap · 1 overdue (7 records) |
| Work-summary failure, then Try again | Pass | "Could not load" and "could not be checked", then the real values |
| Run-list failure, then Try again | Pass | Completion "—"; steps not marked; recovers to 20% |
| Rapid switch with a delayed response | Pass | VISTAS response held 3 s; page shows test A only |
| Archive: Cancel | Pass | Still draft (API) |
| Archive: confirm, reload | Pass | Notice, form hidden, only Delete left; same after reload |
| Delete: Cancel | Pass | Assessment still listed |
| Delete an archived assessment | Pass | Removed; "SPR-… was deleted." |
| Delete an in-progress assessment (API) | Pass | 400 "Archive it first"; still there |
| College user on another college's assessment (API) | Pass | work-summary 403, edit 403, nothing changed |
| Desktop 1440 / tablet 768 / mobile 375 | Pass | No horizontal overflow; screenshots in this folder |

### Not tested

| Scenario | Why | Coverage instead |
|---|---|---|
| Stage 1 published, follow-up pending/completed, final draft preview, in the browser | Needs capability runs and publications as fixtures; these weren't created, so that a real assessment wasn't touched | Unit tests of `journeyOf` + `journeyPercent` for every state, preview included |
| Logout and sign in again | The test sign-in was a token, with no password | Values are read from the server on every load; reload verified |
| Other time zones in the browser | Browser ran in IST only | Unit test of the local-day rule at 00:30 |
| Consultant role, and a college user in the browser | Only a Super Admin test user was signed in | Page access is staff-only (existing access tests); API checks for a college user above |
| Assessment run, follow-up questions, reports, publication end to end | Paid AI calls and real report generation avoided | No code in those workflows changed; backend suites above |

## 4. Screenshots (test data)

`desktop-1440.jpg`, `tablet-768-top.jpg`, `tablet-768-checklist.jpg`, `mobile-375-top.jpg`, `mobile-375-form.jpg`.

## 5. Limitations and shared dependencies

- **The server accepts edits to an archived sprint.** PATCH /sprints/{id} on an archived sprint returned 200 and saved the change. The page now hides editing, but that is not server protection. A fix belongs in `apps/sprints/serializers.py` (refuse field changes when the status is archived), which is shared sprint behaviour and was not changed.
- **Benchmark cycles are not linked to a sprint.** The checklist can only show the college's newest cycle, and says so.
- **Team:** only the IQAC Coordinator's invitation state is available, and the item is labelled that way.
- **Review and sign-off dates:** no confirmation is stored, so the item was renamed to "Start and target dates planned".
- **Choosing a college:** the sidebar lists assessments, not colleges, so a college without an assessment can't be selected there. Unchanged.
- **Ready for baseline review** uses the existing rule (no pending facts and no open fact gaps). An assessment with no facts at all counts as ready. Unchanged.
- **Delete:** the page offers Delete for draft and archived sprints; the server also allows completed ones. This is the existing behaviour and was kept.
