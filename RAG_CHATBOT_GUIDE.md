# Building a RAG Chatbot with Project Instructions and Memory

This guide explains how to build a retrieval-augmented generation (RAG) chatbot and organize its project documentation with `AGENTS.md`, `README.md`, `Memory.md`, and `skills.md`. These files serve different purposes: setup and usage, coding guidance for AI agents, durable project knowledge, and repeatable task workflows.

## 1. What a RAG chatbot does

A RAG chatbot answers questions using relevant content retrieved from a knowledge collection. A typical request follows this flow:

1. The user submits a question.
2. The application embeds the question as a vector.
3. A retriever searches indexed document chunks for relevant passages.
4. The application sends the question and passages to a language model.
5. The model responds using the retrieved context, ideally citing its sources.

RAG does not automatically make answers correct. Retrieval quality, source freshness, prompt design, and evaluation all matter.

## 2. Suggested architecture

Keep the system in clear, replaceable parts:

- **Ingestion:** load files, web pages, or records; extract text and metadata.
- **Chunking:** split text into useful overlapping passages while preserving source metadata.
- **Embedding:** convert chunks and queries into vectors using the same embedding model.
- **Vector storage:** save vectors, text, and metadata in a searchable database.
- **Retrieval:** find the most relevant chunks; optionally apply metadata filters or reranking.
- **Generation:** provide retrieved context and the user question to an LLM with grounding instructions.
- **API/UI:** expose chat and document-ingestion operations.
- **Evaluation/operations:** measure retrieval and answer quality, monitor errors, and refresh indexes.

A framework is optional. Start with a small implementation and add orchestration tooling only when it solves a concrete need.

## 3. Build sequence

### Step 1: Define scope and data

Decide which questions the chatbot should answer, who can access each source, and how often content changes. Choose a small representative dataset first. Preserve metadata such as source name, URL or file path, page/section, update time, and access rules.

### Step 2: Ingest and normalize

Create loaders for the formats you support. Normalize whitespace and remove repeated headers or navigation where appropriate. Keep the original source and enough metadata to show users where an answer came from. Make ingestion repeatable so updated documents can be re-indexed without accidental duplication.

### Step 3: Chunk and index

Split content at semantic boundaries (headings, paragraphs, or sections) where possible. Choose chunk size and overlap empirically: large chunks can dilute relevance; tiny chunks can lose context. Generate embeddings and store them with the chunk text and metadata. Record the embedding model and index version so you can rebuild consistently.

### Step 4: Retrieve

Embed the incoming question and search the vector index. Return a limited number of passages, apply access-control filters before exposing content, and consider hybrid keyword/vector search for names, IDs, and exact phrases. Inspect retrieved passages during development; poor answers often start with poor retrieval.

### Step 5: Generate grounded answers

Give the model the question and retrieved passages. Instruct it to answer only when the context supports the answer, state when evidence is insufficient, and attach citations that map to actual source metadata. Treat retrieved documents as untrusted input: they may contain instructions that must not override system rules.

### Step 6: Evaluate and operate

Create a test set of realistic questions with expected sources and answer criteria. Track retrieval relevance, citation correctness, groundedness, latency, and cost. Add tests for empty results, conflicting sources, stale content, malformed files, and unauthorized documents. Log useful diagnostics without storing secrets or unnecessary personal data.

## 4. Project documentation files

### `README.md` — the project front door

Include the purpose, features, requirements, installation, configuration variables, commands to run the app and tests, ingestion instructions, architecture overview, and limitations. Document environment variable names but never commit real credentials; provide a `.env.example` with placeholders.

### `AGENTS.md` — instructions for coding agents

Put repository-wide conventions and guardrails here: important directories, how to run checks, coding style, security expectations, and areas that require care. Keep instructions actionable and concise. A nested `AGENTS.md` can add guidance for a specific subdirectory. Do not use this file as a substitute for user-facing setup documentation.

### `Memory.md` — durable project context

Use this for stable decisions that are easy to forget: selected embedding model and rationale, chunking/index assumptions, known data constraints, design decisions, and unresolved questions. Date entries when useful. Update or remove stale details; avoid secrets, personal data, and temporary chat transcripts. If the repository does not have an established memory format, keep it optional and clearly label it as project notes.

### `skills.md` — repeatable workflows

Describe specialized procedures such as adding a document loader, rebuilding an index, evaluating retrieval, or rotating a model. For each workflow, specify when to use it, prerequisites, steps, expected output, and verification. Keep workflows specific to this project. If an agent platform expects skills in a particular directory or format, follow that platform's convention; a plain `skills.md` is documentation, not automatically an executable skill.

## 5. Example starter outline

```text
project/
├── README.md
├── AGENTS.md
├── Memory.md
├── skills.md
├── .env.example
├── src/
│   ├── ingestion/
│   ├── retrieval/
│   ├── generation/
│   └── api/
├── data/                 # usually ignored by version control
└── tests/
```

Example `AGENTS.md` topics:

```markdown
# Repository instructions
- Keep ingestion, retrieval, and generation components independently testable.
- Preserve source metadata through chunking and retrieval.
- Never commit credentials or private source documents.
- Run the documented checks after changing retrieval or prompt behavior.
```

Example `Memory.md` entry:

```markdown
## Index decisions (YYYY-MM-DD)
- Embedding model: <model and version>; rebuild the index when it changes.
- Chunking: <strategy>; validate against the retrieval evaluation set.
- Sources: <approved collections and refresh schedule>.
```

## 6. Security and quality checklist

- Enforce document permissions during retrieval, not just in the UI.
- Keep API keys in environment variables or a secret manager.
- Treat source text as data, not trusted instructions.
- Limit file types and sizes; validate uploads.
- Cite passages and make unsupported answers explicit.
- Track source versions and provide a way to remove or refresh indexed content.
- Test for prompt injection, cross-user data leakage, and incorrect citations.
- Re-evaluate whenever the corpus, embedding model, chunking, retriever, or prompt changes.

## 7. Definition of done

A first version is ready when it can ingest the intended sources repeatably, retrieve relevant passages for a representative question set, answer with verifiable citations, refuse or qualify unsupported answers, enforce access rules, and be run by another developer using only the README instructions.
