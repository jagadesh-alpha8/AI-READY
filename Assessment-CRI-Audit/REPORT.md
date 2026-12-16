# Hide legacy CRI components from Assessment › Run and publish (16 Dec 2026)

## Summary
The legacy audit CRI parts are removed from the Run and publish page for every role:
- the **Recalculate audit CRI** button;
- the **Audit CRI (rubric over verified facts)** heading and its four statistics (Areas, Indicators, Evidence coverage, Verified evidence);
- the **Readiness by area** panel;
- the **Assessment controls** panel.

The current assessment flow is unchanged. Because those parts are gone, the page no longer calls the three APIs that only they used: the sprint overview, the scoring rubric configuration and the assessment-cycle detail. Their handler, messages and state are also removed.

## Modified files
| File | Change |
|---|---|
| `frontend-new/src/pages/Assessment.tsx` | Only this file. The legacy CRI JSX, its state and its three loaders are removed. `RunHistory` is kept under its existing `!DEMO_MODE` condition. Unused imports are removed. |

**Not modified:** backend, database, `DEMO_MODE` configuration, `CriStanding.tsx`, `ScoreHistory.tsx`, the Results page, `workspace/AssessmentPage.tsx`, and every other page.

**Note on the live site:** in demo mode (the live site), Assessment › Run and publish is drawn by `workspace/AssessmentPage.tsx` (`App.tsx`: `assessment: DEMO_MODE ? AssessmentPage : Assessment`). That component never contained the legacy CRI parts, so the live site already looked like this. The change makes the local, non-demo page match.

## Screenshots
| | |
|---|---|
| Before, top (button visible) | `before-top.jpg` |
| Before, legacy section | `before-legacy-cri.jpg` |
| After, top (local) | `after-top-local.jpg` |
| After, page end (run history, then footer, no blank space) | `after-bottom-local.jpg` |
| After, tablet 768 | `after-tablet.jpg` |
| After, mobile 375 | `after-mobile.jpg` |
| Demo mode (as live) | `after-demo-mode.jpg` |

## Functional tests (disposable Super Admin on VISTAS; deleted afterwards)
| Check | Local (demo off) | Demo on (port 5174) |
|---|---|---|
| Recalculate audit CRI hidden | **Pass** | **Pass** |
| Audit CRI heading and statistics hidden | **Pass** | **Pass** |
| Readiness by area / Assessment controls hidden | **Pass** | **Pass** |
| Start new assessment / Run the assessment again visible | **Pass** | **Pass** |
| Assessment runs table and run detail (RunHistory) | **Pass** | Not shown in demo, as before |
| Review-questions notice and Facts to settle link | **Pass** | **Pass** (as "Before you run or publish" counts) |
| Conflicting facts notice | **Pass** | **Pass** |
| Final result 26.1 / 100 unchanged | **Pass** | **Pass** (26, Silver) |
| Reports link and publication area | **Pass** | **Pass** |
| Legacy APIs not requested | **Pass**: no overview, scoring-config or `/score` calls | n/a |
| No blank sections | **Pass** | **Pass** |
| No new console errors on this page | **Pass** | **Pass** |
| Tablet 768 / mobile 375, no page overflow | **Pass** | Not tested |

Nothing was pressed: no run was started, nothing was published or withdrawn, and no AI call was made.

## Regression
| Check | Result |
|---|---|
| Frontend unit tests | **Pass**: 86/86 |
| TypeScript (`tsc -p tsconfig.app.json`) | **Pass** |
| ESLint | **Pass** |
| Production build | **Pass** |
| Backend tests | Not run: no backend change |

## Confirmations
- The current assessment flow is preserved: start, run history, review and conflict notices, Stage 1 and final results, follow-up questions, report readiness, writing, and publish and withdraw are untouched. They live in `CapabilityRunControl`, `RunHistory`, the Questionnaire and the publish panel, none of which changed.
- No backend, API or database change was made in this task. The legacy CRI endpoint (`POST /sprints/{id}/score`) and its data still exist; they are just no longer shown here.
- The temporary demo-mode launch entry was removed from `.claude/launch.json` after testing.
