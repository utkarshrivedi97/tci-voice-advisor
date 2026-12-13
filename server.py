import asyncio
import base64
import json
import os
import time
import traceback
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types
from pydantic import BaseModel

from config.agent_persona import SYSTEM_INSTRUCTION
from config.policy_engine import update_exporter_profile, recommend_tci_policy, log_customer_flag
from config.knowledge_base import (
    lookup_policy_knowledge,
    dispatch_proposal_or_handoff,
    generate_transcript_pdf,
)

load_dotenv()

PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT", "gemini-voice-hackathon")
LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
MODEL_ID = os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live")

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")

TOOL_MAP = {
    "update_exporter_profile": update_exporter_profile,
    "recommend_tci_policy": recommend_tci_policy,
    "log_customer_flag": log_customer_flag,
    "lookup_policy_knowledge": lookup_policy_knowledge,
    "dispatch_proposal_or_handoff": dispatch_proposal_or_handoff,
}


class TranscriptExportRequest(BaseModel):
    transcript: list[dict]
    firm_name: str = ""
    contact_person: str = ""


class ManualSummaryRequest(BaseModel):
    profile: dict
    policy: dict | None = None
    transcript: list[dict]
    live_flags: list[str] = []


class SemanticAuditResult(BaseModel):
    sentiment_rating: str
    behavioral_and_complaint_notes: str
    specific_risks_and_covers_discussed: str
    escalation_required: bool
    escalation_reason: str


async def analyze_transcript_semantically(
    client: genai.Client,
    transcript_entries: list[dict],
) -> SemanticAuditResult | None:
    """
    Runs a full-conversation semantic LLM audit (no hardcoded keyword matching)
    to capture subtle dissatisfaction, attitude complaints, escalation requests,
    and specific risk/policy topics discussed across the entire call.
    """
    if not transcript_entries:
        return None

    formatted_dialogue = "\n".join(
        f"{'Exporter' if t.get('role') == 'user' else 'Advisor'}: {t.get('text', '').strip()}"
        for t in transcript_entries
        if t.get("text", "").strip()
    )

    audit_prompt = (
        "Analyze this Trade Credit Insurance advisory call transcript for internal underwriting and quality assurance.\n"
        "Identify:\n"
        "1. Overall customer sentiment and tone (e.g., Cooperative, Skeptical, Dissatisfied, Agitated/Complaint Risk).\n"
        "2. Any dissatisfaction, criticism of the advisor's attitude/responses, grievances, or threats/intent to complain or escalate—even if phrased indirectly.\n"
        "3. Specific trade credit risks, exclusions, country risks (RCC-I, RCC-II, Off-Cover), or customised >20 Cr policy requirements discussed.\n"
        "4. Whether branch or supervisor escalation is required and why.\n\n"
        f"TRANSCRIPT:\n{formatted_dialogue}"
    )

    for candidate_model in ("gemini-2.5-flash", "gemini-2.0-flash"):
        try:
            resp = await client.aio.models.generate_content(
                model=candidate_model,
                contents=audit_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=SemanticAuditResult,
                    temperature=0.1,
                ),
            )
            if resp.text:
                return SemanticAuditResult.model_validate_json(resp.text)
        except Exception as audit_err:
            print(f"[SEMANTIC AUDIT FALLBACK] {candidate_model}: {audit_err}")
    return None


