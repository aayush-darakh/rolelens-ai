# RoleLens AI local demo release-readiness record

This record describes the earlier local-demo release checks. See the [v2 deployment and verification notes](DEPLOYMENT.md) for the live application's current security model and release results.

QA took place on 22 November 2026 using Docker Desktop on Windows and Linux amd64 containers. RoleLens AI is a career recommendation demo for a fixed fictional profile. It uses a synthetic job catalog to show search, personalized ranking, preference history, and retrieval evaluation.

**RoleLens AI is ready for a local demo.** The three Compose services are healthy on loopback and the user journeys and recovery checks passed. Public deployment is blocked pending authentication, authorization, least-privilege database access, and image advisory triage.

## Architecture and scope

| Component | Runtime | Role |
| --- | --- | --- |
| Frontend | Next.js 16.4.6 and React 19.3.0 | Dashboard, server-selected demo identity, profile editor and history, Guided Mode, and Insights on `127.0.0.1:3000` |
| Backend | Python 3.13.17 and FastAPI | Profile and job API, lexical and semantic retrieval, hybrid fusion, personalized ranking, and report reads on `127.0.0.1:8000` |
| Database | PostgreSQL 17.12 and pgvector 0.8.7 | Jobs, 384-dimensional embeddings, profiles, preference events, and LangGraph checkpoints on `127.0.0.1:5433` |

Next.js calls `backend:8000` on the Compose network. FastAPI uses `db:5432` and the mounted Compose secret. Named volumes persist the database and the pinned `all-MiniLM-L6-v2` model cache. FastAPI loads the CPU model before serving requests. LangGraph checkpoint storage remains available for the configured local workflow. Guided Mode uses deterministic search and profile services. Paid-provider access and live conversations are unavailable.

The catalog contains 200 synthetic jobs, 180 of them active, and 200 stored embeddings. The stored evaluation has 28 queries, 24 with known relevant jobs, and 316 provisional relevance judgments. Nine of nine benchmark constraint cases passed. The labels require independent human review. The corpus and benchmark support local comparisons and demonstrations of filtering. They provide no evidence of real-user scalability, hiring outcomes, or independently validated relevance.

## Findings and changes

| Priority | Finding | Disposition |
| --- | --- | --- |
| P1 | The fixed-profile demo has no user authentication or authorization. Direct FastAPI profile and job endpoints are local development interfaces. The configured PostgreSQL application role has superuser privileges. | Public release blocker. Keep published ports on loopback and replace the demo trust model and database role before public deployment. |
| P2 | With PostgreSQL stopped, the direct job list, profile read, and profile history returned generic HTTP 500. | FastAPI now returns a sanitized HTTP 503 for operational and interface database errors. Regression tests cover both error types and profile writes. |
| P2 | Profile and recommendation route handlers buffered the entire body before checking its length. | The shared reader enforces byte limits while consuming JSON, cancels oversized streams, and validates UTF-8. Existing field restrictions and client error format are preserved. |
| P2 | Three immediate search submissions could issue three identical requests before React rendered the disabled state. | A synchronous in-flight guard now blocks a second submission until the first settles. The button and live feedback still follow the visible pending state. |
| P2 | Overview and Insights waited for the upstream response before showing navigation or content. A timed-out database check could show `Unknown` without explaining the next action. | Both pages stream their shell and an accessible loading status. Overview explains an inconclusive check when FastAPI is reachable. |
| P3 | The shared skip link target lacked explicit focus support. | The main landmark accepts programmatic focus without adding a tab stop. |
| P3 | Profile-history and search endpoints serve the current local workflow, while the frontend does not use the raw listing or LangGraph chat endpoints. | Keep those API routes for documented local development and future integration. |

## Changed files

