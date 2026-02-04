# Eligibility Rule Schema (V1)

Rules are stored as JSON in `eligibility_rules.rule_json`.

## Fields
- `field`: dot-path into the business profile (e.g., `revenue`, `province`, `certifications`)
- `op`: operator (`eq`, `in`, `gte`, `lte`, `between`, `exists`)
- `value`: comparison value (for `eq`, `in`, `gte`, `lte`)
- `min`, `max`: bounds for `between`

## Examples

Revenue between 500k and 50M:

```json
{
  "field": "revenue",
  "op": "between",
  "min": 500000,
  "max": 50000000
}
```

Province in Ontario or Quebec:

```json
{
  "field": "province",
  "op": "in",
  "value": ["ON", "QC"]
}
```

Certification exists:

```json
{
  "field": "certifications",
  "op": "exists"
}
```
