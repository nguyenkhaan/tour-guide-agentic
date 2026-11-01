# Local fault-injection mock contract

The FastAPI application exposes these local-only routes. They reuse the same
application instance as the backend tests; run `uvicorn main:app --reload` from
`apps/backend` to call them over HTTP during a demo.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/mock/weather/forecast` | Weather success or a named fault scenario. |
| GET | `/mock/booking/search` | List synthetic booking options for one registered destination. |
| POST | `/mock/booking/hold` | Hold an option that belongs to the requested destination. |
| POST | `/mock/booking/confirm` | Confirm a hold; requires a non-empty `approval_id`. |
| POST | `/mock/booking/cancel` | Cancel a booking; requires a non-empty `approval_id`. |

`/mock/weather/forecast` accepts `scenario=success|timeout|rate_limited|anomalous`.
For `timeout`, `delay_ms` controls the deliberate wait before the mock returns
`504 UPSTREAM_TIMEOUT`; set a caller timeout below that delay to exercise a
client-side timeout. `rate_limited` returns `429 RATE_LIMITED`; `anomalous`
returns HTTP 200 with deliberately invalid forecast fields.

All mock payloads are synthetic. Error payloads consistently have
`{ "synthetic": true, "error": { "code", "message" } }`.
