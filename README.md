# InsightsLM

A privacy-first, multimodal knowledge assistant built entirely on Google Cloud. Upload documents, YouTube videos, audio files, or web pages — then chat with your sources using grounded, cited answers, and generate AI-narrated podcast summaries.

**Live:** https://insightslm-frontend-qvnf6p4m4a-uc.a.run.app

---

## What it does

- **Ingest anything** — PDFs, DOCX, plain text, YouTube transcripts, audio recordings, and web pages
- **True semantic RAG** — queries hit Vertex AI Vector Search (STREAM_UPDATE index) for sub-second nearest-neighbor retrieval across your documents
- **Grounded, cited answers** — every factual claim is traced back to the exact source chunk, displayed as inline numbered citations
- **Citation verification** — each citation is independently scored for groundedness against the retrieved chunk text
- **AI podcast generation** — Gemini writes a two-host conversational script (Alex & Sam); Google Cloud TTS renders it to MP3 with Journey voices; audio is persisted in GCS and streamed via an authenticated proxy
- **Per-user isolation** — all data (chunks, sources, messages, podcasts) is scoped to the Firebase Auth UID; Vector Search namespace filters enforce session isolation at ANN query time
- **Privacy by design** — no third-party APIs; all processing stays within your GCP project; `DISABLE_PROMPT_LOGGING=true` prevents Gemini from logging prompts

---

## Architecture

```
Browser (React + Vite)
    │  Firebase Auth (Google sign-in)
    │  Bearer token on every request
    ▼
Cloud Run — FastAPI backend
    ├── /api/sources/upload      → GCS upload → BackgroundTask pipeline
    ├── /api/sources/youtube     → YouTube Transcript API → BackgroundTask
    ├── /api/sources/webpage     → BeautifulSoup scraper → BackgroundTask
    ├── /api/chat                → RAG retrieval → Gemini 2.5 Flash → citation verify
    ├── /api/podcast/generate    → Gemini script → Cloud TTS → GCS
    └── /api/podcast/{id}/audio  → GCS streaming proxy (auth required)
    │
    ├── Vertex AI Vector Search  (STREAM_UPDATE, 768-dim, session-namespaced)
    ├── Vertex AI Embeddings     (text-multilingual-embedding-002)
    ├── Vertex AI Gemini 2.5 Flash
    ├── Google Cloud Firestore   (chunks, sources, messages, podcasts)
    ├── Google Cloud Storage     (raw files + podcast MP3s)
    ├── Google Cloud TTS         (Journey voices, 24 kHz MP3)
    └── Firebase Admin SDK       (ID token verification)

Cloud Run — nginx frontend
    └── Static SPA (React, Zustand, React Markdown)
        VITE_API_BASE_URL baked in at Cloud Build time
```

---

## Document ingestion pipeline

```
Upload (PDF / DOCX / TXT / Audio / YouTube / Web)
    │
    ▼ (BackgroundTask — returns 202 immediately, client polls every 5s)
    │
    ├── PDF   → pypdf local extraction → Gemini OCR fallback (scanned docs)
    ├── DOCX  → python-docx paragraph + table extraction
    ├── TXT   → direct read from GCS
    ├── Audio → Cloud Speech-to-Text (chunked)
    ├── YouTube → youtube-transcript-api
    └── Web   → requests + BeautifulSoup
    │
    ▼
Recursive text splitter (800 char chunks, 150 char overlap, 6 separator tiers)
    │
    ▼
Vertex AI Embeddings — text-multilingual-embedding-002 (768 dim)
    Batched 50 texts/call  ← stays under 20k token API limit
    Exponential backoff retry (5 attempts, 1s → 16s)
    │
    ├── Firestore (insightslm_chunks) — chunk text + metadata
    └── Vertex AI Vector Search — upsert_datapoints()
            restricts: session_id, source_id (per-user isolation)
            batched ≤ 500 datapoints/call  ← GCP API limit
```

---

## RAG query pipeline

