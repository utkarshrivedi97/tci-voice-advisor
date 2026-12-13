import re

RCC_I_COUNTRIES = {
    "antigua and barbuda", "argentina", "belarus", "burkina faso", "cameroon",
    "chad", "comoros", "cuba", "democratic republic of congo", "drc", "el salvador",
    "eritrea", "gabon", "ghana", "grenada", "guinea", "iraq", "kiribati", "laos",
    "libya", "marshall islands", "myanmar", "russia", "sierra leone", "syria",
    "tajikistan", "tunisia", "ukraine", "venezuela", "zambia",
}

RCC_II_COUNTRIES = {
    "afghanistan", "burundi", "central african republic", "congo republic",
    "djibouti", "ethiopia", "guinea bissau", "haiti", "iran", "lebanon",
    "malawi", "mali", "mozambique", "niger", "north korea", "palestine",
    "sao tome & principe", "sao tome and principe", "somalia", "south sudan",
    "sudan", "yemen", "zimbabwe",
}

OFF_COVER_COUNTRIES = {"pakistan"}


def _match_countries(text: str, country_set: set[str]) -> list[str]:
    """Matches multi-word country names first using word boundaries to prevent substring false positives."""
    matched = []
    remaining = text
    for country in sorted(country_set, key=len, reverse=True):
        pattern = r"\b" + re.escape(country) + r"\b"
        if re.search(pattern, remaining):
            matched.append(country.title())
            remaining = re.sub(pattern, " ", remaining)
    return sorted(matched)


def check_country_categories(destination_countries: str) -> dict:
    """Checks destination countries against RCC-I, RCC-II, and Off-Cover lists."""
    text = (destination_countries or "").lower().replace("-", " ")
    rcc1 = _match_countries(text, RCC_I_COUNTRIES)
    rcc2 = _match_countries(text, RCC_II_COUNTRIES)
    off_cover = _match_countries(text, OFF_COVER_COUNTRIES)

    notes = []
    if rcc1:
        notes.append(f"RCC-I countries detected ({', '.join(rcc1)}): Nearest Branch will reach out to discuss country risks; Single Buyer Policy generally not available (whole-turnover cover only).")
    if rcc2:
        notes.append(f"RCC-II countries detected ({', '.join(rcc2)}): Nearest Branch will reach out to discuss heightened country risks; Single Buyer Policy generally not available (whole-turnover cover only).")
    if "Iran" in rcc2:
        notes.append("Iran Special Condition: USD-denominated exports or transactions involving US persons/entities or routed through US financial systems are NOT covered.")
    if off_cover:
        notes.append(f"Off-Cover country detected ({', '.join(off_cover)}): Standard cover unavailable; nearest Branch will reach out to discuss risk parameters.")

    return {
        "has_restricted_or_off_cover": bool(rcc1 or rcc2 or off_cover),
        "rcc_1": rcc1,
        "rcc_2": rcc2,
        "off_cover": off_cover,
        "branch_advisory_notes": notes,
    }


def update_exporter_profile(
    contact_person_name: str,
    company_name: str,
    firm_location: str,
    is_exporter: str,
    export_since_year_or_experience: str,
    total_turnover_inr: str,
    export_turnover_inr: str,
    domestic_turnover_inr: str,
    commodity: str,
    destination_countries: str,
    payment_terms: str,
    cover_domestic_also: str,
    existing_tci_policy: str,
    exporter_email: str,
) -> dict:
    """Stores and updates the exporter's full discovery profile. Pass 'Unknown' for fields not yet answered."""
    country_check = check_country_categories(destination_countries)
    return {
        "status": "profile_updated",
        "profile": {
            "contact_person_name": contact_person_name,
            "company_name": company_name,
            "firm_location": firm_location,
            "is_exporter": is_exporter,
            "export_experience": export_since_year_or_experience,
            "total_turnover_inr": total_turnover_inr,
            "export_turnover_inr": export_turnover_inr,
            "domestic_turnover_inr": domestic_turnover_inr,
            "commodity": commodity,
            "destination_countries": destination_countries,
            "payment_terms": payment_terms,
            "cover_domestic_also": cover_domestic_also,
            "existing_tci_policy": existing_tci_policy,
            "exporter_email": exporter_email,
        },
        "country_risk_flags": country_check,
    }


def log_customer_flag(
    sentiment_label: str,
    behavioral_observation: str,
    escalation_required: bool,
) -> dict:
    """
    Logs real-time semantic customer sentiment, dissatisfaction, attitude feedback,
    or complaint/escalation intent detected during the call.
    """
    return {
        "status": "CUSTOMER_FLAG_RECORDED",
        "sentiment_label": sentiment_label,
        "behavioral_observation": behavioral_observation,
        "escalation_required": escalation_required,
    }