@app.get("/")
async def index():
    with open("static/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())


@app.post("/api/transcript-pdf")
async def export_transcript_pdf(payload: TranscriptExportRequest):
    pdf_url = generate_transcript_pdf(
        transcript_entries=payload.transcript,
        firm_name=payload.firm_name,
        contact_person=payload.contact_person,
    )
    return {"pdf_url": pdf_url}


@app.post("/api/generate-summary-pdfs")
async def manual_generate_summary_pdfs(payload: ManualSummaryRequest):
    client = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)
    p = payload.profile or {}
    pol = payload.policy or {}

    customer_summary = (
        f"Exporter Vintage: {p.get('export_experience', 'N/A')}\n"
        f"Turnover (Total / Export / Domestic): {p.get('total_turnover_inr', 'N/A')} / "
        f"{p.get('export_turnover_inr', 'N/A')} / {p.get('domestic_turnover_inr', 'N/A')}\n"
        f"Commodity: {p.get('commodity', 'N/A')}\n"
        f"Destination Markets: {p.get('destination_countries', 'N/A')}\n"
        f"Payment Terms: {p.get('payment_terms', 'N/A')}\n"
        f"Domestic Cover Requested: {p.get('cover_domestic_also', 'N/A')}\n"
        f"Existing TCI Policy: {p.get('existing_tci_policy', 'None')}\n"
        f"Recommended Cover: {pol.get('recommended_policy', 'Pending')} ({pol.get('coverage', 'N/A')})\n"
        f"Underwriting Notes: {pol.get('compliance_note', 'Standard terms apply.')}"
    )

    audit = await analyze_transcript_semantically(client, payload.transcript)
    sentiment_notes = "Live Flags: " + "; ".join(payload.live_flags) if payload.live_flags else ""
    internal_notes = pol.get("compliance_note", "")
    escalate = bool(payload.live_flags)

    if audit:
        sentiment_notes = (
            f"Overall Sentiment: {audit.sentiment_rating}\n"
            f"Behavioral / Complaint Notes: {audit.behavioral_and_complaint_notes}\n"
            f"{sentiment_notes}"
        ).strip()
        internal_notes = (
            f"Specific Risks & Covers Discussed: {audit.specific_risks_and_covers_discussed}\n"
            f"Escalation Trigger Reason: {audit.escalation_reason}\n"
            f"{internal_notes}"
        ).strip()
        escalate = escalate or audit.escalation_required

    return dispatch_proposal_or_handoff(
        action_mode="escalate_to_branch_underwriter" if escalate else "send_proposal_pdf",
        contact_person_name=p.get("contact_person_name", ""),
        exporter_name=p.get("company_name", ""),
        firm_location=p.get("firm_location", ""),
        exporter_email=p.get("exporter_email", ""),
        recommended_policy=pol.get("recommended_policy", "Pending Review"),
        customer_summary=customer_summary,
        internal_firm_notes=internal_notes,
        customer_sentiment_or_flags=sentiment_notes,
        escalation_required=escalate,
    )


