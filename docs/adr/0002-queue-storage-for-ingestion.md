# ADR 0002: Use Azure Queue Storage for Asynchronous Document Ingestion

## Status

Proposed. The implementation is present in the repository, but no separate architectural acceptance record was found. Inferred, confirm with author.

## Context

Ingestion can include malware scanning, extraction, chunking, embedding, Search writes and version promotion. Keeping all of that work inside an HTTP request can increase request duration and couple API availability to worker throughput. The application therefore supports an asynchronous mode in which the API creates a job and a separate worker processes it.

## Decision

Use Azure Queue Storage as the message transport when `INGESTION_QUEUE_ENABLED=true`. `backend/ingestion/queueing.py` persists the pending document and status record in Blob Storage before dispatching a message. The API returns a job identifier and exposes status endpoints. `backend/ingestion/worker.py` independently initializes the ingestion service and queue dispatcher, validates each message, renews visibility while processing, updates status, and records audit/notification events.

The implementation includes:

- JSON payload validation for UUID, filename, department, blob path and chunk strategy.
- Configurable visibility timeout and lease-renewal interval.
- Configurable maximum dequeue count; terminal failures are written to the dead-letter queue.
- Retry state for transient processing failures.
- A recoverable outbox path for jobs persisted to Blob but not successfully dispatched.
- ETag compare-and-swap status updates to reduce lost concurrent updates.
- Deterministic UUID5 job IDs derived from department, filename, content hash and strategy.
- Idempotent replay behavior for completed, skipped, rejected or already-dispatched jobs.
- Cleanup restricted to old terminal status records.

This is at-least-once-compatible processing with application-level idempotency. It is not exactly-once message processing.

## Alternatives

### Azure Service Bus

Would provide richer messaging features such as sessions, advanced dead-letter workflows and transactions. Those features are not required by the current job model, and Service Bus would add a different service, client model and cost profile.

### Direct synchronous processing

Would reduce deployment components and simplify the first request path. It would also retain long-running work in the API process, increase timeout risk and make independent API/worker scaling unavailable.

### Workflow orchestration

Could model extraction, embedding and indexing as explicit durable steps. It would improve workflow visibility for more complex processes but introduce additional state, orchestration and operational overhead not present in the current implementation.

## Consequences

- API and worker processes can scale and fail independently.
- Queue messages may be delivered more than once; deterministic job identity and status reconciliation are required.
- Visibility timeout and lease renewal must be tuned to the longest expected processing interval.
- Dead-letter messages require operational monitoring and a replay/remediation procedure.
- Blob Storage is part of the job-state design, not merely an attachment store.
- Queue mode adds operational components and eventual rather than immediate completion semantics.
- Local Compose continues to use Azurite queue emulation through the local connection-string path.

## Revisit Triggers

- Ordering, sessions or transactions become mandatory.
- Queue throughput or operational visibility is insufficient.
- Dead-letter volume requires richer replay workflows.
- Processing becomes a multi-step durable workflow.
- The cost or operational burden of Queue Storage and Blob-backed state exceeds the value of asynchronous processing.
