> Актуализация Windows Local, 2026-12-02: SSH/infra/upgrade/ACL/owner-only bootstrap и запуск bot/worker/backend реально выполнены; d392 CI45/45 push runs и102/102 checks PASS. Ниже сохранён подготовительный runbook/исторический срез8c677; его NOT_RUN относится к моменту подготовки. Текущие факты — в [едином отчёте](VDS_QUALIFICATION_REPORT.md). Native LX01–LX12 и multi-user acceptance остаются NOT_RUN/BLOCKED.

# S4 — Public DNS, HTTPS and ordinary-browser qualification — FUNCTIONAL_TEST

[vankhu21 #17 | MASTER #23 | MA-04] — Mini App public qualification — FUNCTIONAL_TEST
[vankhu21 #18 | MASTER #26 | AD-03] — Separate admin origin qualification — FUNCTIONAL_TEST

Status: **PARTIAL_WITH_EXPLICIT_BLOCKER**. Read-only public observations were collected on **2026-12-02, 17:48–17:53 UTC**. The user origin returned a public document and health response through the environment's existing HTTPS proxy. The administrative HTTPS origin returned proxy upstream-connection errors. Strict Chromium navigation failed at certificate validation for both proxied origins; **no application screenshots or responsive PASS are claimed**.

This report belongs to `R1-IMPLEMENTATION-01-VDS-QUALIFICATION`. It does not repeat or reopen accepted API139 correction work, change native authorization, or increase the existing 22/25 code and 10/25 strict isolated criteria.

## Candidate and evidence identity

The repository checkout used for comparison was:

- Candidate HEAD: `c04968956aa3e42665e9ed957be6b53bc53b91ba`.
- Candidate TREE: `71fefacd9bd0f4c47ef1194c0465c69239ee868a`.
- **Actual deployed HEAD/TREE: NOT_ESTABLISHED**. No SSH/runtime inventory was performed by S4. Neither a page title, `Host`, Caddy response header, nor static-file hash establishes deployed Git identity.
- Frozen PR118 files and product `main` were not modified. No VDS, DNS, Caddy, certificate-store, account, or runtime configuration was changed.

Evidence files contain public responses and transport observations only. No private key, bearer, password, raw Telegram proof, production credential, or private roster was supplied or recorded.

## Public observations

The system resolver returned exactly `103.65.231.24` for **both** `flowgen.jcmir.ru` and `admin.flowgen.jcmir.ru`. This is a successful A-address observation from this execution environment, not a global DNS propagation or TTL audit. No resolver override or `--resolve` was used.

The environment has preconfigured HTTP/HTTPS proxies. Direct `--noproxy '*'` probes could not establish HTTP/TLS connections; some individual attempts also timed out during DNS resolution. Direct-path failures therefore cannot establish that the VDS is down. The independent configured-proxy path returned the observations below. All requests were **GET**, without authentication, and TLS verification stayed enabled.

| Public URL | Observed final HTTP status | Evidence / limit |
| --- | --- | --- |
| `https://flowgen.jcmir.ru/` | 200 | `VDS_REAL_HTTP`, proxy-mediated public HTML; `via: 1.1 Caddy` observed |
| `https://flowgen.jcmir.ru/healthz` | 200 | `VDS_REAL_HTTP`, proxy-mediated body `{"status": "ok"}`; no runtime/deployment identity |
| `https://flowgen.jcmir.ru/api/v1/session` | 405 | `VDS_REAL_HTTP`, `Allow: DELETE,POST`; the candidate's unauthenticated GET-session behavior is **not confirmed** |
| `https://admin.flowgen.jcmir.ru/` | 503 from configured proxy | `BLOCKED_PROXY_UPSTREAM_FAILURE`; body says upstream connection failed; no Caddy-origin response demonstrated |
| `https://admin.flowgen.jcmir.ru/healthz` | 503 from configured proxy | Same transport blocker; backend health is unknown |
| `https://admin.flowgen.jcmir.ru/api/v1/session` | 503 from configured proxy | Same transport blocker; no application auth decision observed |
| `http://flowgen.jcmir.ru/` | 308 | Public-network redirect observed to exact `https://flowgen.jcmir.ru/` |
| `http://admin.flowgen.jcmir.ru/` | 308 | Public-network redirect observed to exact `https://admin.flowgen.jcmir.ru/` |

The `200 Connection established` proxy response is **not** counted as the origin HTTP status. The 503 responses do not prove that the application itself emitted 503 or that its authority database is unavailable.

The user-origin public HTML has title `DarkFlow | Gen` and the older catalogue-first layout. Its bytes differ from candidate `miniapp/frontend/index.html`; both SHA-256 values are recorded in [public-static-comparison.json](evidence/public-static-comparison.json). This is a concrete public-artifact mismatch, **not** an attribution to any particular historical deployed SHA.

## TLS and browser limits

Strict curl accepted the configured proxy's leaf certificate using the existing system trust store. The observed leaf subject matched `flowgen.jcmir.ru`; its issuer was **OpenAI, LLC / openai.com**. Consequently this observation establishes the trust result of the **proxy-mediated connection only**. It does **not** establish the VDS's direct public ACME certificate, issuer, chain, expiry, or renewal configuration. Curl's zero `ssl_verify_result` on a failed direct connection is not a successful certificate check.

Headless Chromium used `/usr/bin/chromium`, the same configured proxy, and `ignoreHTTPSErrors:false`. Both real URL navigations failed with `net::ERR_CERT_AUTHORITY_INVALID`. No certificate exception, SPKI exception, injected SDK, fixture response, host rewrite, local replacement HTML, or trust-store modification was used. The browser recorded zero HTTP responses and zero attempted mutations. The browser result is **BLOCKED**, not evidence that the actual VDS certificate is invalid.

| Width, CSS px | User ordinary-browser application UI | Admin ordinary-browser application UI |
| --- | --- | --- |
| 320 | NOT_RUN — strict browser TLS blocked | NOT_RUN — strict browser TLS blocked |
| 360 | NOT_RUN — strict browser TLS blocked | NOT_RUN — strict browser TLS blocked |
| 390 | NOT_RUN — strict browser TLS blocked | NOT_RUN — strict browser TLS blocked |
| 430 | NOT_RUN — strict browser TLS blocked | NOT_RUN — strict browser TLS blocked |
| 1280 desktop | NOT_RUN — strict browser TLS blocked | NOT_RUN — strict browser TLS blocked |

No browser error-page picture is presented as a Mini App screenshot. Visual comparison, focus, safe areas, navigation, loading/empty/error/disabled UI, and responsive acceptance on the public deployment remain **NOT_RUN**. Existing isolated browser screenshots remain their original `LOCAL_FIXTURE`/`LOCAL_HTTP_PG` evidence; they are not relabelled as VDS screenshots.

Private UI, API06/API139 mutations, tester management, protected-owner behavior, expired/revoked sessions, authenticated scope isolation, authority outage, and financial/data preservation on the VDS remain **NOT_RUN** pending deployment/runtime access and separately approved test identities. No synthetic proof was sent to the public VDS. `NATIVE_TELEGRAM` and LX01–LX12 remain **NOT_RUN**.

## Repository configuration review and minimal next steps

Reviewed configuration sources:

- `compose.miniapp.yaml` publishes backend `8091` on `127.0.0.1` only. Preserve this boundary; do not expose PostgreSQL or internal backend ports publicly.
- `deploy/test/op01/Caddyfile.template` is explicitly a **localhost fixture**: loopback bind, `auto_https off`, supplied fixture certificate and Host rewriting to `localhost`. Do not deploy that fixture template as the public Caddy configuration.
- `docs/operations/DEPLOYMENT.md` describes local `127.0.0.1:8091` health checks. A successful public health response does not replace server-side exact artifact, migration, ACL and process checks.

After trusted SSH fingerprint verification and access through the authorized local coordinator, serialize these checks with the single VDS integrator:

1. Read the actual Caddy configuration, listener bindings and logs; determine why the administrative HTTPS path is not reachable through the public proxy. Do not infer the cause from the proxy's generic 503. Preserve unrelated virtual hosts and DNS records.
2. Verify both exact domain names use publicly trusted automatic HTTPS, public ports 80/443, and a **shared** backend/PostgreSQL. Keep canonical `Host` and the browser's original `Origin`; strip untrusted forwarded headers as required by the existing deployment boundary. Never synthesize an admin Origin or use wildcard CORS.
3. Use the existing deployment tooling to deploy and attest the exact candidate SHA/TREE. Confirm both administrative assets and the registered GET-session route from the deployed runtime. The current public user document does not match the candidate file.
4. Re-run strict TLS from a network path that can observe the origin's public chain directly. Then re-run the ordinary unauthenticated browser matrix without certificate exceptions, mock data or Telegram proofs.
5. After agreed test identities are available, perform separately scoped authenticated VDS checks. Prepare native prerequisites only; do not run the native experiment under this authorization.

A minimal public Caddy shape, **recommendation only / not applied**, is two explicit site names pointing to the existing local backend:

```caddyfile
flowgen.jcmir.ru, admin.flowgen.jcmir.ru {
    @public_paths path / /healthz /assets/* /api/v1/*
    handle @public_paths {
        reverse_proxy 127.0.0.1:8091 {
            header_up Host {host}
            header_up -Forwarded
            header_up X-Forwarded-For {remote_host}
            header_up X-Forwarded-Proto https
            header_up X-Forwarded-Host {host}
            header_up -X-Real-IP
        }
    }
    handle {
        respond 404
    }
}
```

The upstream address is a repository example, **not a confirmed VDS binding**; use the actual verified socket/binding and current deployment template. Caddy automatic HTTPS must stay enabled for the public names. The backend remains responsible for exact Host/Origin checks and separate origin-selected user/admin HTML and session scope. This snippet does not grant authority, create a second database, or prove ACME challenge success.

## Reproduction and artifacts

Run from repository root; scripts make only bounded unauthenticated GET requests to the two approved public origins:

```sh
python docs/implementation/r1-implementation-01/vds/evidence/public-probe.py
python docs/implementation/r1-implementation-01/vds/evidence/public-probe.py --direct
node docs/implementation/r1-implementation-01/vds/evidence/public-browser.cjs
```

- [Proxy-path DNS/HTTP observations](evidence/public-observations.json).
- [Direct-path diagnostic observations](evidence/public-direct-observations.json).
- [Strict mediated TLS observation](evidence/public-tls-observation.txt).
- [Actual strict-browser failures](evidence/public-browser-results.json).
- [Static comparison without deployed-SHA inference](evidence/public-static-comparison.json).
- `evidence/public-proxy-*-headers.txt` / `*-body.txt`: actual public responses, including the generic proxy failure bodies. Header text uses normalized LF/trailing whitespace for review; response bodies remain byte-exact.

No server, deployment, migration, DNS or certificate changes were performed by S4. Missing local Windows key access is handled by the coordinator; the key must not be copied into this cloud environment. The independent hosting-console fingerprint check remains a prerequisite before server changes.
