# Backend Matrix

This file maps requirement classes to backend families. It is selection guidance, not a promise that every combination is jointly satisfiable.

## Quick Mode

- Bernoulli / categorical / integer / weighted choice
  - backend: local random utility
  - notes: record seed and parameters

## Structured Mode

- field schema + simple ranges + business rules
  - backend: local schema generator
- multi-column distributions + constraints
  - backend: SDV-style tabular synthesizer or custom generator

## Fit Mode

- fit from sample table
  - backend: local tabular fit workflow is available now; SDV-style synthesizer remains a future external backend
- fit from summary stats only
  - backend: custom parametric or copula-based generator
- survey / latent variables / factor structure
  - backend: Python latent-score generator plus `lavaan` validation
- mediation / moderation / bootstrap CI / coverage targets
  - backend: composite-regression bootstrap workflow with explicit target coefficients for coverage

## Validate Mode

- reliability / validity
  - backend: psychometrics toolkit
- confidence interval width / coverage / bootstrap stability
  - backend: Monte Carlo simulation toolkit
- causal analysis
  - backend: causal inference toolkit, only if assumptions are specified

## Current Local Backends

- `local_random_utility`
  - implemented
- `schema_generator`
  - implemented
- `tabular_fit_workflow`
  - implemented for CSV-based empirical fitting and basic distribution comparison
- `psychometrics_sem_workflow`
  - implemented for observed-data validation and iterative survey/SEM generation when the R SEM toolchain is installed

## Red Flags

Escalate or stop when:
- a user requests causal proof without an identification design
- requested thresholds are unspecified
- privacy safety is requested without a privacy metric
- the sample size is too small for requested model complexity
