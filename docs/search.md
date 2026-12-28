# Search

There are two ways to search, because they are good at different things.

| | Keyword search | Semantic search |
| --- | --- | --- |
| Address | `GET /documents?q=` | `GET /search/semantic?q=` |
| Finds | The words themselves, or their beginnings | Text with a similar meaning |
| Good for | Numbers, amounts, names | Descriptions: "office furniture" finds a desk |
| Order | Newest document first | Closest document first |
| Answer | Only documents with all the words | Every indexed document gets a place in the order |

Both take the same filters: status, file type, invoice number, supplier, dates and validation status.
The filters are described in [API](api.md).

## How semantic search works

```mermaid
flowchart LR
    Pages[(Text of the pages)] --> Split[Cut into passages]
    Split --> Model[Embedding model]
    Model -->|one vector for each passage| Vectors[(page_passages)]
    Question --> Model2[Same model]
    Model2 -->|vector| Compare[Compare with all passages]
    Vectors --> Compare
    Filters --> Compare
    Compare --> Result[Closest documents, with page and passage]
```

1. Every 15 seconds the scheduler looks for pages that are not indexed and adds a `search_indexing`
   job for their document. Documents from before this feature are found in the same way, so nothing has
   to be uploaded again.
2. The job cuts each page into passages of at most 400 characters, at blank lines where possible, and
   turns each into a vector of 384 numbers.
3. A search turns the question into a vector and compares it with those of all passages that pass the
   filters. A document is as close as its closest passage.

The job runs beside the others. A document does not wait for it, and its status does not change if
indexing fails. After three failed attempts the scheduler tries again an hour later.
`pages_to_index` in `GET /statistics` says how many pages are still waiting.

## Decisions

| Choice | Reason |
| --- | --- |
| A model that runs in our own containers, not Gemini's embeddings | Gemini's free tier was reported to allow 1,000 texts a day, which one long PDF can use up, and every search would count too. The local model has no limit and no text leaves the computer. |
| all-MiniLM-L6-v2 | Small (90 MB) and fast without a graphics card. Licence Apache 2.0. |
| `onnxruntime` and `tokenizers` | They run the model. The usual library, sentence-transformers, would add PyTorch, which is many times larger. |
| `pgvector` (Python) | Lets SQLAlchemy and Alembic handle the vector column. |
| Short passages, not whole pages | See the comparison below. |
| Comparing with every passage, no HNSW index | Exact, also with filters, and fast enough for 100,000 pages. An approximate index can miss documents when filters are used. It can be added in one migration when the collection becomes much larger. |
| No minimum similarity | Good matches scored from 0.15, and unrelated questions up to 0.27. No limit separates them, so the answer shows the score and the passage, and the reader decides. |

## Measurements

Measured on 2026-12-27 on Linux with 4 processor cores, using generated invoices.

| What | Result |
| --- | --- |
| Indexing a PDF with 1,000 pages | 31 seconds |
| Indexing a sheet with 20,000 rows, while other documents were indexed too | 70 seconds |
| Search among 101,000 pages (307,000 passages) | 0.13 to 0.18 seconds |
| First search after a start, which loads the model | 0.3 seconds |
| Space in the database for these 307,000 passages | 285 MB |

Quality was only checked on a small scale: 48 made-up invoices of 12 kinds and 24 questions, repeated
with three sets of invoices. The first result was of the right kind for 23 of 24 questions each time.
With one vector for a whole page it was 20 or 21. Real documents are more varied, so this is an
indication and not part of the [evaluation](evaluation.md).

## Known limits

- The model knows English. Other languages work poorly, and Bengali hardly at all.
- It does not understand amounts, dates or "not". Use the filters for those.
- It looks at the text of the document, so it does not find corrected values. The filters do.
- Rows of a sheet are indexed without the column titles above them.
- Another model needs a migration that empties `page_passages` and `document_pages.indexed_at`, because
  vectors of different models cannot be compared.
