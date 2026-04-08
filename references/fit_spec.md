# Fit Spec

Use this for requests that need synthetic data fitted to real data, summary statistics, or formal statistical targets.

## Minimum Required Inputs

- one of:
  - observed dataset
  - summary statistics sufficient for generation
- target row count
- variable schema
- validation targets

## Additional Inputs For Survey / SEM Tasks

- construct definitions
- item-to-construct mapping
- item loadings or a loading policy
- optional observed fields to append
  - categorical
  - ordinal
  - boolean
  - continuous
- score scale and coding
- structural equations or path model
- test thresholds
- target coefficients when parameter coverage is required
- bootstrap sample count when interval or stability targets are required

## Additional Inputs For Mediation / Moderation

- predictor variables
- mediator variables
- moderator variables
- outcome variables
- control variables if any
- target effect directions
- whether significance, effect size, CI width, or coverage are required
- exact coefficients to cover if `parameter_coverage` is requested

## Additional Inputs For Causal Requests

Require explicit causal assumptions, such as:
- treatment
- outcome
- covariates
- identification strategy
- estimand

If absent, downgrade the request to association/path analysis and say so.
