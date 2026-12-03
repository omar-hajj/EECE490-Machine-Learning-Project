# 7-minute presentation script

Deck: `docs/presentations/Lebanon-Energy-7min.pptx` (9 slides). The same text is in each slide's speaker notes.
About 700 words: roughly 5.5 minutes of speaking plus slide changes, so about 7 minutes. That leaves time for questions.

| Slide | Speaker | Time |
| --- | --- | --- |
| 1. Title | Omar | 0:00–0:15 |
| 2. The operator oversizes most hours | Omar | 0:15–1:05 |
| 3. What we built | Omar | 1:05–1:35 |
| 4. One model with an uncertainty margin | Omar | 1:35–2:25 |
| 5. Ridge slightly improves on the weekly baseline | Houssein | 2:25–3:20 |
| 6. One shared model: clear gains, one clear cost | Omar | 3:20–4:15 |
| 7. Most failures occurred in September's first week | Sami | 4:15–5:00 |
| 8. The upper estimate helps, but misses the limit | Sami | 5:00–5:45 |
| 9. What we need before real operation | Houssein | 5:45–6:40 |

Speakers are a suggestion; swap slides as you like. Each member should also be ready to explain their own contribution and defend one choice in Q&A ([DEFENSE_PREP.md](../DEFENSE_PREP.md)).

## 1. Title (Omar, 0:00 to 0:15)

We are Omar, Houssein and Sami. Our project forecasts tomorrow's electricity demand for Lebanese buildings that run on their own generators, so the operator can choose the right generator for each hour.

## 2. The operator oversizes most hours (Omar, 0:15 to 1:05)

Here is the problem. Azm campus in Tripoli has four diesel generators, from 146 to 413 kilowatts, and every hour someone chooses which one runs. From the meter and generator records for May to August, the operator ran a larger generator than needed in 65% of single-generator hours, and never one too small. Safe, but wasteful. With our advice the same hours drop to about 21% oversized, at the price of 0.5% too small. We measure capacity, not fuel: we have no fuel records, so we do not claim a saving.

## 3. What we built (Omar, 1:05 to 1:35)

This is the working page. For tomorrow it shows the hourly forecast of net load, which is demand minus solar, and an upper estimate to plan for. Given the generator list, it proposes a simulated schedule. Any building can be added by uploading its meter file. It never switches equipment: the operator decides.

## 4. One model with an uncertainty margin (Omar, 1:35 to 2:25)

How it works. The model uses only what is known at midnight: the same hour yesterday and last week, the hour of the week, and holidays. Since yesterday we serve one XGBoost model trained on 18 sources, about 174,000 hours: Azm, two other Lebanese buildings, a community of six meters, simulated data and German sites. The upper estimate adds the 90th percentile of the building's own errors over the last 28 days, recomputed every day, so it adapts. Everything is compared against the same hour last week.

## 5. Ridge slightly improves on the weekly baseline (Houssein, 2:25 to 3:20)

We kept September, the last and hardest month, aside and opened it once. On 617 hours the model's error was 20.2% against 22.4% for the same hour last week. That is better, but honestly small: a bootstrap over whole days gives a 95% interval for the difference of minus 8.2 to plus 1.8 kilowatts, which includes zero. So September alone does not prove the model beats the baseline. Most of the safety comes from the error margin; we checked this by giving the baseline the same margin and holidays.

## 6. One shared model: clear gains, one clear cost (Omar, 3:20 to 4:15)

Yesterday we switched to one model for every building. Ridge, XGBoost and a neural network were each trained on all 18 sources, and XGBoost had the lowest validation error, so the rule we fixed in advance picked it. It is better at Azm in August, 14.2 against 16%, and much better at Souraya, which has only five months of history. But it is worse at Azm in September, 32 against 22%: September's load rose above anything in training, and trees cannot predict above that. We checked the neural network the chapter 7 way, with learning curves, five sizes, early stopping and five seeds, and that check found three data bugs that we fixed before retraining.

## 7. Most failures occurred in September's first week (Sami, 4:15 to 5:00)

Where it fails: 14 of the 15 undersized hours in September were in the first week of term, when demand jumped faster than the model's recent history. I tested whether a 6 a.m. reading could warn of a bad morning, tuned on May to July and checked on August. At a 10 kilowatt threshold it caught 9 of 11 risk days but gave 9 false alarms. Too noisy, so we did not adopt it. Instead, a known term change or event is handed to the operator.

## 8. The upper estimate helps, but misses the limit (Sami, 5:00 to 5:45)

The upper estimate is what makes it usable. With the forecast alone, the generator was too small in 9.7% of September hours; with the upper estimate, 2.4%. But we proposed a limit of 1%, after the test, and September fails it. Coverage was 88.7% against a 90% target. So human review stays essential.

## 9. What we need before real operation (Houssein, 5:45 to 6:40)

What works: 24-hour forecasts from meter history, a fair comparison with a weekly baseline, upper estimates and fallbacks when meter data is missing, and an upload and review flow that refuses bad files and recovers from a missing model. Use it as a planning aid in ordinary weeks; keep the operator's judgement in the first week of term and whenever a fallback is shown. Before real operation we need confirmed generator ratings, new unseen months and a re-checked safety margin. Thank you; we are happy to take questions.

## If you must cut to 5 minutes

Skip slide 3 (the page; say one sentence on slide 2 instead) and slide 8
(the upper estimate; say "the margin cut too-small hours from 9.7% to 2.4%,
still above our 1% limit" at the end of slide 7). That saves about 75 seconds.

## Likely questions (short answers)

- **How does the operator know why it forecast that?** The page splits the
  peak hour into an average level plus the effect of each input, and the
  parts add up to the forecast. For XGBoost this uses TreeSHAP, built into
  the library; for example, Azm on 1 September at 07:00: average 28 kW,
  yesterday +67, last week +36, time of week −3, forecast 129 kW, margin +80,
  plan for 208 kW.

- **Why serve a model that is worse on your September?** The selection rule was fixed before looking at September: lowest validation error. Choosing by the test month would be leakage. Ridge is one setting away if exact explanations matter more.
- **Does it save fuel?** Not measured. We have generator choices, not fuel records, so we report oversized hours as a proxy.
- **Why not train XGBoost and the network on the community too?** At building level they were not better than Ridge on short histories. On the community the margin mattered more: 84.3% coverage against 52.4% with a fixed margin.
- **What would change your conclusion?** Confirmed generator ratings, or new unseen months where undersizing stays above 1% outside term starts.
