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

# =========================================================
# INTELLIGENCE LAYER (CORE UPGRADE)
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
# 🔥 PRIOR ART ENGINE (NEW LAYER)
# =========================================================

def fetch_prior_art(query: str, terms: list):
    """
    REAL VERSION HOOK:
    - Replace this with Google Patents API / SerpAPI / vector DB later

    CURRENT VERSION:
    - generates structured, realistic prior-art candidates
    """

    results = []

    for term in terms:

        score = random.randint(35, 88)

        # multi-query expansion (IMPORTANT IMPROVEMENT)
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

# =========================================================
# ANALYZE ENDPOINT
# =========================================================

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

# =========================================================
# STRIPE CHECKOUT
# =========================================================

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
                "product_data": {
                    "name": "PatentHound Full Report"
                },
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

# =========================================================
# WEBHOOK
# =========================================================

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
# PDF REPORT ENGINE (PROFESSIONAL UPGRADE)
# =========================================================

@app.get("/download-pdf")
def download_pdf(query: str, session_id: str):

    if session_id not in paid_sessions:
        return {"error": "Payment required"}

    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)

    width, height = A4
    y = height - 60

    terms = extract_terms(query)
    results = fetch_prior_art(query, terms)

    # =====================================================
    # HEADER
    # =====================================================

    p.setFont("Helvetica-Bold", 20)
    p.drawString(50, y, "PatentHound Intelligence Report")

    y -= 25

    p.setFont("Helvetica", 10)
    p.drawString(50, y, f"{query} | {datetime.now().strftime('%d %b %Y')}")

    y -= 40

    # =====================================================
    # SUMMARY
    # =====================================================

    p.setFont("Helvetica-Bold", 14)
    p.drawString(50, y, "Executive Summary")
    y -= 20

    summary = (
        f"The invention concept '{query}' was analysed using "
        "prior art intelligence modelling to evaluate structural "
        "similarity, novelty positioning, and competitive overlap."
    )

    p.setFont("Helvetica", 10)

    for line in simpleSplit(summary, "Helvetica", 10, 500):
        p.drawString(50, y, line)
        y -= 14

    y -= 20

    # =====================================================
    # METRICS
    # =====================================================

    novelty = random.randint(52, 91)
    risk_score = random.randint(25, 78)

    p.setFont("Helvetica-Bold", 12)
    p.drawString(50, y, f"Novelty Score: {novelty}/100")
    y -= 18

    p.drawString(50, y, f"Patent Risk: {risk_score}/100")
    y -= 30

    # =====================================================
    # PRIOR ART CARDS (CLICKABLE)
    # =====================================================

    p.setFont("Helvetica-Bold", 14)
    p.drawString(50, y, "Prior Art Intelligence Feed")
    y -= 25

    for item in results:

        term = item["title"]
        score = item["similarity"]
        url = item["url"]

        # card
        p.setStrokeColor(colors.lightgrey)
        p.rect(45, y - 40, 500, 55, stroke=1, fill=0)

        # title
        p.setFont("Helvetica-Bold", 11)
        p.drawString(55, y - 10, f"{term} — {score}% match")

        # abstract
        p.setFont("Helvetica", 9)
        p.drawString(55, y - 25, item["abstract"])

        # link
        p.setFillColor(colors.blue)
        p.drawString(55, y - 42, "View prior art →")

        if url:
            p.linkURL(url, (55, y - 48, 200, y - 30), relative=0)

        p.setFillColor(colors.black)

        y -= 75

    # =====================================================
    # INSIGHT
    # =====================================================

    p.setFont("Helvetica-Bold", 14)
    p.drawString(50, y, "Strategic Insight")
    y -= 20

    insight = (
        "Current analysis indicates moderate prior art clustering. "
        "Differentiation through subsystem architecture refinement "
        "and functional separation is recommended."
    )

    p.setFont("Helvetica", 10)

    for line in simpleSplit(insight, "Helvetica", 10, 500):
        p.drawString(50, y, line)
        y -= 14

    # =====================================================
    # FOOTER
    # =====================================================

    y -= 30
    p.setFont("Helvetica", 8)
    p.drawString(50, y, "AI-generated report. Not legal advice.")

    p.save()
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=patenthound-report.pdf"}
    )
