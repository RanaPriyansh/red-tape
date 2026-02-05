# MVP Flow

## 1) Create a business
`POST /businesses`

## 2) Upload documents
`POST /documents/upload` (multipart form: `business_id`, `file`)

Optional: refresh business profile from extracted docs
`POST /businesses/{id}/profile/refresh`

## 3) Import grants + rules
`POST /grants/import` with JSON file or CSV

Sample file: `docs/sample-grants.json`

JSON structure:
```json
{
  "grants": [
    {
      "name": "Example Grant",
      "sponsor": "Agency",
      "region": "Canada",
      "summary": "...",
      "deadline": "2026-03-01",
      "requirements": {
        "required_fields": ["revenue", "employee_count"]
      },
      "rules": [
        {
          "rule_type": "hard",
          "rule_json": {"field": "revenue", "op": "between", "min": 500000, "max": 50000000}
        }
      ]
    }
  ]
}
```

## 4) Run matching
`POST /matching/run` with `{ "business_id": "..." }`

The response includes `match_id` values you can use to create applications.

## 5) (Optional) Create an application template
`POST /templates` with:
Sample file: `docs/sample-template.json`
```json
{
  "grant_id": "<grant-id>",
  "name": "default",
  "required_fields": ["revenue", "employee_count", "province"],
  "template_json": {
    "narrative_prompts": ["Describe the project impact in 2-3 sentences."]
  }
}
```

## 6) Create application + draft
Option A: create directly
`POST /applications` then `POST /applications/{id}/draft`

Option B: create from match
`POST /applications/from-match` with `{ "match_id": "..." }`

## 7) Run audit
`POST /applications/{id}/audit`

## 8) Download package
`GET /applications/{id}/package`
