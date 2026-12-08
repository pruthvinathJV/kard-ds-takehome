# Senior Data Scientist Take-Home Dataset: Ads & Causal Inference

## Scenario
A consumer app ran a two-week paid ad campaign to promote a new feature. Some existing users were exposed to ads and others were not.

The marketing team wants to know whether exposure caused higher engagement, measured as app sessions after the campaign touchpoint.

## Important caveat
Ad exposure was not randomized. Targeting favored users who looked more likely to engage, including users with stronger prior engagement and recent activity spikes. A naive exposed-vs-unexposed comparison will likely be biased.

## Files
- users.csv: one row per user
- ad_exposure.csv: one row per user, including treatment assignment and exposure/index date
- activity.csv: daily app sessions around each user’s exposure/index date
- interviewer_answer_key.csv: hidden guidance for interviewers; do not send to candidates

## Candidate task suggestion
Estimate the effect of ad exposure on sessions in the 7 days after exposure_date.

Suggested outcome:
- total sessions from exposure_date through exposure_date + 6 days

Suggested pre-period features:
- total sessions in the 7 days before exposure_date
- total sessions in the 28 days before exposure_date
- active days before exposure_date
- prior_engagement_score
- country
- device_type

Evaluation should focus on causal reasoning, leakage avoidance, assumptions, pragmatic modeling, and communication.
