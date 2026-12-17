# Publishing results to colleges: three questions for Siddharth

17 Dec 2026. Nothing below has been changed yet; we would like your decision first.

## How publishing works today

- Each college sees **one** published result at a time: either its Stage 1 result or its final result.
- **Automatic publishing** (now switched on, on live and locally) publishes a result only once its reports are
  ready: the score explanations and next steps are written by the current version.
- **Staff can press Publish** on any completed result, at any time, ready or not.
- Publishing only chooses which result the college sees. It does not write the report text. That needs
  "Write the score explanations" and "Write the next steps", which are paid AI calls.

## What we found while testing (VISTAS, local copy)

1. **A result can be published while its reports are not ready.** The college then sees the result on screen,
   but both report cards say "Report temporarily unavailable" and cannot be opened or downloaded. Staff see
   "Reports not ready" and "Published to college" side by side. VISTAS is in this state on live and locally:
   its text was written by older versions (explanations 0.4, next steps 0.2).
2. **Staff can go back from a final result to Stage 1.** Publishing a Stage 1 result after the final result
   replaces the final result for the college. It is easy to do by accident.
3. **The college then gets a confusing message.** When it sees Stage 1 again with the follow-up questions closed,
   its Overview says "Your final result is being prepared", even though nothing is being prepared.

## Questions

**Q1. Should Publish require the reports to be ready?**
- A. Yes. Publish is disabled until both texts are written, with the reason shown; the server enforces the same
  rule. A college never sees a result it cannot download. *(our recommendation)*
- B. No, keep it as today, but tell the college clearly that its reports are still being finalised.

Results already published while not ready (VISTAS) would stay published either way.

**Q2. Should staff be able to republish a Stage 1 result once a final result exists?**
- A. No. Once a final result exists, the Stage 1 result can be looked at but not published. If the final result
  is wrong, staff withdraw it. *(our recommendation)*
- B. Yes, as a rollback, with a clear warning before publishing.

**Q3. What should the college read while it waits for its final result?**
Our proposed wording:
- While the final result's reports are being written: "Your final result is being prepared."
- When it waits for InGage (auto-publishing off, or staff withdrew a result): "Your final result is with InGage
  for review. It appears here once it is shared with you."
- When reports are published but not yet written: "Your report is being finalised by InGage."

Is this wording right, or would you like it phrased differently?

**Q4. VISTAS now.** Should we write its report text again (two paid AI calls per result, on live) so it can
download its final result's reports?
