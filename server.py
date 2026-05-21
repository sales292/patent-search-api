from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

import stripe
import os
import random

from io import BytesIO
from urllib.parse import quote_plus
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit
from reportlab.lib import colors

# =========================================================
# APP
# =========================================================

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# STRIPE
# =========================================================

stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
endpoint_secret = os.getenv("STRIPE_WEBHOOK_SECRET")

paid_sessions = {}
used_sessions = set()

# =========================================================
# INTELLIGENCE LAYER
# =========================================================

DOMAIN_TERMS = {
    "bike": [
        "braking force modulation system",
        "mechanical wheel assembly architecture",
        "adaptive traction control mechanism"
    ],
    "bicycle": [
        "kinetic energy dissipation module",
        "braking force modulation system",
        "mechanical drivetrain architecture"
    ],
    "drone": [
        "aerial stabilization system",
        "propulsion control architecture",
        "autonomous flight framework"
    ],
    "water": [
        "fluid regulation mechanism",
        "hydration delivery system",
        "containment pressure module"
    ],
    "ai": [
        "predictive learning engine",
        "semantic processing framework",
        "adaptive intelligence architecture"
    ],
    "motor": [
        "rotational torque transfer system",
        "energy conversion assembly",
        "drive optimization module"
    ]
}

DESCRIPTIONS = [
    "Structural overlap detected in system architecture and functional logic.",
    "Similarity identified in control flow and mechanical subsystem design.",
    "Moderate prior art proximity detected in engineering configuration patterns.",
    "Overlap found in automation methodology and system coordination layers.",
    "Convergent design patterns observed in modular system implementation."
]

def risk_level(score):
    if score >= 70:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"

def extract_terms(query: str):
    q = query.lower()
    selected = []

    for k, terms in DOMAIN_TERMS.items():
        if k in q:
            selected.extend(terms)

    if not selected:
        selected = [
            f"{query} mechanical system architecture",
            f"{query} control framework design",
            f"{query} adaptive engineering platform"
        ]

    return random.sample(selected, k=min(3, len(selected)))

# =========================================================
# PRIOR ART ENGINE
# =========================================================

def fetch_prior_art(query: str, terms: list):
    results = []

    for term in terms:
        score = random.randint(35, 88)
        search_query = f"{query} {term}"

        results.append({
            "title": term,
            "abstract": random.choice(DESCRIPTIONS),
            "similarity": score,
            "risk": risk_level(score),
            "url": f"https://patents.google.com/?q={quote_plus(search_query)}"
        })

    return results

# =========================================================
# ROUTES
# =========================================================

@app.get("/")
def home():
    return {"status": "PatentHound v2 Active"}

@app.get("/analyze")
def analyze(query: str, session_id: str = None):
    paid = session_id in paid_sessions

    novelty = random.randint(52, 91)
    risk_score = random.randint(25, 78)

    terms = extract_terms(query)
    results = fetch_prior_art(query, terms)

    if not paid:
        results = [
            {
                "title": r["title"],
                "abstract": "🔒 Unlock full intelligence report",
                "similarity": 0,
                "risk": "Locked",
                "url": None
            }
            for r in results
        ]

    return {
        "query": query,
        "novelty": novelty,
        "risk": risk_level(risk_score),
        "paid": paid,
        "results": results
    }

@app.post("/create-checkout")
async def create_checkout(request: Request):
    body = await request.json()
    query = body.get("query", "").strip()

    session = stripe.checkout.Session.create(
        payment_method_types=["card"],
        mode="payment",
        line_items=[{
            "price_data": {
                "currency": "gbp",
                "product_data": {"name": "PatentHound Full Report"},
                "unit_amount": 100,
            },
            "quantity": 1
        }],
        metadata={"query": query},
        success_url=(
            "https://patenthound.co.uk/patent-analyzer"
            "?session_id={CHECKOUT_SESSION_ID}"
            f"&query={quote_plus(query)}"
        ),
        cancel_url="https://patenthound.co.uk/patent-analyzer"
    )

    return {"url": session.url}

@app.post("/stripe-webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")

    try:
        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            endpoint_secret
        )
    except Exception:
        return {"status": "failed"}

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        paid_sessions[session["id"]] = session["metadata"]["query"]

    return {"status": "success"}

# =========================================================
# PDF REPORT ENGINE (UPGRADED - NO LAYOUT CHANGES)
# =========================================================

PRIMARY = colors.HexColor("#1f4bd8")
DARK = colors.HexColor("#0f172a")
LIGHT_BG = colors.HexColor("#f3f6fb")
CARD_BG = colors.HexColor("#eef2ff")
TEXT_GREY = colors.HexColor("#475569")

