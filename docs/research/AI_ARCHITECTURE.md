# Document processing architecture

```mermaid
sequenceDiagram
  actor Operator
  participant Web as Next.js
  participant API as NestJS
  participant DB as MySQL
  participant AI as FastAPI
  Operator->>Web: Upload bill
  Web->>API: Authenticated multipart upload
  API->>DB: Store document, private bytes and audit
  Web->>API: Process current version
  API->>DB: Claim PROCESSING version
  API->>AI: Bearer-authenticated bytes and MIME
  AI->>AI: Decode pages, OCR scans, extract fields and evidence
  AI-->>API: Strict result and raster preview
  API->>DB: Commit extraction and require review
  Operator->>Web: Correct and approve
  Web->>API: Versioned review and approval
  Web->>API: Explicit draft selections
  API->>DB: Claim document, create shipment, event, audit and link in one transaction
```

## Parsing and isolation

FastAPI accepts raw PDF, PNG or JPEG bytes on its internal endpoint. NestJS checks multipart length, MIME and magic bytes before storing the upload. FastAPI repeats checks on the byte stream, then checks decoded pages and image dimensions. PDFs with embedded text use PyMuPDF. Image-only pages and image files use English Tesseract with page segmentation mode 6, grayscale conversion and autocontrast. Each nonempty normalized line carries its page number and extraction method. A raster JPEG of the first page supports browser preview. An authenticated attachment download supplies the complete original.

Limits are 2 MiB, five PDF pages, 8 million pixels per raster, 8,000 pixels per side, 600 normalized lines and 48,000 characters. Two parser slots per API process bound concurrency. The Linux child has a 900 MiB virtual-address limit and 22 CPU seconds. Each OCR call has an eight-second deadline. FastAPI allows ten seconds to receive the upload and 35 seconds for the child. NestJS sets a 45-second service deadline and a 2 MB response limit. Busy, malformed and timed-out requests produce a failed document that an operator can retry. Child processes receive an allowlist of environment variables. Run the AI service separately with its own OS privileges and no database credentials.

## Providers and evidence

The default label parser handles deterministic field normalization. The optional Chat Completions adapter takes an explicitly configured HTTPS endpoint, model and key. Its system instruction treats the document as data. It requests JSON, validates with strict Pydantic models and permits one retry for a timeout or malformed result. The application accepts model values only when they occur on lines bearing the appropriate label. External calls contain text lines and schema instructions. The application never supplies files, database records, credentials for operational systems or callable tools to a model. Check the provider's retention terms before using external processing. The offline mock returns an explicitly identified empty extraction.

The original result and line evidence are immutable after success. Editable fields occupy a separate document column. NestJS exposes field findings, matching registered customers, container availability and discrepancies against an existing active shipment on the same container. Source text, OCR line confidence and deterministic validation have separate representations. Model uncertainty remains unknown. Every successful result enters review.

## Workflow and recovery

Uploads start at `UPLOADED`. A versioned claim moves the record to `PROCESSING`. The HTTP call runs outside the database transaction. Success moves it to `REVIEW_REQUIRED`; failure moves it to `FAILED`. Failed jobs and claims older than 60 seconds can be retried. Completion checks the claim version so a late worker cannot overwrite a newer result. Edits and decisions use the version displayed to the operator. Each successful mutation increments it and appends an audit record. A competing edit or decision receives HTTP 409.

Valid required fields enable an explicit approval. A reviewer may reject an incomplete bill. Approval and rejection are terminal extraction decisions. A document can be approved while its parties or equipment are absent from the registry. A draft requires explicitly selecting a matching registered shipper or consignee, a matching available container and a future ETA. When the bill omits the ETA, the operator supplies it for the shipment. An existing ETA must be honored. A single approved document can produce one draft using one selected container. Remaining containers on a multi-container bill require a separate operational workflow.

Private BLOB storage makes receipt and audit atomic. The unique content digest prevents duplicate bytes and the normalized-by-collation approved number prevents approval of duplicate bill numbers. The human-readable bill number is assumed unique across this demo. A multi-issuer deployment would need issuer-specific uniqueness and access policies. For larger workloads move originals to immutable object storage and dispatch processing via a transactionally written job/outbox. Preserve the versioned claim, deadline and idempotent completion contract.
