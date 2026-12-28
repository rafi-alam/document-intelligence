# Use of AI in development

The code, design, tests and documents for tasks 1 to 7 were written with Claude (Anthropic), working from
the assignment text and from instructions given by the developer. The author should review them
before submission.

## AI in the application

The application sends the text of documents to a language model, by default Google Gemini, to find
invoice data. The prompts are in
[`backend/app/extraction/prompts.py`](../backend/app/extraction/prompts.py):

- **Invoices:** finds the fields and line items in text.
- **Spreadsheets:** names the columns of a sheet that lists invoices.

Each run records the model and the version of the prompts, and keeps every answer. How answers are
checked is described in [extraction](extraction.md). The [validation](validation.md) of invoices uses
fixed rules and no AI.

Semantic search uses a second model, all-MiniLM-L6-v2, which runs inside the application's own
containers and has no prompts. See [search](search.md).

The documents of the [evaluation](evaluation.md) and their labels were also made with Claude. All names
and numbers in them are invented.