- Backend error handling and coverage in `backend/app/main.py` and `backend/tests/test_health.py`.
- Frontend request parsing in `frontend/src/app/api/profile/route.ts`, `frontend/src/app/api/recommendations/route.ts`, `frontend/src/lib/json-body.ts`, and `frontend/tests/json-body.test.mjs`.
- Loading and accessible navigation in `frontend/src/app/page.tsx`, `frontend/src/app/insights/page.tsx`, `frontend/src/components/system-status.tsx`, and `frontend/src/components/dashboard-shell.tsx`.
- Duplicate-submit handling in `frontend/src/components/recommendation-search.tsx`.
- Release record in `docs/RELEASE_READINESS.md`.

## Backend performance

The client measured HTTP round-trip time from the Windows host through the loopback port, reading the complete response body. The CPU model was already loaded. Each endpoint received three warm-up requests, then 24 measured requests in round-robin order with one request in flight and a 150 ms pause between requests. The search calls used the same query and limit of five, with the configured demo profile supplied only to the personalized endpoint. Percentiles use nearest rank.

| Endpoint | Samples | Success / error | p50 (ms) | p95 (ms) | Response bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| API health | 24 | 24 / 0 | 5.52 | 8.24 | 49 |
| Database health | 24 | 24 / 0 | 11.29 | 20.61 | 64 |
| Profile retrieval | 24 | 24 / 0 | 11.11 | 18.52 | 412 |
| Personalized recommendations | 24 | 24 / 0 | 80.70 | 235.18 | 6,809 |
| Semantic retrieval | 24 | 24 / 0 | 49.72 | 126.41 | 1,356 |
| Lexical retrieval | 24 | 24 / 0 | 14.56 | 30.37 | 1,365 |
| Hybrid retrieval | 24 | 24 / 0 | 62.64 | 92.62 | 1,889 |
| Evaluation report | 24 | 24 / 0 | 10.24 | 16.63 | 36,949 |

Personalization includes a profile lookup, mandatory filters, ranking, and explanation assembly. The semantic and hybrid paths run CPU inference, while lexical search uses PostgreSQL text search. These workloads and response sizes differ. The initial timing attempt overlapped with Docker image scans, encountered service timeouts, and was discarded. The paced run had 192 successful samples. These timings describe the local stack and do not establish capacity under concurrent demand.

The application restart took 119.7 seconds from issuing `docker compose restart backend frontend` to the first successful FastAPI health response. The pinned model warmed from the existing cache before Uvicorn served requests. A single pass immediately after readiness measured 98.61 ms for API health, 429.58 ms for database health, 75.71 ms for profile retrieval, 533.46 ms for personalized recommendations, 72.16 ms for semantic retrieval, 34.96 ms for lexical retrieval, 62.89 ms for hybrid retrieval, and 40.30 ms for the report. Each call succeeded. The startup time includes container restart and cached model warmup. Use the warmed samples for percentile estimates.

## Browser performance and accessibility

Headless Chrome visited each route three times at 1440 × 900 with the browser cache disabled. Time to first byte comes from Navigation Timing. Useful content means the page finished loading and the expected content appeared, including profile history and Insights metrics. The harness polled for the marker every 150 ms. Sizes are encoded response body bytes for HTML or the seven Next.js JavaScript assets per route. The table reports medians from a small local sample.

| Route | First byte | Useful content | HTML | JavaScript |
| --- | ---: | ---: | ---: | ---: |
| Overview | 130 ms | 684 ms | 6.8 KiB | 135.5 KiB |
| Recommendations | 28 ms | 391 ms | 4.7 KiB | 138.4 KiB |
| Profile and history | 34 ms | 557 ms | 6.0 KiB | 139.7 KiB |
| Career Assistant | 37 ms | 248 ms | 5.0 KiB | 139.6 KiB |
| Insights | 32 ms | 568 ms | 12.9 KiB | 135.5 KiB |