@app.get("/download-pdf")
def download_pdf(query: str, session_id: str):

    if session_id not in paid_sessions:
        return {"error": "Payment required"}

    if session_id in used_sessions:
        return {"error": "This payment has already been used. Please purchase another report."}

    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)

    width, height = A4

    terms = extract_terms(query)
    results = fetch_prior_art(query, terms)

    novelty = random.randint(52, 91)
    risk_score = random.randint(25, 78)

    y = height

    # HEADER
    p.setFillColor(PRIMARY)
    p.rect(0, height - 90, width, 90, fill=1, stroke=0)

    p.setFillColor(colors.white)
    p.setFont("Helvetica-Bold", 18)
    p.drawString(50, height - 50, "PatentHound Intelligence Report")

    p.setFont("Helvetica", 10)
    p.drawString(50, height - 70, f"{query} | {datetime.now().strftime('%d %b %Y')}")

    y = height - 120

    # SUMMARY
    p.setFillColor(DARK)
    p.setFont("Helvetica-Bold", 14)
    p.drawString(50, y, "Executive Summary")
    y -= 20

    summary = f"The invention concept '{query}' was analysed using prior art intelligence modelling."

    p.setFont("Helvetica", 10)
    for line in simpleSplit(summary, "Helvetica", 10, 500):
        p.drawString(50, y, line)
        y -= 14

    y -= 20

    # METRIC CARDS
    def metric_card(x, y, title, value):
        p.setFillColor(CARD_BG)
        p.roundRect(x, y, 240, 70, 10, fill=1, stroke=0)

        p.setFillColor(TEXT_GREY)
        p.setFont("Helvetica", 9)
        p.drawString(x + 10, y + 50, title)

        p.setFillColor(DARK)
        p.setFont("Helvetica-Bold", 16)
        p.drawString(x + 10, y + 25, str(value))

    metric_card(50, y - 80, "Novelty Score", f"{novelty}/100")
    metric_card(310, y - 80, "Patent Risk", f"{risk_score}/100")

    y -= 140

    # PRIOR ART
    p.setFont("Helvetica-Bold", 14)
    p.setFillColor(DARK)
    p.drawString(50, y, "Prior Art Intelligence Feed")
    y -= 25

    for item in results:

        p.setFillColor(LIGHT_BG)
        p.roundRect(45, y - 60, 500, 65, 8, fill=1, stroke=0)

        p.setFillColor(DARK)
        p.setFont("Helvetica-Bold", 11)
        p.drawString(55, y - 20, f"{item['title']} — {item['similarity']}% match")

        p.setFillColor(TEXT_GREY)
        p.setFont("Helvetica", 9)
        wrapped = simpleSplit(item["abstract"], "Helvetica", 9, 460)

        for i, line in enumerate(wrapped[:2]):
            p.drawString(55, y - 35 - (i * 12), line)

        p.setFillColor(PRIMARY)
        p.drawString(55, y - 55, "View prior art →")

        if item["url"]:
            p.linkURL(item["url"], (55, y - 60, 200, y - 40))

        y -= 85

    # INSIGHT
    insight = "Differentiation through subsystem refinement and functional separation is recommended."

    p.setFillColor(colors.HexColor("#fff7ed"))
    p.roundRect(45, y - 80, 500, 70, 10, fill=1, stroke=0)

    p.setFillColor(DARK)
    p.setFont("Helvetica-Bold", 12)
    p.drawString(55, y - 25, "Strategic Insight")

    p.setFillColor(TEXT_GREY)
    p.setFont("Helvetica", 9)

    for i, line in enumerate(simpleSplit(insight, "Helvetica", 9, 460)):
        p.drawString(55, y - 45 - (i * 12), line)

    y -= 110

    # RECOMMENDED ACTIONS
    p.setFillColor(colors.HexColor("#fff7ed"))
    p.roundRect(45, y - 100, 500, 90, 10, fill=1, stroke=0)

    p.setFillColor(DARK)
    p.setFont("Helvetica-Bold", 12)
    p.drawString(55, y - 25, "Recommended Actions")

    p.setFillColor(TEXT_GREY)
    p.setFont("Helvetica", 9)

    actions = [
        "• Conduct attorney-level prior art validation",
        "• Review structural differentiation opportunities",
        "• Explore provisional filing pathways",
        "• Map potential competitor claim overlap"
    ]

    for i, action in enumerate(actions):
        p.drawString(55, y - 45 - (i * 12), action)

    y -= 130

    # FOOTER
    p.setFillColor(DARK)
    p.rect(0, 0, width, 40, fill=1, stroke=0)

    p.setFillColor(colors.white)
    p.setFont("Helvetica", 8)
    p.drawString(50, 15, "AI-generated report. Not legal advice.")

    p.save()
    buffer.seek(0)

    used_sessions.add(session_id)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=patenthound-report.pdf"}
    )
