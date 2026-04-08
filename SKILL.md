---
name: 测试数据生成skill
description: Use this skill when the user wants random values, structured random records, or statistically constrained survey and SEM-oriented synthetic datasets. It supports progressive disclosure: route simple requests to deterministic random tools, route schema-based requests to structured generation, and route statistically constrained requests to a generation workflow that asks for missing requirements, detects conflicts, and reports unmet constraints instead of faking success.
---

# 测试数据生成skill

Use this skill for requests that involve random numbers, random tables, fitted synthetic data, survey data generation, or statistical acceptance criteria.

## Modes

- `quick`: simple random values such as booleans, integers, weighted choices, and direct draws from named distributions.
- `structured`: generate records or tables from a field schema, business rules, and simple distribution constraints.
- `fit`: fit or approximate an observed dataset or summary statistics, then generate synthetic data and evaluate it.
- `validate`: assess an existing dataset against requested tests without generating new data.

The primary path is statistical data generation, especially survey and SEM-oriented generation with explicit pass thresholds.

## First Step

Before doing substantive work, classify the request with [`scripts/route_request.py`](scripts/route_request.py).

Input can be:
- free text copied into a JSON field
- a structured spec JSON

The router returns:
- selected mode
- missing required information
- potential conflicts
- recommended backend family

For execution, use [`scripts/orchestrate_request.py`](scripts/orchestrate_request.py).

Current implementation status:
- `quick`: implemented
- `structured`: implemented for basic schema-driven tables
- `fit`: implemented for local CSV tabular fitting and for survey/SEM generation with iterative validation
- `validate`: implemented for local tabular validation and R-backed psychometrics/SEM validation when the SEM toolchain is installed

## Operating Rules

1. Do not silently invent statistical assumptions when they materially affect validity.
2. If the request is underspecified but safe defaults are acceptable, state the defaults explicitly.
3. If critical inputs are missing, stop generation and ask only for the smallest blocking set.
4. If constraints conflict, report the conflict and do not generate a fake "passing" dataset.
5. Treat "causal" claims strictly:
   - If the user asks for causal proof, require an identification setup.
   - If they only need path significance or mediation/moderation results, say that clearly.
6. Always preserve reproducibility metadata:
   - seed policy
   - generator/backend choice
   - thresholds
   - accepted and failed tests
7. Every generation run must emit a manifest that records:
   - field-level statistics
   - requested thresholds
   - target coefficients if any
   - generator parameters and backend choice

## Required Information By Mode

Read only the relevant reference file:

- `quick`: no extra reference needed unless the distribution is custom.
- `structured`: read [references/structured_spec.md](references/structured_spec.md)
- `fit`: read [references/fit_spec.md](references/fit_spec.md)
- `validate`: read [references/validation_catalog.md](references/validation_catalog.md)

## Backend Selection

Use [references/backend_matrix.md](references/backend_matrix.md) to map requirements to tooling.

High-level guidance:
- quick random values: local deterministic/random tool
- structured tables with constraints: schema-driven generator, optionally SDV-like backend
- fitted tabular data: local CSV-based fit backend is available now; SDV-like backend remains an external upgrade path
- survey/SEM constraints: Python latent-score generator plus `lavaan`/bootstrap validation workflow
- causal analysis: analysis backend only, never claim causal identification unless supplied

## Missing-Information Protocol

When critical information is missing:

1. Run the router.
2. Group missing items into:
   - blockers
   - optional refinements
3. Ask only for blockers.
4. If reasonable defaults exist, list them in one short block and proceed only if they do not alter the scientific meaning.

Examples of blockers:
- field names and types
- which variables are latent constructs
- required tests and pass thresholds
- target formula for mediation/moderation
- target coefficients when parameter coverage is required
- whether real data or summary stats are available for fitting

## Conflict Protocol

Report conflicts instead of forcing success. Common conflicts include:
- sample size too small for requested SEM complexity
- strong effects plus narrow confidence intervals at low `n`
- high reliability plus strict discriminant validity plus aggressive correlation targets
- causal claims without identification assumptions

When a conflict exists, output:
- conflicting requirements
- why they conflict
- what would need to change

## Output Contract

For any non-trivial request, produce:
- chosen mode
- accepted assumptions
- unresolved limitations
- backend plan
- output artifacts expected

For generation tasks, the intended artifacts are:
- generated dataset
- generation spec
- validation report
- generation manifest with field-level statistics and constraints
- conflict report if applicable

## Execution Notes

- `quick` mode requires a `distribution` object.
- `structured` mode requires `rows`, `fields`, and optional `output_format`.
- `fit` mode can execute locally when:
  - `observed_data_path` points to a CSV
  - requested tests are within the local tabular metric set
- `fit` mode can also execute locally for survey/SEM generation when:
  - `constructs` and `structural_model` are provided
  - thresholds are provided
  - `target_coefficients` are provided for `parameter_coverage`
  - `observed_fields` may be provided for additional categorical, ordinal, boolean, or continuous columns
- `validate` mode can execute locally for CSV schema inspection and threshold-aware reporting.
- `validate` mode can also execute R-backed psychometrics checks such as `cronbach_alpha` and `cfa_fit` when the SEM toolchain is installed.
- use [`scripts/check_environment.py`](scripts/check_environment.py) to inspect which dependency profiles are available
- Use assets examples for baseline invocation:
  - [assets/quick.bernoulli.json](assets/quick.bernoulli.json)
  - [assets/structured.demo.json](assets/structured.demo.json)
  - [assets/fit.tabular.json](assets/fit.tabular.json)
  - [assets/validate.tabular.json](assets/validate.tabular.json)
  - [assets/validate.sem.json](assets/validate.sem.json)
  - [assets/fit.sem.json](assets/fit.sem.json)
  - [assets/spec.template.json](assets/spec.template.json)

## Do Not

- Do not treat a language model as the random source for statistically controlled outputs.
- Do not claim that passing regression or bootstrap tests proves causality.
- Do not equate synthetic fit with privacy safety unless a privacy analysis was requested and run.
