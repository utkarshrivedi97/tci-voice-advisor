# Trade Credit Insurance (TCI) Voice Advisor

**Live Demo:** [https://tci-voice-advisor-764378970060.us-central1.run.app](https://tci-voice-advisor-764378970060.us-central1.run.app)

A real-time, bilingual (**English & Hindi**) conversational AI voice advisor built on **Google Cloud Run** and **Vertex AI Gemini Live**. Designed for Indian exporters and MSMEs, the agent conducts natural, interruptible voice discovery calls, matches exporter profiles against deterministic Trade Credit Insurance (TCI) underwriting rules, answers technical policy and exclusion questions from a grounded manual, and generates three formatted bilingual PDFs at the end of the call.

---

## Key Features

- **Bilingual Full-Duplex Voice (English & Hindi):** Greets bilingually, locks onto the caller's language automatically, and supports sub-second mid-sentence barge-in via server-side Voice Activity Detection (VAD).
- **Deterministic TCI Policy Matching (`config/policy_engine.py`):** Evaluates exporter vintage, annual export vs. domestic turnover, commodity, destination markets, and payment terms against hardcoded underwriting rules to recommend the optimal policy structure (*Small Policy*, *Comprehensive Policy*, *Single Buyer Policy*, *Multi-Buyer Policy*, or *Customised Cover*) with zero policy hallucination.
- **Country Risk & Escalation Guardrails:** Automatically flags Restricted Cover Countries (RCC-I / RCC-II) and Off-Cover destinations for branch underwriting review.
- **Grounded Policy Manual Q&A (`config/knowledge_base.py`):** Handles mid-call interruptions to explain Declaration vs. Exposure mechanics, covered commercial/political risks, exclusions, and claim waiting periods, then seamlessly resumes discovery.
- **Semantic Sentiment & Grievance Audit:** Runs a structured JSON post-call audit using Gemini Flash to detect subtle customer dissatisfaction, complaint risks, or branch escalation triggers.
- **Three Instant Bilingual PDF Deliverables:**
  1. **Call Transcript PDF** — Full English and Hindi Devanagari conversation log.
  2. **Customer Advisory Summary PDF** — Clean policy recommendation, coverage terms, and next steps for the exporter.
  3. **Internal Firm Underwriting Brief PDF** — Underwriting flags, country-risk notes, and semantic sentiment audit isolated for internal desks.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Client["Exporter / Judge Browser (Desktop & Mobile)"]
        UI["Responsive Web Console\n(HTML5 / CSS Grid / Vanilla JS)"]
        AudioIn["Web Audio Capture\n(44.1/48 kHz → 16 kHz PCM)"]
        AudioOut["24 kHz PCM Playback\n& Instant Barge-In Queue"]
        PDFClient["Browser PDF Downloads\n(Transcript / Customer / Firm)"]
    end

    subgraph CloudRun["Google Cloud Run (Session-Affinity Enabled)"]
        FastAPI["FastAPI + Uvicorn ASGI\n(/ws WebSocket & REST Endpoints)"]
        DetEngine["Deterministic Policy Engine\n(policy_engine.py)"]
        KB["Grounded Manual & PDF Engine\n(knowledge_base.py)\nfpdf2 + uharfbuzz + Noto Fonts"]
    end

    subgraph VertexAI["Google Cloud Vertex AI"]
        LiveAPI["Gemini Live API\n(Bidirectional Audio + VAD + Tool Calling)"]
        AuditLLM["Gemini Flash Semantic Audit\n(Structured JSON Sentiment & Risk Extraction)"]
    end

    AudioIn -- "Base64 16 kHz PCM\nover WSS" --> FastAPI
    FastAPI <-- "Full-Duplex Audio,\nTranscripts & Tool Calls" --> LiveAPI
    LiveAPI -- "Function Calls" --> FastAPI
    FastAPI --> DetEngine
    FastAPI --> KB
    FastAPI -- "Full Call Transcript" --> AuditLLM
    AuditLLM -- "Sentiment & Escalation Flags" --> KB
    FastAPI -- "24 kHz Audio, Live Telemetry\n& Tool State" --> UI
    UI --> AudioOut
    KB -- "3 Bilingual PDFs\n(English + Devanagari)" --> PDFClient
```

---

## Tech Stack

- **AI & Voice:** Google Cloud Vertex AI (`Gemini Live API` via `google-genai` SDK + `Gemini Flash` structured output)
- **Backend & Hosting:** Python 3.12, FastAPI, Uvicorn ASGI over WebSockets (`WSS`), containerized on Google Cloud Run (`--session-affinity`)
- **Frontend:** Responsive HTML5, CSS Grid, Vanilla JavaScript, and Web Audio API
- **Bilingual PDF Typography:** `fpdf2` + `uharfbuzz` with Google Noto (`Noto Sans` & `Noto Sans Devanagari`)

---

## Project Structure

```text
tci-voice-advisor/
├── server.py                  # FastAPI server, WebSocket bridge, Gemini Live & semantic audit orchestration
├── config/
│   ├── agent_persona.py       # Bilingual system instructions, sequential discovery flow & tool declarations
│   ├── policy_engine.py       # Deterministic TCI eligibility, coverage %, pricing mechanics & RCC country rules
│   └── knowledge_base.py      # Grounded TCI manual & HarfBuzz-shaped bilingual PDF generators
├── static/
│   └── index.html             # Responsive desktop/mobile Web Audio console & live underwriting dashboard
├── Dockerfile                 # Debian slim container with Noto fonts for bilingual PDF rendering
└── requirements.txt           # Python dependencies
```

---

## Local Setup & Cloud Run Deployment

### 1. Run Locally
```bash
pip install -r requirements.txt
set GOOGLE_CLOUD_PROJECT=your-gcp-project-id
set GOOGLE_CLOUD_LOCATION=us-central1
set GEMINI_LIVE_MODEL=gemini-3.8-live
uvicorn server:app --host 0.0.0.0 --port 8080
```

### 2. Deploy to Google Cloud Run
```bash
gcloud run deploy tci-voice-advisor \
  --source . \
  --project your-gcp-project-id \
  --region us-central1 \
  --platform managed \
  --allow-unauthenticated \
  --session-affinity \
  --timeout 3600 \
  --memory 1Gi \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=your-gcp-project-id,GOOGLE_CLOUD_LOCATION=us-central1,GEMINI_LIVE_MODEL=gemini-3.8-live"
```