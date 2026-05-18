# MVP Roadmap

## Milestone 0: Project Foundation

- Create repository structure
- Define architecture documents
- Define data schema
- Define OSS directory convention
- Define Codex workflow

## Milestone 1: Ingest Loop

- Create OSS bucket directory convention
- Implement FC OSS ingest function
- Store ingest task records
- Add idempotency by bucket, object key, and etag
- Add task status transitions

## Milestone 2: Document Parsing

- Parse text PDFs
- Extract page numbers
- Extract basic tables
- Store normalized document JSON to OSS `normalized/`
- Mark unsupported files as `NEEDS_REVIEW`

## Milestone 3: Repair-Aware Chunking

- Implement procedure chunking
- Implement spec table chunking
- Implement fault code chunking
- Preserve source page and section title
- Write chunk JSONL to OSS `chunks/`

## Milestone 4: Retrieval

- Generate embeddings
- Store vectors and metadata
- Implement structured filter extraction
- Implement hybrid retrieval
- Return top chunks with scores

## Milestone 5: Web Query MVP

- Build query page
- Show answer
- Show source file and page
- Show retrieved original text
- Add simple filters for brand, year, model, engine

## Milestone 6: Evaluation

- Create 30 standard repair questions
- Label expected source files/pages where possible
- Measure answer accuracy
- Measure citation correctness
- Track failure cases by document type

## MVP Acceptance Criteria

- A PDF uploaded to OSS creates an ingest task automatically
- The parser generates normalized page text
- The chunker generates chunks with page references
- A query can retrieve relevant chunks by brand/year/engine
- The answer cites the source file and page
- At least 20 of 30 evaluation questions return usable answers

