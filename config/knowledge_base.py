import os
from datetime import datetime
from fpdf import FPDF

POLICY_KB = {
    "declaration_based_policy": (
        "How Declaration-Based Policies Work (e.g., Small Policy < Rs 5 Cr with 95% cover, Comprehensive Policy Rs 5-20 Cr with 90% cover): "
        "1) Obtain a valid credit limit on the buyer before shipment. "
        "2) Deposit advance premium before shipping on board. "
        "3) Declare the previous month's shipments by the 15th of the next month, and the applicable premium is deducted from your advance deposit."
    ),
    "exposure_based_policy": (
        "How Exposure-Based Policies Work (e.g., Single Buyer Policy at 80% cover, Multi-Buyer Policy > Rs 20 Cr covering all buyers): "
        "Exposure is the maximum amount outstanding on a buyer at any given time (your maximum possible loss). "
        "Example: Shipping Rs 1 Cr every 2 months with 7-day payment terms gives Rs 6 Cr annual turnover, but only Rs 1 Cr exposure. "
        "Shipping Rs 1 Cr every month with 40-day payment terms gives Rs 12 Cr turnover, but Rs 2 Cr exposure (assuming no new shipment is made while an earlier bill is overdue). "
        "You pay premium only on the exposure, and cover is capped at that exposure regardless of turnover—ideal for repeat shipments to the same buyer."
    ),
    "risks_covered": (
        "Covered Commercial Risks: (a) Buyer insolvency, (b) Protracted default (buyer fails to pay within 4 months of due date), "
        "(c) Buyer non-acceptance of goods where the exporter is not at fault, and (g) L/C opening bank default or insolvency (under eligible policies). "
        "Covered Political Risks: (d) War, civil war, or civil disturbances in the buyer's country, "
        "(e) Payment transfer restrictions or remittance delays from the buyer's country, and (f) Import bans or cancellation of import licenses by the foreign government."
    ),
    "exclusions_not_covered": (
        "Risks Not Covered (Exclusions): 1) Commercial or quality disputes (unless cleared by a favourable court decree), "
        "2) Exporter negligence or failure to meet contract terms, 3) Inherent spoilage or deterioration of goods, "
        "4) Buyer failure to obtain required import or exchange permits, 5) Default by the exporter's agent or collecting bank, "
        "6) Transit damage or loss (covered under marine/general insurance), and 7) Exchange rate fluctuations."
    ),
    "restricted_countries_rcc_off_cover": (
        "Restricted Cover Countries (RCC-I & RCC-II) and Off-Cover Countries (such as Pakistan): "
        "Single Buyer Policies are generally NOT issued for these countries; cover is generally considered only as part of whole-turnover policies. "
        "If an exporter ships to any RCC-I, RCC-II, or Off-Cover country, the nearest Branch will reach out directly to discuss the specific risks involved. "
        "For Iran (RCC-II), USD-denominated exports or transactions involving US persons/entities or routed through US financial systems are not covered."
    ),
    "claim_waiting_period": (
        "Protracted default claims are admissible after 4 months from the original due date, provided shipments were declared on time, "
        "a valid buyer credit limit was in place, and overdue notifications were filed within policy timelines."
    ),
}


def lookup_policy_knowledge(topic_query: str) -> dict:
    """Searches grounded organizational TCI knowledge for policy mechanics, covered risks, exclusions, and country rules."""
    q = (topic_query or "").lower()
    selected = []
    if any(w in q for w in ["declar", "15th", "advance", "small", "comprehensive"]):
        selected.append(POLICY_KB["declaration_based_policy"])
    if any(w in q for w in ["expos", "outstanding", "multi", "single buyer", "example", "turnover"]):
        selected.append(POLICY_KB["exposure_based_policy"])
    if any(w in q for w in ["cover", "risk", "commercial", "political", "insolv", "war", "default", "lc", "l/c"]):
        selected.append(POLICY_KB["risks_covered"])
    if any(w in q for w in ["exclu", "not cover", "dispute", "transit", "exchange", "spoilage", "negligence"]):
        selected.append(POLICY_KB["exclusions_not_covered"])
    if any(w in q for w in ["country", "rcc", "restricted", "off cover", "pakistan", "iran", "yemen", "russia", "ukraine"]):
        selected.append(POLICY_KB["restricted_countries_rcc_off_cover"])
    if any(w in q for w in ["claim", "wait", "month", "overdue"]):
        selected.append(POLICY_KB["claim_waiting_period"])

    if not selected:
        selected = [
            POLICY_KB["declaration_based_policy"],
            POLICY_KB["exposure_based_policy"],
            POLICY_KB["risks_covered"],
        ]

    return {
        "grounded_source": "TCI Underwriting & Policy Manual (v2.0)",
        "answer": " ".join(selected[:2]),
    }


