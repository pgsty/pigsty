# Edge Functions source

`main/index.ts`, `main/memory-pressure.ts`, `main/logging.ts`,
`main/events/index.ts` and `deno.jsonc` follow the official Supabase
[`self-hosted/v0.8.6` tree](https://github.com/supabase/supabase/tree/d65dacdb74d173f73839c98c09d74ddcc88a6502/docker/volumes/functions),
commit `d65dacdb74d173f73839c98c09d74ddcc88a6502`.

The worker retains legacy HS256 and ES256/RS256 JWKS verification, the upstream
authentication error format, and the per-request `SUPABASE_FUNCTION_SLUG`.
It also accepts the gateway-minted `sb-api-key` header for `sb_` API keys,
returns structured `{ code, message }` errors with CORS headers, retries retired
workers, and reclaims idle workers under the container memory limit
(`FUNCTIONS_MEMORY_LIMIT`, default `2g`).
The shared import map resolves `@supabase/functions-js` and `@supabase/server`.