```
User question
    │
    ▼
embed_query()  task_type=RETRIEVAL_QUERY
    │
    ▼
Vector Search find_neighbors()
    filter: namespace=session_id
    top_k = 8
    │  fallback: Firestore lexical TF-style term scoring
    ▼
Firestore chunk metadata fetch by chunk_id
    │
    ▼
Gemini 2.5 Flash — grounded generation
    prompt: QA_INSTRUCTION + [SOURCE_N] labeled context + user question
    temperature: 0.2
    │
    ▼
Per-sentence citation verifier — groundedness scoring
    │
    ▼
{ answer, citations[], grounded }
```

---

## Podcast pipeline

```
Firestore session chunks (up to 40)
    │
    ▼
Gemini 2.5 Flash — two-host script writer
    Format: "ALEX: ... \n SAM: ..." (~900-1200 words)
    No citation markers in spoken dialogue (enforced in prompt)
    │
    ▼
parse_script_turns() — regex speaker detection
_clean_line()        — strips residual [SOURCE_N] / [N] / (Source N)
    │
    ▼
Cloud TTS per turn (24 kHz MP3)
    ALEX → en-US-Journey-D
    SAM  → en-US-Journey-F
    │
    ▼
Concatenated MP3 → GCS: podcasts/{session_id}/{podcast_id}.mp3
Firestore (insightslm_podcasts) — audio_gcs_uri + proxy path
    │
    ▼
/api/podcast/{id}/audio — authenticated GCS streaming proxy
    Frontend fetches with Bearer token → Blob URL → <audio> element
```

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Zustand, React Markdown |
| Auth | Firebase Authentication (Google OAuth) |
| Backend | FastAPI, Python 3.12, uvicorn |
| LLM | Vertex AI Gemini 2.5 Flash |
| Embeddings | Vertex AI `text-multilingual-embedding-002` (768d) |
| Vector DB | Vertex AI Vector Search (STREAM_UPDATE index) |
| Memory | Google Cloud Firestore |
| Storage | Google Cloud Storage |
| TTS | Google Cloud Text-to-Speech (Journey voices) |
| Deployment | Cloud Run (both services), Cloud Build CI/CD |
| Container | Docker multi-stage (Python 3.12-slim / nginx:alpine) |

---

## Project structure

```
InsightsLM/
├── backend/
│   ├── main.py                        # FastAPI app, all routes, auth middleware
│   ├── config.py                      # Settings dataclass, Secret Manager integration
│   ├── agents/
│   │   ├── qa_agent.py               # RAG retrieval + Gemini QA + citation verifier
│   │   ├── podcast_agent.py          # Gemini script writer + TTS orchestration
│   │   └── orchestrator.py           # Google ADK multi-agent router
│   ├── ingestion/
│   │   ├── document_parser.py        # PDF (pypdf + Gemini OCR fallback), DOCX, TXT
│   │   ├── chunking.py               # Recursive text splitter (800 char, 150 overlap)
│   │   ├── audio_transcriber.py      # Cloud Speech-to-Text
│   │   ├── youtube_transcriber.py    # youtube-transcript-api
│   │   └── web_scraper.py            # BeautifulSoup scraper
│   ├── embeddings/
│   │   └── embedder.py               # Vertex AI embeddings, batching, exponential retry
│   ├── vectorstore/
│   │   └── vertex_vector_search.py   # Upsert, ANN search, delete; Firestore fallback
│   ├── memory/
│   │   └── firestore_memory.py       # All Firestore CRUD (chunks, sources, messages, podcasts)
│   ├── podcast/
│   │   └── tts_generator.py          # Cloud TTS per-turn synthesis + GCS upload
│   ├── storage/
│   │   └── gcs.py                    # GCS upload/download helpers
│   ├── eval/
│   │   └── citation_verifier.py      # Per-sentence groundedness scoring
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── App.tsx                   # Root: Firebase auth, polling loop, layout
│   │   ├── api/insightslm.ts         # Typed API client with token injection
│   │   ├── store/useInsightsStore.ts # Zustand global state
│   │   └── components/
│   │       ├── ChatInterface.tsx     # Messages + inline numbered citation rendering
│   │       ├── DocumentUploader.tsx  # Drag-and-drop file upload
│   │       ├── SourceLibrary.tsx     # Source list with processing/ready/error badges
│   │       ├── CitationPanel.tsx     # Sliding citation detail panel
│   │       └── PodcastPlayer.tsx     # Audio player + generate button
│   ├── Dockerfile                    # Multi-stage: Vite build → nginx:alpine
│   └── nginx.conf                    # SPA fallback, port 8080
└── infra/
    ├── cloudbuild.yaml               # CI/CD: build → push → deploy (backend then frontend)
    └── terraform/                    # Terraform for Vector Search index + GCS bucket
```

