# Did the February ad campaign increase app sessions?

**To:** Marketing leads | **From:** Data Science | **Date:** 2026-12-08

## The answer

**Yes. Seeing the campaign's ads caused about 4 extra app sessions per user (+3.9, likely range +3.5 to +4.4) in the 7 days starting on the day of exposure.** That is an **18% lift** over what the same users would have done without the ad.

*Ranges in this memo are 95% ranges: the span of values the data support.*

## What it means for the business

- **Per user:** people who saw the ad averaged 25.6 sessions that week, against an estimated 21.7 had they not seen it.
- **In total:** about **11,000 extra sessions** (range 9,700 to 12,300) in the first week, across the 2,817 exposed users we could compare fairly.
- **The boost is short-lived.** The extra activity is largest on the day of the ad (+0.7 sessions that day) and fades to about zero by day 14. Days 7 to 14 add roughly 1.3 more sessions per user (a descriptive figure, outside the planned tests). Treat the campaign as a short-term lift, not a lasting change in habits.

## How sure we are

<img src="../outputs/memo/memo_naive_vs_true.png" style="width:74%">

- **The simple comparison is misleading.** Exposed users had 10.3 more sessions than unexposed users. But the campaign targeted people who were already heavy users and had just had a busy few days, so they would have used the app more anyway. Comparing each exposed user with unexposed users who had the same past behavior gives 3.9. **The simple comparison overstated the effect about 2.6 times.**
- **A test where we knew the answer.** We ran the same comparison on a two-week period *before any ad ran*, where the true effect must be zero. The simple comparison already showed a 6-session "effect" (+6.0), which is pure selection. Our method found essentially nothing (-0.1, range -0.5 to +0.3).
- **Every method agrees.** Four different ways of adjusting for who was targeted all land between +3.8 and +4.0 sessions.
- **Stress tests.** We re-ran the analysis more than a dozen planned ways: dropping the day of exposure, capping the heaviest users, changing the statistical model, removing groups of inputs, excluding users with unreliable signup dates, and setting aside hard-to-compare users. Every version stays positive, between +3.6 and +4.1 sessions.
- **Hidden factors.** Ads were not assigned at random, so a factor we did not measure could in principle explain part of the result. In a simpler check model (which shows +3.6), a hidden factor as strong as the engagement score, the biggest measured difference between targeted and untargeted users, would still leave at least +3.0. Even one three times as strong leaves about +2.6.

## Targeting insight

<img src="../outputs/memo/memo_effect_by_engagement.png" style="width:64%">

- **In extra sessions, the top third gained more than the bottom third:** +4.2 vs +2.5 per user. This difference was planned in advance and holds up statistically. Targeting engaged users was not wasted on people who would have used the app anyway.
- **In percentage terms, the order reverses.** Measured against what each group would otherwise have done, the bottom third grew 23% and the top third 14% (descriptive).
- **The pattern is not a straight line.** The middle third (+4.4, shown for completeness only) did at least as well as the top third.
- **Users the campaign did not reach.** Had they seen the ad, we estimate about **+3.2 extra sessions each** (range +3.0 to +3.5), somewhat fewer than the +3.9 for users who were reached. This is the right figure to plan with if reach is widened.
- **Not settled:** users with a bigger recent burst of activity may respond more, but that result is borderline. We found no reliable difference between users first reached in week 1 and week 2 of the campaign.
- **What we cannot conclude:** which group is the better buy. That depends on the cost of reaching each group, which we do not have.

## What we can't tell you

- **Return on investment.** There is no cost data, so we cannot say whether the campaign paid for itself.
- **Feature adoption.** We measured app sessions, not whether people used the new feature the campaign promoted.
- **Dose.** We do not know how many ads each person saw, so we cannot say whether more ads mean more effect.
- **Proof from a randomized test.** This is an observational analysis. It holds up under every stress test, but only a randomized holdout can rule out hidden factors entirely.
- **Effects beyond two weeks.** Our data end 14 days after exposure.

## Recommendations

1. **Build a randomized holdout into every future campaign.** Randomly withhold the ad from a small share of eligible users. This measures the lift directly, with no statistical assumptions, and makes return on investment easy to compute.
2. **Compute cost per extra session now.** Cost per extra session = campaign spend ÷ 11,022 (range about 9,700 to 12,300). For a single group: cost to reach one user ÷ extra sessions per user (bottom third 2.5, top third 4.2; newly reached users about 3.2). Compare the result with what a session is worth to the business.
3. **Choose targeting on cost per extra session, not on engagement alone.** Engaged users add more sessions per person; lighter users grow more relative to their usual use. Test lighter users with a holdout before scaling.
4. **Track the right outcomes.** Log ad impressions per user with timestamps, and measure adoption of the promoted feature directly.
5. **Plan around the fade.** If the goal is lasting engagement, test a follow-up touchpoint in the second week, measured with a holdout.

## How we did it

We compared each exposed user with unexposed users who had the same app activity over the four weeks before, the same recent burst of activity, the same engagement score, device, and country. We combined two adjustments (weighting the comparison group to match the exposed group, and a model of expected sessions) in a "doubly robust" method that stays accurate if either adjustment is right. The full plan, including every check and pass mark, was written down and signed off before we looked at results, and the post-ad data stayed locked until the comparison had passed its checks. Details are in the technical report; the code and full analysis are at https://github.com/pruthvinathJV/kard-ds-takehome.