def _create_unicode_pdf() -> tuple[FPDF, str]:
    """
    Configures a Latin primary font paired with a Devanagari fallback font and
    HarfBuzz text shaping so both English and Hindi render properly on Linux and Windows.
    """
    pdf = FPDF()
    pdf.add_page()

    latin_pairs = [
        (
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        ),
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    ]

    deva_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        r"C:\Windows\Fonts\Nirmala.ttf",
        r"C:\Windows\Fonts\mangal.ttf",
    ]

    font_name = "Helvetica"
    for reg_path, bold_path in latin_pairs:
        if os.path.exists(reg_path):
            try:
                pdf.add_font("PrimaryLatin", "", reg_path)
                pdf.add_font("PrimaryLatin", "B", bold_path if os.path.exists(bold_path) else reg_path)
                font_name = "PrimaryLatin"
                break
            except Exception:
                pass

    if font_name != "Helvetica":
        for deva_path in deva_candidates:
            if os.path.exists(deva_path):
                try:
                    pdf.add_font("FallbackDeva", "", deva_path)
                    pdf.set_fallback_fonts(["FallbackDeva"])
                    break
                except Exception:
                    pass
        try:
            pdf.set_text_shaping(True)
        except Exception:
            pass

    return pdf, font_name


def _fmt(val: str, font_name: str) -> str:
    text = val or ""
    if font_name == "Helvetica":
        return text.encode("latin-1", "replace").decode("latin-1")
    return text


