# Pet Match Service

## Run

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Swagger UI: `http://localhost:8000/docs`  
OpenAPI JSON: `http://localhost:8000/openapi.json`

## Health check

`GET /health` returns:

```json
{"status":"ok"}
```

## Decision

`POST /decision` accepts:

```json
{
  "profile": {
    "hours_away_per_day": 9,
    "home_size_m2": 40,
    "has_yard": false,
    "budget_monthly": 20000,
    "experience_level": "beginner",
    "has_children": true
  }
}
```

`POST /decision` evaluates all configured `pet_type` values and returns:
- `best_match` (min by `hard_fails`, then `risk_score`)
- `alternatives` (top 3 after best)
- `evaluations` (ranked full list)

## Evaluate (ТЗ-формат)

`POST /evaluate`:

```json
{
  "pet_type": "dog",
  "profile": {
    "apartment_size_m2": 40,
    "has_children": true,
    "monthly_budget_rub": 20000,
    "work_hours_per_day": 9
  }
}
```

Возвращает:
- `compatible`
- `risk_level`
- `reasons` (человекочитаемые причины)
- `alternatives` (`pet_type` + `why`)

## Rules management

`GET /pets` returns current `pet_type` values from `rules.yaml`.

`POST /rules/reload` reloads `rules.yaml` from disk without server restart.

## Docker

```bash
docker compose up --build
```

```bash
curl http://localhost:8000/health
curl http://localhost:8000/pets
curl -X POST http://localhost:8000/decision \
  -H "Content-Type: application/json" \
  -d '{
    "profile": {
      "hours_away_per_day": 10,
      "home_size_m2": 25,
      "has_yard": false,
      "budget_monthly": 12000,
      "experience_level": "beginner",
      "has_children": false
    }
  }'
```