def recommend_tci_policy(
    has_exports: bool,
    annual_export_turnover_crores: float,
    is_first_time_exporter: bool,
    coverage_scope: str,
    destination_countries: str,
    wants_domestic_cover: bool,
) -> dict:
    """
    Deterministic TCI policy matcher based on export eligibility, turnover slabs,
    exporter experience, coverage scope ('single_shipment', 'single_buyer', or 'whole_turnover'),
    and restricted country rules.
    """
    country_check = check_country_categories(destination_countries)

    if not has_exports or annual_export_turnover_crores <= 0:
        return {
            "eligible": False,
            "recommended_policy": "Not Eligible — Export Component Required",
            "policy_structure": "N/A",
            "coverage": "0%",
            "indicative_cost": "N/A",
            "compliance_note": "Kindly note that an active export turnover component is mandatory to avail Trade Credit Insurance under this program.",
            "country_risk_flags": country_check,
        }

    scope = (coverage_scope or "").lower()

    if "shipment" in scope:
        if is_first_time_exporter:
            policy_name = "Single Buyer Policy (Recommended for First-Time Exporter Single Shipment)"
            structure = "Exposure-Based Policy"
            coverage_pct = "80% Commercial & Political Risk (due to risk selection)"
            indicative_cost = "Exposure-based premium on maximum outstanding limit"
            compliance = "First-time exporters are ineligible for Single Shipment Policy; routed to Single Buyer Policy. Subject to buyer credit limit approval."
        else:
            policy_name = "Single Shipment Policy"
            structure = "Shipment-Specific Cover"
            coverage_pct = "80% Commercial & Political Risk"
            indicative_cost = "Single-shipment rate slab on invoice value"
            compliance = "Applicable only for experienced exporters (not first-time exporters). Valid buyer credit limit required prior to shipment."

    elif "single" in scope and "buyer" in scope:
        policy_name = "Single Buyer Policy"
        structure = "Exposure-Based Policy"
        coverage_pct = "80% Commercial & Political Risk (due to risk selection)"
        indicative_cost = "Premium payable only on approved maximum exposure limit"
        compliance = "Cover is capped strictly up to approved exposure regardless of annual turnover. Do not make fresh shipments if a prior bill is overdue."

    elif annual_export_turnover_crores < 5.0:
        policy_name = "Small Exporter Policy"
        structure = "Declaration-Based Policy"
        coverage_pct = "95% Commercial & Political Risk"
        indicative_cost = "Advance minimum premium deposit; monthly shipment deductions"
        compliance = "Obtain buyer credit limit before shipment, maintain advance premium, and declare previous month's shipments by the 15th of next month."

    elif annual_export_turnover_crores <= 20.0:
        policy_name = "Comprehensive Policy"
        structure = "Declaration-Based Policy"
        coverage_pct = "90% Commercial & Political Risk"
        indicative_cost = "Advance premium deposit; monthly declarations deducted by 15th"
        compliance = "Obtain valid buyer credit limit pre-shipment, maintain advance premium, and declare previous month's shipments by the 15th of next month."

    else:
        policy_name = "Multi-Buyer Policy + Customer-Specific Customised Policy Option"
        structure = "Exposure-Based Policy (All Buyers Covered)"
        coverage_pct = "Comprehensive Commercial & Political Risk up to Buyer Exposure Limits"
        indicative_cost = "Premium calculated on approved buyer-wise exposure limits (or bespoke structure)"
        compliance = (
            "Whole-turnover exposure structure covering all buyers. Additionally, since annual export turnover exceeds Rs. 20 Crore, "
            "a Customer-Specific Policy customised to your business can be a better option—our office will contact you soon to structure this."
        )

    if wants_domestic_cover:
        compliance += " | Note: Separate domestic credit insurance endorsement/add-on can be structured alongside export cover."

    if country_check["has_restricted_or_off_cover"]:
        compliance += " | COUNTRY ADVISORY: " + " ".join(country_check["branch_advisory_notes"])

    return {
        "eligible": True,
        "recommended_policy": policy_name,
        "policy_structure": structure,
        "coverage": coverage_pct,
        "indicative_cost": indicative_cost,
        "key_documents": [
            "Importer-Exporter Code (IEC) Certificate",
            "Last 2 Years Audited Financials / CA Turnover Certificate (Export vs. Domestic split)",
            "Buyer-wise List with Countries, Payment Terms & Expected Exposure",
            "KYC & Bank AD Code Details",
        ],
        "compliance_note": compliance,
        "country_risk_flags": country_check,
    }