---

## Local development

### Prerequisites

- Python 3.12+, Node.js 20+
- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) with `gcloud auth application-default login`
- GCP project with these APIs enabled:
  - Vertex AI, Firestore, Cloud Storage, Cloud TTS, Cloud Speech, Firebase Auth

### Backend

```bash
cd backend
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```env
GCP_PROJECT_ID=your-project-id
GCS_BUCKET_NAME=your-bucket
VECTOR_SEARCH_INDEX_ID=your-index-id
VECTOR_SEARCH_ENDPOINT_ID=your-endpoint-id
VECTOR_SEARCH_DEPLOYED_INDEX_ID=your-deployed-index-id
FIREBASE_API_KEY=...
FIREBASE_AUTH_DOMAIN=...
FIREBASE_PROJECT_ID=...
FIREBASE_APP_ID=...
ALLOW_DEV_AUTH=true    # skip Firebase auth locally
```

```bash
uvicorn main:app --reload --port 8080
```

### Frontend

```bash
cd frontend
npm install
```

Create `frontend/.env.local`:

```env
VITE_API_BASE_URL=http://localhost:8080
VITE_FIREBASE_API_KEY=...
VITE_FIREBASE_AUTH_DOMAIN=...
VITE_FIREBASE_PROJECT_ID=...
VITE_FIREBASE_APP_ID=...
```

```bash
npm run dev
```

---

## Deployment (Cloud Build)

One command deploys both services:

```bash
gcloud builds submit . --config=infra/cloudbuild.yaml
```

The pipeline:
1. Builds and pushes the backend Docker image tagged with `$BUILD_ID`
2. Deploys `insightslm-backend` to Cloud Run with all env vars
3. Captures the live backend URL from `gcloud run services describe`
4. Builds the frontend Docker image with `VITE_API_BASE_URL` baked in at build time
5. Deploys `insightslm-frontend` to Cloud Run
6. Prints both service URLs

After first deployment, grant public access:

```bash
gcloud run services add-iam-policy-binding insightslm-frontend \
  --region=us-central1 --member="allUsers" --role="roles/run.invoker"

gcloud run services add-iam-policy-binding insightslm-backend \
  --region=us-central1 --member="allUsers" --role="roles/run.invoker"
