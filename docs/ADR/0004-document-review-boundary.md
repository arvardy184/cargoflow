# ADR 0004 — Versioned document review and transactional draft creation

**Accepted, 2026-11-28**

## Context

A bill contains untrusted data, including container numbers and ETAs. A parser error could reserve an operational container or attach a shipment to the wrong customer. The established shipment service already serializes container assignment, allocates shipment numbers and records events and audits together.

## Decision

Keep PDF decoding, OCR and optional model calls in a Linux FastAPI service. It returns structured candidate fields, page evidence and a raster preview. NestJS owns the original bytes, result, review history, authorized lookup, approval and draft. Operators review their own uploads and administrators can review across operators.

Keep the first release synchronous with a versioned, expiring processing claim. Store at most 2 MiB per original in a separate BLOB table. This lets the API atomically record the upload and its audit, and list document metadata without fetching file content.

Both shipment entry points use the same transactional create operation. The document draft command claims the current approved version and atomically links the new shipment. It requires a matching customer, one selected container and a future ETA. Human approval authorizes this specific workflow. Upload, OCR and field correction alone grant no write authority over shipments.

## Consequences

Concurrent approval and draft tests each produce exactly one success. Injecting failure into the shipment audit rolls back the document version, shipment, event and sequence increment. The bounded single-host model keeps local setup small. A worker pool and object storage become appropriate when concurrent volume or document sizes exceed the measured limits.
