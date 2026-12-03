# When is the generator advice worth using?

**Current review boundary (December 1):** the following is a retrospective
simulation under provisional capacity/rule assumptions. Its 1% threshold has
not been operator-approved. The application now labels these outputs simulation
only; passing a subsection below does not establish operational safety. See
[REVIEWER_GUIDE.md](REVIEWER_GUIDE.md).

November 30, 2026. Script: `scripts/check_acceptance.py --archive <zip>`;
record: `results/acceptance_azm.json`.

**Stated plainly:** this condition was written after the September test had
been opened. It is justified from the operator's workflow below, not fitted
to the result, and the sensitivity table shows how the verdict would change
under a different limit. It should be confirmed with the school.

## The condition

The advice is worth using in a period if all three hold:

| | Condition | Why |
| --- | --- | --- |
| **A. Safety** | The advised unit is below the actual hourly load in **at most 1% of hours** | Today the operator never undersizes (0 hours in the records). Any tool adds overload risk, so it must stay rare: 1% is about 7 hours a month, few enough for an operator to supervise. "Undersized" is measured against the highest output each unit ever reached, a lower bound on its rating, so the real risk is no higher than this. |
| **B. Value** | Oversized hours are **fewer than the operator's** on the same hours | The point of the tool is less unused capacity, so it must beat current practice, not a baseline. Hours where the operator switched units mid-hour, or no unit ran, are left out of both sides. |
| **C. Continuity** | With the meter feed missing, **every hour still gets a plan** | The team's constraint (chosen by the team; not formally approved by the professor): a plan with gaps is not usable. |

The advice scored is exactly what the system serves: the upper estimate,
the 10% reserve and the 3-hour minimum run.

## Result

| Period | Undersized (A: at most 1%) | Oversized: advice | Oversized: operator | B | C | **Verdict** |
| --- | ---: | ---: | ---: | :-: | :-: | :-: |
| May to August (rolling origin) | 14 of 2,699 hours, **0.5%** | 20.6% | 65.2% | yes | yes | **Passes** |
| September (test), whole month | 15 of 617 hours, **2.4%** | 48.2% | 55.5% | yes | yes | **Fails A** |
| September, days 1 to 7 (start of term) | 14 of 164 hours, **8.5%** | 39.1% | 60.2% | yes | yes | **Fails A** |
| September, days 8 to 30 | 1 of 453 hours, **0.2%** | 51.5% | 53.8% | yes, barely | yes | **Passes** |

Oversized shares are on the hours where one operator configuration ran the
whole hour (2,519 in May to August, 492 in September). In September, 26
hours had no generator running at all and are excluded; that never happened
before September.

### What this shows

- **In ordinary months the advice clearly beats current practice:** a third
  of the operator's oversizing, at a small and supervisable overload risk.
- **At the start of term it fails the safety condition.** 14 undersized
  hours in seven days, all at the morning switch-on, when the load jumped
  above anything the model had seen.
- **After the first week it meets the proposed simulation threshold, but its value nearly vanishes:**
  51.5% oversized against the operator's 53.8%. Two causes: the September
  load was high enough that large units were often justified, so the
  operator oversized less than before (55.5% against 65.2%); and the safety
  margin stayed wide after the first-week misses (see `FINAL_RESULTS.md`).
- The operator never undersized in any period.

### How sensitive the verdict is to the 1% limit

| Limit on undersized hours | May to August | September | September days 8 to 30 |
| --- | :-: | :-: | :-: |
| 0.5% | passes | fails | passes |
| **1% (chosen)** | **passes** | **fails** | **passes** |
| 2% | passes | fails | passes |
| 3% | passes | passes | passes |

September's verdict turns on the limit only between 2% and 3%. A school that
accepted up to 3% overload-risk hours would accept September as a whole; at
any stricter limit, the start of term rules it out.

### Note on figures elsewhere

`FINAL_RESULTS.md` reports 47.8% oversized in September, computed without the
3-hour minimum run; the 49.8% here (48.2% on operator hours) includes it, as
the system serves it. Undersized hours are the same (15) either way.

## What it means for the recommendation

- **Use the advice in ordinary months**, with the operator confirming each
  day's plan.
- **Do not use it in the first week after a change of term or timetable**;
  the operator should stay on the larger unit until the plan and the recent
  days look normal. The acceptance result is the evidence for this rule.
- **Expect little fuel saving in heavy months like September.** The value
  case rests on the ordinary months, and on a narrower safety margin, which
  would need new data to validate.