```

Add the frontend Cloud Run URL to **Firebase Console → Authentication → Settings → Authorized domains**.

---

## Key design decisions

**Vertex AI Vector Search over Pinecone/Qdrant**
All data stays within GCP — no third-party API keys or data egress. STREAM_UPDATE indexes allow real-time upserts without full re-indexing. Namespace-based restrict filters enforce per-user session isolation at the ANN layer itself.

**pypdf before Gemini for PDF extraction**
Gemini multimodal processing of a 400-page PDF can take 2–5 minutes and hit token limits. pypdf extracts digital text in milliseconds. Gemini is used only as an OCR fallback for scanned/image-only PDFs where pypdf returns < 200 characters.

**FastAPI BackgroundTasks for ingestion**
Parse + embed + index can take 30–120 seconds for large documents. Returning immediately with `status: "processing"` and having the frontend poll every 5 seconds gives a responsive UX without WebSockets or a task queue.

**Backend audio proxy instead of signed GCS URLs**
Application Default Credentials (user ADC tokens) have no private key to sign URLs with. The backend streams GCS bytes directly over an authenticated FastAPI endpoint, keeping auth consistent with all other API calls.

**Blob URLs for podcast audio playback**
The HTML `<audio>` element cannot attach custom headers (e.g., `Authorization: Bearer ...`). Fetching audio with the Firebase ID token and calling `URL.createObjectURL()` produces a header-free blob URL the audio element can play natively.

**Embedding batch size of 50**
The `text-multilingual-embedding-002` API enforces a 20k-token-per-call limit. At ~400 tokens per 800-char chunk, batches of 50 stay safely under the limit. Exponential backoff handles transient quota errors.

---

## GCP services used

| Service | Purpose |
|---|---|
| Vertex AI Gemini 2.5 Flash | Document QA, podcast script generation, scanned PDF OCR |
| Vertex AI Embeddings (`text-multilingual-embedding-002`) | 768-dim chunk and query embeddings |
| Vertex AI Vector Search | STREAM_UPDATE ANN index, session-scoped namespace filtering |
| Google Cloud Firestore | Chunks, sources, chat history, podcasts |
| Google Cloud Storage | Raw uploaded files, podcast MP3s |
| Google Cloud Text-to-Speech | Journey voices (en-US-Journey-D / F), 24 kHz MP3 |
| Firebase Authentication | Google OAuth, ID token verification via Firebase Admin SDK |
| Cloud Run | Serverless containers — backend (1 GiB RAM) and frontend (nginx) |
| Cloud Build | CI/CD pipeline |
| Container Registry | Docker image storage |
| Secret Manager | Optional runtime secrets resolution |

---

## Environment variables

| Variable | Description |
|---|---|
| `GCP_PROJECT_ID` | GCP project ID |
| `GCP_REGION` | Deployment region (default: `us-central1`) |
| `GCS_BUCKET_NAME` | Bucket for uploaded files and podcasts |
| `VECTOR_SEARCH_INDEX_ID` | Vertex AI Vector Search index resource ID |
| `VECTOR_SEARCH_ENDPOINT_ID` | Vector Search endpoint resource ID |
| `VECTOR_SEARCH_DEPLOYED_INDEX_ID` | Deployed index ID on the endpoint |
| `FIREBASE_API_KEY` | Firebase web API key |
| `FIREBASE_AUTH_DOMAIN` | Firebase auth domain |
| `FIREBASE_PROJECT_ID` | Firebase project ID |
| `FIREBASE_APP_ID` | Firebase app ID |
| `DISABLE_PROMPT_LOGGING` | Prevents Gemini from logging prompts (`true`) |
| `NO_THIRD_PARTY_APIS` | Rejects third-party AI/vector API config at startup (`true`) |
| `CORS_ORIGINS` | Comma-separated allowed CORS origins |
| `ALLOW_DEV_AUTH` | Bypass Firebase auth in local dev — never use in prod |

---

## API reference

All endpoints (except `/api/health`) require `Authorization: Bearer <firebase_id_token>`.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Health check + privacy config |
| `POST` | `/api/sources/upload` | Upload a file (PDF, DOCX, TXT, audio) |
| `POST` | `/api/sources/youtube` | Add a YouTube video by URL |
| `POST` | `/api/sources/webpage` | Add a web page by URL |
| `GET` | `/api/sources` | List all sources for this session |
| `GET` | `/api/sources/{source_id}` | Poll a single source for status |
| `DELETE` | `/api/sources/{source_id}` | Delete source + its chunks from Vector Search |
| `POST` | `/api/chat` | Send a message, get grounded answer + citations |
| `GET` | `/api/chat/history` | Retrieve chat history (last 20 messages) |
| `POST` | `/api/podcast/generate` | Generate podcast script + TTS audio |
| `GET` | `/api/podcast/latest` | Get the most recent podcast for this session |
| `GET` | `/api/podcast/{podcast_id}` | Get a specific podcast by ID |
| `GET` | `/api/podcast/{podcast_id}/audio` | Stream the podcast MP3 (authenticated proxy) |
