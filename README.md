# Enterprise Multi-Department RAG Platform

An enterprise-style Retrieval-Augmented Generation (RAG) application for searching IT, Health, HR and Finance documents. Microsoft Entra ID roles control which departments each signed-in user can upload to, browse and query. Answers include page-level citations so users can check the source material.

**Technology stack:** FastAPI, Streamlit, Microsoft Entra ID / MSAL, Azure Blob Storage, Azure Queue Storage, Azure AI Search, Azure AI Document Intelligence, Anthropic Claude, Google Gemini, Docker Compose, Terraform and Azure Resource Manager (ARM).

## Application walkthrough

### Demo video

https://github.com/user-attachments/assets/d1e105ad-4d42-462c-9d01-8f9bb0008bcb

### Sign-in and role-aware home

The Streamlit app signs users in with Microsoft Entra ID using the MSAL authorization-code flow and PKCE. The API validates the access token and returns the user's roles and allowed department scope.

![Microsoft Entra sign-in](assets/rbac-signin-screen.png)

![Application home dashboard](assets/Landing%20page.png)

### Document ingestion

Administrators and department members can upload multiple PDF, DOCX, TXT and supported image files. Administrators can select the target department. Department users can upload only to their assigned department or departments. The upload flow supports recursive, fixed-size and heading-based chunking, and shows the job result after queue processing.

![Document ingestion interface](assets/document-ingestion.png)

The cloud ingestion pipeline validates each upload and can scan it for malware. It extracts text and layout using the configured native, Document Intelligence or vision fallback provider. It then creates chunks and embeddings and indexes them in Azure AI Search. When queue processing is enabled, a worker processes the jobs and makes their status available to the UI.

![Documents stored in Azure Blob Storage](assets/DocumentsInBlobStorageforAI.png)

Uploading the same content again does not create a duplicate active document. When a file changes but keeps the same department and filename, the previous Blob is moved to the configured archive tier before the new version becomes active. Promotion records and reconciliation help recover from interrupted updates.

### Knowledge Base

The Knowledge Base shows active indexed documents that the signed-in user is allowed to see. It includes the department, upload time, file size, chunk count, status and document version. Users with the general employee role cannot access the document catalogue.

![Knowledge Base](assets/knowledge-base.png)

### Enterprise Chat and source evidence

The chat page uses the department access defined by the user's Entra role. Administrators can choose a department scope. Department users can query only their assigned departments, while general employees can query across the configured departments. The page shows routing details and the source chunks used to prepare each answer.

![Enterprise chat with source evidence](assets/chatinterface.png)

## Architecture

```mermaid
flowchart LR
    USER[User] --> UI[Streamlit + MSAL]
    ENTRA[Microsoft Entra ID] --> UI
    UI -->|Bearer access token| API[FastAPI: token validation, RBAC and quotas]
    API -->|Upload and job status| BLOB[(Azure Blob Storage)]
    API --> QUEUE[(Azure Queue Storage)]
    QUEUE --> WORKER[Ingestion worker]
    WORKER --> EXTRACT[Native / Document Intelligence / vision fallback]
    EXTRACT --> CHUNK[Chunking and Gemini embeddings]
    CHUNK --> SEARCH[(Azure AI Search)]
    UI -->|Question and allowed scope| API
    API --> ROUTER[Department query routing]
    ROUTER --> SEARCH
    SEARCH -->|Hybrid retrieval and semantic ranking| CLAUDE[Claude grounded response]
    CLAUDE --> VALIDATE[Citation validation]
    VALIDATE --> API
    API --> AUDIT[(Audit and usage ledger)]
```

## Azure infrastructure

The repository includes two ways to deploy the Azure resources: Terraform and ARM. Both templates cover the application infrastructure, including Blob and Queue Storage, Azure AI Search, Document Intelligence, Key Vault, Log Analytics, Application Insights, a user-assigned managed identity and related data-plane role assignments. Terraform also creates the Entra app registrations, delegated API scope, application roles and default security groups. Entra provisioning through ARM is optional and requires an identity with the Microsoft Graph permissions listed in the setup guide.

The Search service is provisioned by IaC; the application creates or updates the RAG index schema during API startup.

![Azure resource group](assets/AzureAllREsources.png)

![Azure AI Search service](assets/AzureAISearch.png)

![Azure AI Search index and indexed chunk metadata](assets/AzureSearchIndex.png)

Deployment guides:
- [Infrastructure overview and deployment choices](docs/INFRASTRUCTURE_AS_CODE.md)
- [Terraform deployment guide](infra/terraform/README.md)
- [ARM deployment guide](infra/arm/README.md)
- [Microsoft Entra ID setup and role assignments](docs/ENTRA_ID_SETUP.md)

The project includes a cleanup script for its dedicated resource group. The script checks the project ownership tags, lists the resources it plans to delete and asks for a typed confirmation. It does not remove Entra app registrations, service principals or groups at the tenant level. Read the infrastructure guides before using it.

## Access control

| Entra application role | Document upload | Knowledge Base | Chat scope |
|---|---|---|---|
| `rag.admin` | All configured departments | All departments | Any configured department / All |
| `rag.department.it` | IT only | IT only | IT only |
| `rag.department.health` | Health only | Health only | Health only |
| `rag.department.hr` | HR only | HR only | HR only |
| `rag.department.finance` | Finance only | Finance only | Finance only |
| `rag.employee` | Not permitted | Not permitted | All configured departments |

Authorization is enforced by the API and retrieval query; hiding a page or department selector in the UI is not treated as a security boundary. The API validates token signature, issuer, audience, expiry and the delegated `access_as_user` scope before applying the role-based rules.

## Run locally

