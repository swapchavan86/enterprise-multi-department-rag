# ADR 0001: Use Azure AI Search for Enterprise Multi-Department Retrieval

## Status

Proposed. The implementation is present in the repository, but no separate architectural acceptance record was found. Inferred, confirm with author.

## Context

The platform retrieves document chunks for IT, Health, HR and Finance departments. Retrieval must preserve department scope, chunk metadata, document versions and source references for grounded answers. The cloud backend is Azure AI Search; local development uses a deliberately smaller SQLite stand-in.

The current index schema is created in `backend/azure_search.py` and includes content, vectors, department, source filename, page number, chunk strategy, content hash, document version and active-state fields. `backend/rag_engine.py` builds department filters, creates vector queries over `content_vector`, sends text and vector inputs together, requests semantic query mode, and selects source metadata used by citation validation. `backend/search_client.py` centralizes the cloud and local client choice.

## Decision

Use Azure AI Search as the cloud retrieval and indexing service. The application creates or updates the configured index at API startup and uses `SearchClient` for document upload, merge, deletion and search operations. Retrieval combines lexical text input with vector similarity and requests the configured semantic configuration; this is the implemented hybrid retrieval path, not a claim about every Azure AI Search feature.

Department filtering is built before a Search request and is applied to indexed metadata. Retrieved chunks carry `source_file`, `page_number`, `document_version` and related fields into the grounding payload. `backend/rag_safety.py` validates that generated answer citations refer to supplied evidence.

Local mode remains a separate `LocalSearchClient` implementation backed by SQLite. It supports the test and Docker Compose workflow but does not claim Azure Search BM25, HNSW or semantic-reranker equivalence.

## Alternatives

### PostgreSQL with pgvector

Would combine relational metadata and vector storage. It could simplify joins and ownership queries but would require implementing the current hybrid retrieval, semantic ranking, filtering and index lifecycle behavior. The team would also own more scaling and index-maintenance decisions.

### Azure Cosmos DB vector search

Would align with the Azure platform and a document-oriented model. Partitioning and vector capabilities could be useful, but the current schema, hybrid retrieval behavior and operational model would need to be redesigned.

### Other managed vector databases

Could offer specialized vector scaling or hybrid search, but would add another service boundary, identity integration, data-plane governance model and operational dependency.

## Consequences

- The platform gains managed indexing, vector retrieval and Azure-native identity integration.
- Index schema changes must be coordinated with chunking, ingestion and citation metadata.
- Search service capacity and query volume become cost and scaling factors.
- Department filters remain a security-sensitive part of every retrieval path; hiding UI controls is not sufficient.
- Cloud operation depends on Azure AI Search availability and correct Search RBAC.
- Local retrieval is useful for development but is not a performance or relevance substitute for the hosted service.
- The current Terraform and ARM configurations provision a Basic Search service with one replica and one partition; they do not provision the application index contents.

## Revisit Triggers

- Search cost becomes disproportionate to workload.
- Query latency or index size requires a different capacity model.
- Retrieval needs move beyond the current text/vector/semantic combination.
- Department isolation or compliance requirements require index-per-department or a different authorization model.
- Another enterprise data platform becomes the primary retrieval platform.
