# Edge Functions source

`main/index.ts`, `main/memory-pressure.ts`, `main/logging.ts`, `main/metrics.ts`,
`main/events/index.ts` and `deno.jsonc` follow the official Supabase
[`self-hosted/v0.8.7` tree](https://github.com/supabase/supabase/tree/9a003b4ac08434d9b2cdce9d024ebf3785f653ca/docker/volumes/functions),
commit `9a003b4ac08434d9b2cdce9d024ebf3785f653ca`.

The worker retains legacy HS256 and ES256/RS256 JWKS verification, the upstream
authentication error format, and the per-request `SUPABASE_FUNCTION_SLUG`.
It also accepts the gateway-minted `sb-api-key` header for `sb_` API keys,
returns structured `{ code, message }` errors with CORS headers, retries retired
workers, and reclaims idle workers under the container memory limit
(`FUNCTIONS_MEMORY_LIMIT`, default `2g`).
The shared import map resolves `@supabase/functions-js` and `@supabase/server`.