def generate_transcript_pdf(transcript_entries: list[dict], firm_name: str = "", contact_person: str = "") -> str:
    """Generates a downloadable PDF of the full bilingual call transcript and returns its download URL."""
    os.makedirs("generated_pdfs", exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    generated_on = datetime.now().strftime("%d-%b-%Y %H:%M")
    filename = f"Call_Transcript_{timestamp}.pdf"
    filepath = os.path.join("generated_pdfs", filename)

    pdf, font = _create_unicode_pdf()
    pdf.set_font(font, "B", 15)
    pdf.cell(0, 10, _fmt("Trade Credit Insurance Advisor - Call Transcript", font), ln=True)
    pdf.set_font(font, size=10)
    meta = f"Generated On: {generated_on}"
    if firm_name:
        meta += f" | Firm: {firm_name}"
    if contact_person:
        meta += f" | Contact: {contact_person}"
    pdf.cell(0, 6, _fmt(meta, font), ln=True)
    pdf.ln(4)

    if not transcript_entries:
        pdf.set_font(font, size=11)
        pdf.cell(0, 8, _fmt("No conversation turns recorded yet.", font), ln=True)
    else:
        for entry in transcript_entries:
            speaker = "Exporter" if entry.get("role") == "user" else "TCI Advisor"
            text = (entry.get("text") or "").strip()
            if not text:
                continue
            pdf.set_font(font, "B", 10.5)
            pdf.cell(0, 6, _fmt(f"{speaker}:", font), ln=True)
            pdf.set_font(font, size=10.5)
            pdf.multi_cell(0, 6, _fmt(text, font))
            pdf.ln(2)

    pdf.output(filepath)
    return f"/download/{filename}"


def dispatch_proposal_or_handoff(
    action_mode: str,
    contact_person_name: str,
    exporter_name: str,
    firm_location: str,
    exporter_email: str,
    recommended_policy: str,
    customer_summary: str,
    internal_firm_notes: str,
    customer_sentiment_or_flags: str,
    escalation_required: bool = False,
) -> dict:
    """
    Generates TWO downloadable PDFs:
    1) Customer-facing advisory summary PDF
    2) Internal firm underwriting & semantic sentiment/escalation brief PDF
    """
    os.makedirs("generated_pdfs", exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    generated_on = datetime.now().strftime("%d-%b-%Y %H:%M")

    # 1. Customer-Facing PDF
    cust_filename = f"Customer_Advisory_Summary_{timestamp}.pdf"
    cust_filepath = os.path.join("generated_pdfs", cust_filename)
    cust_pdf, cfont = _create_unicode_pdf()
    cust_pdf.set_font(cfont, "B", 16)
    cust_pdf.cell(0, 10, _fmt("Trade Credit Insurance - Customer Advisory Summary", cfont), ln=True)
    cust_pdf.set_font(cfont, size=10)
    cust_pdf.cell(0, 6, _fmt(f"Generated On: {generated_on}", cfont), ln=True)
    cust_pdf.ln(4)
    cust_pdf.set_font(cfont, size=11)
    cust_pdf.cell(0, 8, _fmt(f"Contact Person: {contact_person_name or 'Authorized Representative'}", cfont), ln=True)
    cust_pdf.cell(0, 8, _fmt(f"Firm / Exporter Name: {exporter_name or 'Prospective Exporter'}", cfont), ln=True)
    cust_pdf.cell(0, 8, _fmt(f"Location: {firm_location or 'India'}", cfont), ln=True)
    cust_pdf.cell(0, 8, _fmt(f"Email Address: {exporter_email or 'Not provided'}", cfont), ln=True)
    cust_pdf.cell(0, 8, _fmt(f"Recommended Policy: {recommended_policy}", cfont), ln=True)
    cust_pdf.ln(4)
    cust_pdf.set_font(cfont, "B", 12)
    cust_pdf.cell(0, 8, _fmt("Summary of Exporter Details & Recommendations:", cfont), ln=True)
    cust_pdf.set_font(cfont, size=11)
    cust_pdf.multi_cell(0, 7, _fmt(customer_summary, cfont))
    cust_pdf.output(cust_filepath)

    # 2. Internal Firm Underwriting & Escalation PDF
    firm_filename = f"Firm_Underwriting_Brief_{timestamp}.pdf"
    firm_filepath = os.path.join("generated_pdfs", firm_filename)
    firm_pdf, ffont = _create_unicode_pdf()
    firm_pdf.set_font(ffont, "B", 16)
    firm_pdf.cell(0, 10, _fmt("INTERNAL FIRM BRIEF - TCI Underwriting & Escalation Log", ffont), ln=True)
    firm_pdf.set_font(ffont, size=10)
    firm_pdf.cell(0, 6, _fmt(f"Generated On: {generated_on} | Action Mode: {action_mode}", ffont), ln=True)
    firm_pdf.ln(4)
    firm_pdf.set_font(ffont, size=11)
    firm_pdf.cell(0, 8, _fmt(f"Contact Person: {contact_person_name or 'Not provided'}", ffont), ln=True)
    firm_pdf.cell(0, 8, _fmt(f"Firm / Exporter Name: {exporter_name or 'Prospective Exporter'}", ffont), ln=True)
    firm_pdf.cell(0, 8, _fmt(f"Firm Location: {firm_location or 'Not provided'}", ffont), ln=True)
    firm_pdf.cell(0, 8, _fmt(f"Client Email: {exporter_email or 'Not provided'}", ffont), ln=True)
    firm_pdf.cell(0, 8, _fmt(f"Recommended Policy: {recommended_policy}", ffont), ln=True)
    firm_pdf.ln(4)

    firm_pdf.set_font(ffont, "B", 12)
    firm_pdf.cell(0, 8, _fmt("1. Client Profile & Recommendation Summary (Shared with Customer):", ffont), ln=True)
    firm_pdf.set_font(ffont, size=11)
    firm_pdf.multi_cell(0, 7, _fmt(customer_summary, ffont))
    firm_pdf.ln(4)

    firm_pdf.set_font(ffont, "B", 12)
    firm_pdf.cell(0, 8, _fmt("2. Customer Sentiment, Attitude & Grievance Audit (Semantic):", ffont), ln=True)
    firm_pdf.set_font(ffont, size=11)
    firm_pdf.multi_cell(0, 7, _fmt(customer_sentiment_or_flags or "Cooperative call; no dissatisfaction or complaint detected.", ffont))
    firm_pdf.ln(4)

    firm_pdf.set_font(ffont, "B", 12)
    firm_pdf.cell(0, 8, _fmt("3. Underwriting Escalations, Country Risks & Specific Covers Discussed:", ffont), ln=True)
    firm_pdf.set_font(ffont, size=11)
    firm_pdf.multi_cell(0, 7, _fmt(internal_firm_notes, ffont))
    firm_pdf.output(firm_filepath)

    return {
        "status": "BRANCH_AND_UNDERWRITING_FLAGGED" if escalation_required else "DUAL_SUMMARIES_GENERATED",
        "assigned_desk": "Nearest Regional Branch / Senior Underwriting Desk" if escalation_required else "Automated Pre-Sales Advisory Queue",
        "recipient": exporter_email or "Not provided",
        "customer_pdf_url": f"/download/{cust_filename}",
        "firm_pdf_url": f"/download/{firm_filename}",
        "highlights": internal_firm_notes,
        "sentiment_flags": customer_sentiment_or_flags,
    }