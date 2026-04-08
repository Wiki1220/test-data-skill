# Structured Spec

Use this for schema-driven synthetic tables that do not require fitting to real data.

## Minimum Required Fields

- `rows`
- `fields`
- `output_format`

## Field Definition

Each field should include:

- `name`
- `type`
  - `integer`
  - `float`
  - `boolean`
  - `categorical`
  - `date`
  - `likert`
- `constraints`
- optional distribution settings

## Useful Optional Fields

- cross-field rules
- missingness policy
- seed policy
- marginal targets
- correlation hints

## Example Questions To Ask

- What are the field names and types?
- Are any columns derived from others?
- Are there hard rules, such as monotonic dates or non-negative amounts?
- Do any columns need approximate target distributions?