The first measured Overview visit took 2,323 ms to first byte and 4,113 ms to useful content. The next two reached useful content in 684 ms and 247 ms. One measured recommendation interaction took 248 ms to render five results and one Guided Mode search took 190 ms. Insights had the largest HTML response. It reads and validates the stored benchmark on each visit. Server and client checks verified that opening Insights only reads the artifact. The frontend health probe also checks the backend and database every ten seconds. Its liveness and dependency checks could be separated for a public deployment.

Browser checks at 1440 × 900 and 390 × 844 covered visible keyboard focus, a working skip link, desktop and mobile navigation, named form controls, responsive result cards, profile history, and a focusable horizontal scrolling area for the benchmark table. The inspected pages fit the mobile viewport. The core text, muted text, and accent colors measured 15.89:1, 6.27:1, and 6.16:1 against white. The checks cover selected flows and color pairs.

The browser timings were collected before the final duplicate-submit guard. The final browser regression used the rebuilt image and repeated the submission sequence against the real API.

## Journey verification

| Journey | Result |
| --- | --- |
| A. First visit | Chrome opened the overview and showed real FastAPI and PostgreSQL status. Keyboard navigation moved focus from the skip link to the main landmark. With upstream work delayed, Overview and Insights sent loading feedback before their final error response. |
| B. Candidate discovery | Chrome returned five PostgreSQL-backed synthetic internships for a Python backend query. Order, scores, matched skills, and constraint explanations agreed with the direct API. The page identifies the jobs as synthetic. |
| C. Profile personalization | The disposable profile gained and lost a skill, gained a role, and received a mandatory location. The four history events matched the database values. The new location excluded all jobs and the browser showed the empty result state. An interrupted save kept the draft and created no event. Retrying saved once. Unsupported constraints returned 422 with the saved profile and history intact. |
| D. Guided Career Assistant | Chrome loaded the saved profile, searched for jobs, showed a matching explanation, and opened the shared profile editor. The interface disclosed deterministic Guided Mode and unavailable live AI. |
| E. Evaluation and Insights | The report API matched the stored artifact. The page matched the stored retrieval and constraint figures and showed failure analysis and provisional-label notices. The route reads the precomputed file on demand. |
| F. Persistence | Restarting Next.js and FastAPI preserved the disposable profile, its four preference events, and the stored evaluation report. The regular demo profile was reinstated and the disposable records were removed. SQL fingerprints for the catalog, embeddings, profile, preference history, and LangGraph storage matched the baseline after cleanup. |

Missing and malformed report cases used an isolated pair of Compose containers with a temporary read-only report directory. The backend returned 404 for an absent artifact and 503 for malformed JSON. Insights displayed an empty or error state in each case. The primary artifact remained in place. The isolated attempt that warmed a second CPU model during a frontend build exceeded its test deadline. The report cases passed with an isolated Uvicorn process, and the application restart separately exercised the real model warmup.

When PostgreSQL was stopped, FastAPI stayed live and returned a sanitized HTTP 503 for database health, job listing, profile, and history. Next.js accurately displayed the database problem. After PostgreSQL restarted, the existing FastAPI process reconnected and the profile loaded successfully. Chrome rejected a blank search before sending a network request. On the rebuilt frontend, three immediate submissions generated one request.

With FastAPI stopped, Chrome showed disconnected system status and an Insights error. The frontend remained reachable and returned safe 503 responses for profile and search requests. Restarting FastAPI restored real recommendations, the regular profile, and Insights. Final SQL fingerprints matched the baseline for 200 jobs and embeddings, one regular profile, zero existing preference events, four checkpoints, three checkpoint blobs, seven checkpoint writes, and Alembic `0002`. The original PostgreSQL volume was still mounted. The report's SHA-256 matched on the host and in the backend image.

## Automated checks

- Backend pytest passed all 168 cases. The new database error cases cover operational and interface errors on reads and profile writes. Local and container `pip check` passed. Alembic stayed at `0002` head and reported no schema drift.
- All 14 frontend tests passed, including byte limits, split UTF-8 input, and malformed bodies. TypeScript and ESLint passed. The native Next.js production build passed earlier in QA and the final Docker image passed its standalone production build. Node emitted module-type warnings during standalone test discovery.
- Compose configuration, service health, restart persistence, and recovery checks ran against the loopback stack. Browser checks used Chrome 158.