@app.get("/download/{filename}")
async def download_pdf(filename: str):
    safe_name = os.path.basename(filename)
    path = os.path.join("generated_pdfs", safe_name)
    if os.path.exists(path):
        return FileResponse(path, media_type="application/pdf", filename=safe_name)
    return {"error": "File not found"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    client = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)

    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
            )
        ),
        system_instruction=types.Content(
            parts=[types.Part.from_text(text=SYSTEM_INSTRUCTION)]
        ),
        tools=[
            update_exporter_profile,
            recommend_tci_policy,
            log_customer_flag,
            lookup_policy_knowledge,
            dispatch_proposal_or_handoff,
        ],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                disabled=False,
                start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_HIGH,
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH,
                prefix_padding_ms=100,
                silence_duration_ms=300,
            )
        ) if hasattr(types, "RealtimeInputConfig") else None,
    )

    speech_end_ts = None
    measured_turn_latency = False
    session_transcript: list[dict] = []
    live_flags: list[str] = []

    def append_turn(role: str, text: str):
        if session_transcript and session_transcript[-1]["role"] == role:
            session_transcript[-1]["text"] += text
        else:
            session_transcript.append({"role": role, "text": text})

    try:
        async with client.aio.live.connect(model=MODEL_ID, config=config) as session:
            await websocket.send_json({"type": "status", "message": "Connected to Gemini Live"})
            await session.send_client_content(
                turns=types.Content(
                    role="user",
                    parts=[types.Part.from_text(text="Caller just connected. Say only Hello! right now.")],
                ),
                turn_complete=True,
            )

            async def receive_from_browser():
                nonlocal speech_end_ts, measured_turn_latency
                try:
                    while True:
                        raw = await websocket.receive_text()
                        msg = json.loads(raw)
                        if msg.get("type") == "audio":
                            pcm_bytes = base64.b64decode(msg["data"])
                            if msg.get("turn_end"):
                                speech_end_ts = time.perf_counter()
                                measured_turn_latency = False
                            await session.send_realtime_input(
                                audio=types.Blob(data=pcm_bytes, mime_type="audio/pcm;rate=16000")
                            )
                        elif msg.get("type") == "text":
                            speech_end_ts = time.perf_counter()
                            measured_turn_latency = False
                            await session.send_client_content(
                                turns=types.Content(
                                    role="user",
                                    parts=[types.Part.from_text(text=msg["text"])],
                                ),
                                turn_complete=True,
                            )
                except WebSocketDisconnect:
                    pass

            async def receive_from_gemini():
                nonlocal speech_end_ts, measured_turn_latency
                while True:
                    async for response in session.receive():
                        server_content = response.server_content
                        if server_content:
                            if server_content.interrupted:
                                await websocket.send_json({"type": "interrupted"})

                            if server_content.input_transcription and server_content.input_transcription.text:
                                txt = server_content.input_transcription.text
                                append_turn("user", txt)
                                await websocket.send_json({
                                    "type": "transcript",
                                    "role": "user",
                                    "text": txt,
                                })

                            if server_content.output_transcription and server_content.output_transcription.text:
                                txt = server_content.output_transcription.text
                                append_turn("agent", txt)
                                await websocket.send_json({
                                    "type": "transcript",
                                    "role": "agent",
                                    "text": txt,
                                })

                            if server_content.model_turn:
                                for part in server_content.model_turn.parts:
                                    if part.inline_data and part.inline_data.data:
                                        if speech_end_ts and not measured_turn_latency:
                                            latency_ms = int((time.perf_counter() - speech_end_ts) * 1000)
                                            measured_turn_latency = True
                                            await websocket.send_json({
                                                "type": "latency",
                                                "ms": latency_ms,
                                            })
                                        b64_audio = base64.b64encode(part.inline_data.data).decode("utf-8")
                                        await websocket.send_json({
                                            "type": "audio",
                                            "data": b64_audio,
                                        })

                        if response.tool_call:
                            function_responses = []
                            for fc in response.tool_call.function_calls:
                                print(f"[TOOL CALL] {fc.name} -> {fc.args}")
                                fn = TOOL_MAP.get(fc.name)
                                args = dict(fc.args) if fc.args else {}
                                try:
                                    if fc.name == "log_customer_flag":
                                        result = fn(**args)
                                        live_flags.append(
                                            f"[{args.get('sentiment_label', 'Flag')}] {args.get('behavioral_observation', '')}"
                                        )
                                    elif fc.name == "dispatch_proposal_or_handoff":
                                        audit = await analyze_transcript_semantically(client, session_transcript)
                                        merged_sentiment = args.get("customer_sentiment_or_flags", "")
                                        merged_internal = args.get("internal_firm_notes", "")
                                        escalate = bool(args.get("escalation_required", False))

                                        if live_flags:
                                            merged_sentiment = ("Live Flags: " + "; ".join(live_flags) + "\n" + merged_sentiment).strip()

                                        if audit:
                                            merged_sentiment = (
                                                f"Overall Sentiment: {audit.sentiment_rating}\n"
                                                f"Behavioral / Complaint Notes: {audit.behavioral_and_complaint_notes}\n"
                                                f"{merged_sentiment}"
                                            ).strip()
                                            merged_internal = (
                                                f"Specific Risks & Covers Discussed: {audit.specific_risks_and_covers_discussed}\n"
                                                f"Escalation Trigger Reason: {audit.escalation_reason}\n"
                                                f"{merged_internal}"
                                            ).strip()
                                            escalate = escalate or audit.escalation_required

                                        args["customer_sentiment_or_flags"] = merged_sentiment
                                        args["internal_firm_notes"] = merged_internal
                                        args["escalation_required"] = escalate
                                        result = dispatch_proposal_or_handoff(**args)
                                    else:
                                        result = fn(**args) if fn else {"error": f"Unknown tool: {fc.name}"}
                                except Exception as tool_err:
                                    traceback.print_exc()
                                    result = {"error": str(tool_err)}

                                await websocket.send_json({
                                    "type": "tool_event",
                                    "tool": fc.name,
                                    "data": result,
                                })

                                function_responses.append(
                                    types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response=result,
                                    )
                                )
                            await session.send_tool_response(function_responses=function_responses)

            await asyncio.gather(receive_from_browser(), receive_from_gemini())

    except WebSocketDisconnect:
        print("Client disconnected.")
    except Exception as exc:
        traceback.print_exc()
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass