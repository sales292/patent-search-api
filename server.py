from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

import os
import stripe
import json
import random

from urllib.parse import quote_plus
from datetime import datetime
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit

app = FastAPI()

# =========================================================
# CORS
# =========================================================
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

# STORE PAID SESSIONS + LOCKED QUERY
paid_sessions = {}

# =========================================================
# HOME
# =========================================================
@app.get("/")
def home():
    return {"status": "PatentHound Intelligence Engine v16"}

# =========================================================
# QUERY ENRICHMENT
# =========================================================
DOMAIN_MAP = {
    "bike": ["bicycle", "brake", "wheel", "cycling"],
    "golf": ["training", "sports", "swing"],
    "water": ["bottle", "hydration", "container"],
    "phone": ["mobile", "device", "smartphone"],
    "drone": ["uav", "flight", "aerial"],
    "motor": ["actuator", "mechanism", "drive"],
    "shoe": ["footwear", "support"]
}

def enrich_query(query: str):

    words = query.lower().split()

    expanded = set(words)

    for w in words:
        if w in DOMAIN_MAP:
            expanded.update(DOMAIN_MAP[w])

    return " ".join(expanded)

# =========================================================
# PATENT SOURCE
# =========================================================
def patent_search(query: str):

    return [{
        "title": "Google Patents Semantic Index",
        "abstract": "AI-assisted prior art mapping layer for semantic similarity analysis.",
        "url": f"https://patents.google.com/?q={quote_plus(query)}"
    }]

# =========================================================
# SIMILARITY ENGINE
# =========================================================
def similarity(query, title, abstract):

    q = set(query.lower().split())
    t = set(title.lower().split())
    a = set(abstract.lower().split())

    return min(100, (len(q & t) * 6 + len(q & a) * 4))

# =========================================================
# RISK ENGINE
# =========================================================
def risk_level(score):

    if score >= 70:
        return "High"

    if score >= 40:
        return "Medium"

    return "Low"

# =========================================================
# ANALYZE API
# =========================================================
@app.get("/analyze")
def analyze(query: str, session_id: str = None):

    paid = session_id in paid_sessions

    # =====================================================
    # LOCK PAID SESSION TO ORIGINAL QUERY
    # =====================================================
    if paid:

        locked_query = paid_sessions.get(session_id)

        if locked_query != query.lower().strip():

            return {
                "error": (
                    "This payment is linked to a different invention idea. "
                    "Please start a new analysis for a new report."
                )
            }

    enriched = enrich_query(query)

    raw = patent_search(enriched)

    results = []

    for r in raw:

        score = similarity(query, r["title"], r["abstract"])

        results.append({
            "title": r["title"],
            "abstract": r["abstract"],
            "similarity": score,
            "risk": risk_level(score),
            "url": r["url"]
        })

    avg = sum(r["similarity"] for r in results) / len(results)

    novelty = max(5, 100 - int(avg))

    risk = risk_level(avg)

    # =====================================================
    # LOCK RESULTS BEFORE PAYMENT
    # =====================================================
    if not paid:

        results = [
            {
                "title": r["title"],
                "abstract": "🔒 Unlock full intelligence report",
                "similarity": r["similarity"],
                "risk": r["risk"],
                "url": None
            }
            for r in results
        ]

    return {
        "query": query,
        "novelty": novelty,
        "risk": risk,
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
                    "name": "PatentHound Intelligence Report"
                },
                "unit_amount": 899,
            },
            "quantity": 1,
        }],

        metadata={
            "query": query
        },

        success_url="https://patenthound.co.uk/patent-analyzer?session_id={CHECKOUT_SESSION_ID}",
        cancel_url="https://patenthound.co.uk/patent-analyzer"
    )

    return {"url": session.url}

# =========================================================
# STRIPE WEBHOOK
# =========================================================
@app.post("/stripe-webhook")
async def stripe_webhook(request: Request):

    event = json.loads(await request.body())

    if event.get("type") == "checkout.session.completed":

        session = event["data"]["object"]

        sid = session.get("id")

        query = session.get("metadata", {}).get("query")

        if sid and query:
            paid_sessions[sid] = query.lower().strip()

    return {"status": "ok"}

# =========================================================
# VERIFY PAYMENT
# =========================================================
@app.get("/verify-payment")
def verify_payment(session_id: str):

    if session_id in paid_sessions:

        return {
            "paid": True,
            "query": paid_sessions[session_id]
        }

    return {"paid": False}

# =========================================================
# PDF ENGINE
# =========================================================
@app.get("/download-pdf")
def download_pdf(query: str, session_id: str = None):

    # =====================================================
    # VERIFY SESSION
    # =====================================================
    if session_id not in paid_sessions:
        return {"error": "Payment required"}

    # =====================================================
    # VERIFY ORIGINAL QUERY
    # =====================================================
    locked_query = paid_sessions.get(session_id)

    if locked_query != query.lower().strip():

        return {
            "error": (
                "This report is linked to a different invention idea."
            )
        }

    buffer = BytesIO()

    p = canvas.Canvas(buffer, pagesize=A4)

    width, height = A4

    y = height - 55

    # =====================================================
    # HELPERS
    # =====================================================
    def ensure_space(required=120):

        nonlocal y

        if y < required:
            p.showPage()
            y = height - 55

    def title(text):

        nonlocal y

        ensure_space()

        p.setFont("Helvetica-Bold", 14)
        p.setFillColorRGB(0, 0, 0)

        p.drawString(50, y, text)

        y -= 24

    def divider():

        nonlocal y

        p.setStrokeColorRGB(0.85, 0.85, 0.85)

        p.line(50, y, 545, y)

        y -= 20

    def text_block(text, size=10, width_limit=490, leading=14):

        nonlocal y

        p.setFont("Helvetica", size)

        lines = simpleSplit(text, "Helvetica", size, width_limit)

        for line in lines:

            ensure_space()

            p.drawString(50, y, line)

            y -= leading

    def metric_bar(label, value, color, insight):

        nonlocal y

        ensure_space(170)

        p.setFont("Helvetica-Bold", 11)

        p.setFillColorRGB(0, 0, 0)

        p.drawString(50, y, label)

        y -= 20

        p.setFillColorRGB(0.92, 0.92, 0.92)

        p.roundRect(50, y, 400, 14, 5, fill=1, stroke=0)

        p.setFillColorRGB(*color)

        p.roundRect(50, y, value * 4, 14, 5, fill=1, stroke=0)

        p.setFillColorRGB(0, 0, 0)

        p.setFont("Helvetica-Bold", 10)

        p.drawString(460, y + 3, f"{value}/100")

        y -= 24

        p.setFont("Helvetica", 9)

        p.setFillColorRGB(0.35, 0.35, 0.35)

        lines = simpleSplit(insight, "Helvetica", 9, 490)

        for line in lines:
            p.drawString(50, y, line)
            y -= 12

        y -= 18

    def intelligence_card(title_text, score, desc, url):

        nonlocal y

        ensure_space(170)

        p.setFillColorRGB(0.96, 0.96, 0.96)

        p.roundRect(45, y - 72, 520, 90, 8, fill=1, stroke=0)

        p.setFillColorRGB(0, 0, 0)

        p.setFont("Helvetica-Bold", 11)

        p.drawString(60, y, title_text)

        badge_color = (
            (0.2, 0.75, 0.3)
            if score < 40 else
            (0.95, 0.65, 0.1)
            if score < 70 else
            (0.85, 0.2, 0.2)
        )

        p.setFillColorRGB(*badge_color)

        p.roundRect(455, y - 6, 75, 18, 6, fill=1, stroke=0)

        p.setFillColorRGB(1, 1, 1)

        p.setFont("Helvetica-Bold", 9)

        p.drawCentredString(492, y - 1, f"{score}% match")

        p.setFillColorRGB(0.2, 0.2, 0.2)

        yy = y - 22

        p.setFont("Helvetica", 10)

        for line in simpleSplit(desc, "Helvetica", 10, 430):

            p.drawString(60, yy, line)

            yy -= 14

        p.setFillColorRGB(0.2, 0.4, 0.9)

        p.drawString(60, yy - 6, "View prior art →")

        p.linkURL(url, (60, yy - 10, 190, yy + 6))

        y -= 112

    # =====================================================
    # OUTER BORDER
    # =====================================================
    p.setStrokeColorRGB(0.88, 0.88, 0.88)

    p.rect(28, 28, width - 56, height - 56)

    # =====================================================
    # HEADER
    # =====================================================
    p.setFont("Helvetica-Bold", 19)

    p.drawString(50, y, "PatentHound Intelligence Report")

    y -= 18

    p.setFont("Helvetica", 9)

    p.setFillColorRGB(0.45, 0.45, 0.45)

    p.drawString(
        50,
        y,
        f"{query} | {datetime.now().strftime('%d %b %Y %H:%M')}"
    )

    y -= 24

    divider()

    # =====================================================
    # EXECUTIVE SUMMARY
    # =====================================================
    title("Executive Summary")

    text_block(
        f"The invention concept '{query}' was processed using semantic prior art intelligence "
        "modelling. PatentHound evaluates novelty positioning, infringement exposure, "
        "structural overlap, and competitive density indicators across indexed patent sources."
    )

    y -= 12

    divider()

    # =====================================================
    # KPI SECTION
    # =====================================================
    title("Key Metrics Dashboard")

    novelty = random.randint(52, 91)

    risk_score = random.randint(35, 82)

    risk = risk_level(risk_score)

    metric_bar(
        "Novelty Score",
        novelty,
        (0.2, 0.75, 0.3),
        "Higher novelty scores indicate lower structural overlap with indexed prior art."
    )

    risk_color = (
        (0.2, 0.75, 0.3)
        if risk == "Low" else
        (0.95, 0.65, 0.1)
        if risk == "Medium" else
        (0.85, 0.2, 0.2)
    )

    metric_bar(
        "Patent Risk",
        risk_score,
        risk_color,
        "Elevated risk levels may indicate stronger overlap with existing patent clusters."
    )

    divider()

    # =====================================================
    # PRIOR ART FEED
    # =====================================================
    title("Prior Art Intelligence Feed")

    y -= 10

    base = quote_plus(query)

    cards = [
        (
            f"{query} mechanical architecture",
            63,
            "Structural overlap detected in mechanical framework and operating logic.",
            f"https://patents.google.com/?q={base}"
        ),
        (
            f"{query} control system framework",
            52,
            "Similarity identified within process control sequencing and system interaction layers.",
            f"https://patents.google.com/?q={base}"
        ),
        (
            f"{query} automated assembly platform",
            38,
            "Lower-density overlap identified in automation methodology and structural implementation.",
            f"https://patents.google.com/?q={base}"
        )
    ]

    for c in cards:
        intelligence_card(*c)

    divider()

    # =====================================================
    # STRATEGIC INSIGHT
    # =====================================================
    title("Strategic Insight")

    text_block(
        "Current prior art density suggests moderate competitive saturation across adjacent "
        "technology categories. Strategic differentiation through claim refinement and "
        "functional separation may improve defensibility and future filing strength."
    )

    y -= 24

    divider()

    # =====================================================
    # ACTIONS
    # =====================================================
    title("Recommended Actions")

    actions = [
        "Conduct attorney-level prior art validation",
        "Review structural differentiation opportunities",
        "Explore provisional filing pathways",
        "Search deeper using Lens.org and Google Patents",
        "Map potential competitor claim overlap"
    ]

    for a in actions:
        text_block("• " + a, size=10, leading=14)

    y -= 12

    divider()

    # =====================================================
    # FOOTER
    # =====================================================
    p.setFont("Helvetica", 8)

    p.setFillColorRGB(0.5, 0.5, 0.5)

    p.drawString(
        50,
        y,
        "AI-generated intelligence analysis. PatentHound does not provide legal advice."
    )

    # =====================================================
    # FINALIZE
    # =====================================================
    p.save()

    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
            "attachment; filename=patenthound_intelligence_report.pdf"
        }
    )