## Security and image review

The Next.js server chooses the configured demo identity. The checks exercised rejection of user-supplied IDs in queries and JSON, unsupported fields, alternate Host values, foreign origins, null origins, and cross-site browser metadata. FastAPI and Next.js returned no permissive CORS headers in the tested preflights. Validation and outage responses stayed free of client-visible stack traces or connection strings. The evaluation route accepts reads and rejects POST. Untrusted profile text containing angle brackets rendered as text in the profile view.

The published listeners use `127.0.0.1`. The app containers run as non-root users, and PostgreSQL's server process runs as its database user. All three were inspected with privileged mode disabled and no extra capabilities configured. The final credential scan passed on 165 Git-eligible files and 15 built frontend assets. Both environment files remain ignored.

The npm advisory check reported zero findings for both runtime-only and full dependency sets. OSV reported zero matches for the 116 installed backend Python distributions queried. Docker Scout reported 13 high or critical advisory findings in the frontend scan, 50 in the pgvector image, and 15 in the official Python base image. The subsequent frontend rebuild changed application code and reused its base and dependency layers. The full backend image scan was interrupted during indexing, so the backend review covers its Python base and installed Python distributions separately. Review image findings for applicability and patch availability, including distribution packages and components bundled with the runtimes. [Next.js security advisories](https://github.com/vercel/next.js/security)

### Portfolio dependency review

The repository preparation scan reconfirmed 13 high findings in the current frontend image and 50 high or critical findings in the pgvector image. The frontend findings split into seven Debian package results and six results for `brace-expansion` and `undici` bundled with the image's npm installation. The pgvector image had 16 high Debian package results and 34 Go standard-library results, including four critical findings. The Python base image's previously observed 15 high or critical findings and the installed Python package check cover different scopes. A full scan of the assembled backend image is still pending.

Before a public deployment, confirm applicability and fixed versions for each affected OS or bundled component. Evaluate compatible patched base and pgvector tags, upstream security backports, and whether the frontend runtime can omit npm after the standalone build. Rebuild and rescan the final image digests, then rerun the local integration checks. The package-manager and image scans cover different package sets. [Docker Scout scan options](https://docs.docker.com/reference/cli/docker/scout/cves/)

## Container resources

Docker Desktop provided four logical CPUs and a shared 3.784 GiB memory budget. RAM and CPU in the table are a single `docker stats --no-stream` sample after recovery. Docker reports image disk use and compressed content size separately.

| Container | Image disk use | Compressed content | Sampled RAM | Sampled CPU |
| --- | ---: | ---: | ---: | ---: |
| FastAPI | 2.23 GB | 476 MB | 429.4 MiB | 90.92% |
| Next.js | 404 MB | 96.3 MB | 51.61 MiB | 0.00% |
| PostgreSQL and pgvector | 673 MB | 169 MB | 27.81 MiB | 0.55% |

Image sizes remained at the previous milestone's observed levels. The CPU embedding runtime accounts for the backend's larger footprint, and embedding warmup remains the main startup dependency. The CPU percentages reflect the sampling interval and should not be treated as sustained usage.

## Public deployment requirements

Implement user authentication and owner-based authorization for profiles, histories, recommendation requests, and conversations. Define session expiry, secure cookies, CSRF controls, and a strict proxy and host policy. Terminate HTTPS at a controlled proxy. Remove the host database port and isolate the direct API behind authenticated access. Use a least-privilege runtime database role with a separate migration identity, tested backups, and secret rotation. Define request limits and rate limits for work that uses the database or embedding model, and add monitoring, abuse detection, and capacity testing. Review image advisories against the actual production image contents and patch or mitigate applicable findings. Origin and host checks limit browser access in this local demo. They do not establish a user's identity.
