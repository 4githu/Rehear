# Re:hear backend candidate

Standalone code candidate copied from the existing sushi-fast ODI, shared auth and rehear_ai code. No operational cutover has been performed. Do not point production traffic at this candidate yet.

`main:app` exposes the existing `/odi` and `/auth` routes. Its lifespan initializes the additive ODI schema and recovers interrupted work, but refuses to start if the expected ODI database file is absent. Set `REHEAR_ODI_DB_PATH` to the persistent database file and `REHEAR_DATA_ROOT` to the persistent directory containing `storage/odi`; do not place runtime data inside a Git release. Without these settings the candidate uses source-relative paths for isolated development. Never run interruption recovery concurrently with an active worker. Use a synthetic database for local validation. AI, JWT, email and other configuration is intentionally not copied. See `requirements.txt` and the EVC requirements files for dependencies. Google OAuth is owned by the existing Sushisite authentication service; it is intentionally not copied into this candidate. Other Sushi services are deliberately excluded.

## Question voice configuration

`TYPECAST_API_KEY` enables Typecast synthesis. Set `TYPECAST_VOICE_IDS` to the JSON map below to use the verified public Korean audience voices. An actor-specific entry such as `M02` can override the corresponding Azure voice alias. When a voice or provider is unavailable, question speech falls back to the existing Azure profile.

```json
{
  "ko-KR-InJoonNeural": "tc_69fc0cff784968297fb45daa",
  "ko-KR-BongJinNeural": "tc_6b10f20be4467966f0f4780e",
  "ko-KR-GookMinNeural": "tc_6a6194d59eea84806aea652c",
  "ko-KR-SunHiNeural": "tc_6afe5f98176d7a1ba4cde0d0",
  "ko-KR-SoonBokNeural": "tc_6a4f2130d153a5cac8e19996",
  "ko-KR-YuJinNeural": "tc_6a7446c19f2d7dfed990a900"
}
```

The six profile aliases and the four extra actor codes `M04`, `M05`, `W04`, and `W05` were verified with actual Korean question synthesis on 2026-12-19. The extra aliases reuse the gender defaults. See the [Typecast voice API documentation](https://typecast.ai/docs/api-reference/text-to-speech/text-to-speech).

## Authentication routing candidate

The candidate also contains a local Sign in with Apple authorization flow. Configure `APPLE_CLIENT_ID`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY` (PEM), and `APPLE_REDIRECT_URI` for a public HTTPS `/auth/apple/callback`. The production ingress must route Apple start and callback to the same account service and identity store. Before enabling live Apple sign-in, verify the registered domain, account linking, private-relay email delivery and Apple token revocation on account deletion. See [Sign in with Apple web authorization](https://developer.apple.com/documentation/signinwithapple/incorporating-sign-in-with-apple-into-other-platforms).

`Caddyfile` is a loopback-only example, not an operational ingress configuration: send `/auth` and `/auth/*` unchanged to the existing Sushisite service; route the `/odi/db`, `/odi/files`, `/odi/coaching`, and `/odi/xreal_rehear` API namespaces and descendants unchanged to this backend; route screens such as `/odi` and `/odi/login` and other paths to the frontend. Keep the namespace list aligned with the frontend's `scripts/hosting-proxy.mjs` and backend routes. Configure `LISTEN_PORT`, `LEGACY_AUTH_UPSTREAM`, `REHEAR_BACKEND_UPSTREAM`, and `FRONTEND_UPSTREAM` for an isolated environment; none has an operational default. The real TLS ingress must remain separate and trusted, preserve the original public Host, path and query on both Google start and callback, and keep both requests on the same original auth service/state store. Do not expose the example listener. Do not log authorization queries, authentication headers or session data.

Existing OAuth derives its callback host from the incoming host and allows only configured hosts; registered Google redirect URIs must already match. The legacy service must retain its own auth database and configuration. ODI login/join also validates the existing primary identity and reads the ODI user database: compatible signing configuration and identity mapping, existing ODI data/media, and lifecycle/startup must be confirmed before any cutover, without copying or exposing secrets here. The loopback test uses a simulated legacy server and tests routing and error-return only; it does not prove a real Google exchange, session establishment, cookie attributes, JWT interoperability, frontend login or production ingress behavior.

Keeping Quest's existing URL requires retaining the public host, TLS ingress/reverse-proxy mapping, request paths and methods. Copying code does not change where traffic goes. DB and media paths default to the source tree unless the persistent runtime settings above are provided, so launching from this folder will not automatically use the original data. Startup applies additive schema changes and interruption recovery; the latter must not run concurrently with another worker that is actively handling jobs. Any cutover requires validation of runtime configuration, existing auth/data/storage, CORS, migrations and live compatibility; this candidate has not been deployed.

## Quest compatibility notes

The existing EVC session store is in process memory: restarting or routing an in-progress session to another worker loses access to it. Preserve the existing single-worker/sticky-session behavior until a shared store has been designed and verified. Independent audience reactions are opt-in; keep the existing default rather than forcing them on. For an eventual cutover preserve multipart/JSON/audio formats, EVC session header, request IDs, step guards and client-time behavior, as well as the public host and ingress mapping. The Unity source and actual deployed Quest configuration were not available for this verification.

## Local validation performed

The ingress integration suite `tests/test_ingress_contract.py` runs the actual frontend candidate (Vite), backend candidate (Uvicorn with lifespan disabled), Caddy, and a simulated legacy authentication server on loopback, with an isolated frontend database path and synthetic configuration. Startup is separately covered by `tests/test_startup_recovery.py`, including a real Uvicorn process on an isolated source copy and synthetic SQLite database. It covers `/odi?x=1` screen redirection, simulated Google error return through that screen to HTML, API namespace coverage against the backend OpenAPI paths, and Quest smart-start/read/update routing with missing-input/auth errors. The Google provider and legacy authentication implementation are not exercised. The frontend must have its dependencies installed and must not contain `.env*` files when this suite runs. Run with `TMPDIR` pointing to a scratch directory and `pytest tests/test_ingress_contract.py -q`; no production environment or data should be supplied.

With the original project's Python environment, 91 synthetic EVC and practice-run tests passed, including the Quest smart-start/read/update HTTP test with stubbed providers. The candidate's `/odi` and `/auth` OpenAPI schema was identical to the current source routers (64 paths); a loopback Uvicorn process served `/openapi.json` successfully and was stopped. This does not verify deployed ingress, actual Quest, external AI/STT/TTS, Google login, production auth or storage.

Existing incident tests are not all compatible with the current source: 8 failed and 1 passed on both the source and candidate. They concern a separate, incomplete My Practice incident/scenario workstream; do not assume that feature is ready here. Some tests create a local `odi/db/odi.db`; treat it as test data and keep it out of Git. Fresh dependency installation has not been verified.