The local Docker Compose profile uses Azurite for Blob and Queue Storage, SQLite as a local search stand-in and deterministic model stand-ins. It is useful for trying the application and ingestion flow. The local answer stand-in returns a matching sentence and is **not an LLM**. Do not use local results to judge the hosted models or Azure AI Search.

Prerequisites: Docker with Compose v2.

```bash
docker compose up --build -d
```

Open [http://localhost:8501](http://localhost:8501). The API health endpoints are available at [http://localhost:8000/health/live](http://localhost:8000/health/live) and [http://localhost:8000/health/ready](http://localhost:8000/health/ready).

Optional Compose profiles:
- `scan` starts the ClamAV service.
- `mail` starts Mailpit for testing email notifications.

To stop the local stack:

```bash
docker compose down
```

To remove local emulator and application data volumes as well:

```bash
docker compose down -v
```

## Run with Azure and hosted models

Use a dedicated non-production subscription and resource group. Follow the [Terraform or ARM deployment guide](docs/INFRASTRUCTURE_AS_CODE.md) and complete the [Entra ID setup](docs/ENTRA_ID_SETUP.md). Then configure the application environment.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Add the required Entra settings, Azure Storage and Search endpoints and credentials, and model provider API keys to the ignored `.env` file. Do not commit secrets, Terraform state, plan files or local variable files.

Start the API, worker (when queue ingestion is enabled), and Streamlit UI in separate terminals:

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
python -m backend.ingestion.worker
streamlit run frontend/app.py --server.port 8501
```

For a checklist covering upload types, queue processing, document version updates, RBAC and live retrieval, see [Cloud Integration Testing](docs/LOCAL_TESTING.md).

## API surface

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health/live` | Liveness probe |
| GET | `/health/ready` | Readiness probe |
| GET | `/api/me` | Effective identity, roles and departments |
| POST | `/api/ingest` | Single-document upload |
| POST | `/api/ingest/bulk` | Bulk document upload |
| GET | `/api/ingest/status/{job_id}` | Individual ingestion job status |
| GET | `/api/ingest/status/bulk` | Bulk ingestion job statuses |
| GET | `/api/documents` | Active document catalogue |
| POST | `/api/chat` | Department-scoped RAG query |

Interactive OpenAPI documentation is served at `/docs` when the API is running. All `/api/*` routes require a bearer access token.

## Evaluation

[`evals/questions.json`](evals/questions.json) contains 40 evaluation cases over the sample documents: 34 answerable queries with expected retrieval phrases and 6 queries that should be refused.

```bash
python -m evals.run_eval
python -m evals.run_eval --live
```

The offline run compares recursive, fixed-size and heading-based chunking against local stand-ins. The existing lexical baseline is a local reference point only; it is **not** a measurement of Azure AI Search, Gemini or Claude.

| Chunking | Recall@6 | MRR | Answer rate | Correct refusals |
|---|---:|---:|---:|---:|
| recursive | 0.912 | 0.700 | 0.912 | 6/6 |
| fixed | 0.882 | 0.704 | 0.882 | 6/6 |
| heading | 0.941 | 0.735 | 0.912 | 6/6 |

Answer rate indicates that an answer was returned, not that it was correct. The live runner can report hosted-provider groundedness when run against a configured Azure AI Search index and hosted models. Hosted evaluation results should only be reported after executing that run.

## Operations and security controls

- Per-user API quotas and a per-IP flood guard.
- Append-only audit and usage ledger with request metadata, model token usage and latency.
- OpenTelemetry tracing for model and search operations.
- Request IDs, liveness/readiness probes and optional email notifications.
- Upload validation, optional malware scanning, queue retries, leases, dead-letter handling and promotion reconciliation.
- Citation validation ensures claim lines carry citations to retrieved chunks; it verifies citation form and origin, not the semantic support of every claim.

## Tests and CI

```bash
python -m compileall -q backend tests
python -m pytest --cov=backend --cov-report=term-missing -q
ruff check backend tests --select E4,E7,E9
bandit -r backend -ll
```

The CI workflow also runs dependency and security checks and validates Terraform and ARM configuration. Unit tests do not need a live Azure environment or hosted model calls. A passing CI run does not confirm that the application has been deployed or tested end to end in an Azure tenant.

## Known limitations and deployment considerations

- This repository is a portfolio implementation, not a certified production landing zone.
- Public network access is enabled by default for the disposable developer environment. Private endpoints, VNet integration, private DNS and network isolation require a separate deployment profile.
- The current application uses key-based Storage and Search integration. The user-assigned managed identity and related RBAC are provisioned as infrastructure, but local workstation processes do not automatically use that identity; managed-identity-only application access is not yet implemented.
- Terraform sensitive outputs still reside in Terraform state. Secure and encrypt state, and do not commit state, plan files, `dev.tfvars` or secrets.
- Gemini and Anthropic projects and API keys are external provider configuration and are not provisioned by Azure IaC.
- The application does not currently implement conversation memory or response streaming, administrator document deletion, daily model-budget enforcement or immutable audit retention.
- CI does not run live Azure deployment, hosted model evaluation or browser-based tenant E2E tests.

## Screenshots and demo assets

The screenshots in `assets/` are referenced directly from this README. When replacing a screenshot, keep its filename or update the matching Markdown image link in the same commit. Use clear names in lowercase kebab-case for new files. Store the application walkthrough video in `assets/demo/application-demo.mp4`. Avoid committing large raw recordings; compress the video before adding it to the repository. Check every image and video link in the rendered GitHub README after an asset update.

## Further documentation

[Threat model](docs/THREAT_MODEL.md) · [Dependency security](docs/DEPENDENCY_SECURITY.md) · [Branch protection](docs/MAIN_BRANCH_PROTECTION.md) · [Engineering decision records](docs/engineering-decisions)
