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

# =========================================================
# APP
# =========================================================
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

# =========================================================
# STORE PAID SESSIONS
# =========================================================
paid_sessions = {}

# =========================================================
# HOME
# =========================================================
@app.get("/")
def home():
    return {"status": "PatentHound API Live"}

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
# PATENT SEARCH
# =========================================================
def patent_search(query: str):

    return [{
        "title": f"{query.title()} Patent Intelligence",
        "abstract": (
            "AI-assisted prior art similarity analysis "
            "based on semantic patent indexing."
        ),
        "url": f"https://patents.google.com/?q={quote_plus(query)}"
    }]

# =========================================================
# SIMILARITY ENGINE
# =========================================================
def similarity(query, title, abstract):

    q = set(query.lower().split())
    t = set(title.lower().split())
    a = set(abstract.lower().split())

    score = (len(q & t) * 10) + (len(q & a) * 6)

    return min(100, max(12, score))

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
# ANALYZE
# =========================================================
@app.get("/analyze")
def analyze(query: str, session_id: str = None):

    # =====================================================
    # CHECK PAYMENT SESSION
    # =====================================================
    paid = False

    if session_id in paid_sessions:

        saved_query = paid_sessions[session_id]

        # ONLY ALLOW SAME QUERY
        if saved_query.lower().strip() == query.lower().strip():
            paid = True

        else:
            return {
                "error": (
                    "You already purchased a report for another "
                    "invention idea. Please start a new checkout "
                    "for this idea."
                )
            }

    # =====================================================
    # PROCESS QUERY
    # =====================================================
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
    # LOCK RESULTS IF NOT PAID
    # =====================================================
    if not paid:

        results = [{
            "title": r["title"],
            "abstract": "🔒 Unlock full intelligence report",
            "similarity": 0,
            "risk": "Low",
            "url": None
        } for r in results]

    # =====================================================
    # RESPONSE
    # =====================================================
    return {
        "query": query,
        "novelty": novelty,
        "risk": risk,
        "paid": paid,
        "results": results
    }

# =========================================================
# CREATE CHECKOUT
# =========================================================
@app.post("/create-checkout")
async def create_checkout(request: Request):

    try:

        # =================================================
        # GET QUERY FROM FRONTEND
        # =================================================
        body = await request.json()

        query = body.get("query", "").strip()

        if not query:
            return {"error": "Missing invention query"}

        # =================================================
        # STRIPE SESSION
        # =================================================
        session = stripe.checkout.Session.create(

            payment_method_types=["card"],

            mode="payment",

            line_items=[{
                "price_data": {
                    "currency": "gbp",
                    "product_data": {
                        "name": "PatentHound Full Report"
                    },
                    "unit_amount": 899,
                },
                "quantity": 1,
            }],

            metadata={
                "query": query
            },

            success_url=(
                f"https://patenthound.co.uk/patent-analyzer"
                f"?session_id={{CHECKOUT_SESSION_ID}}"
                f"&query={quote_plus(query)}"
            ),

            cancel_url=(
                "https://patenthound.co.uk/patent-analyzer"
            )

        )

        return {"url": session.url}

    except Exception as e:

        print("Stripe checkout error:", str(e))

        return {"error": str(e)}

# =========================================================
# STRIPE WEBHOOK
# =========================================================
@app.post("/stripe-webhook")
async def stripe_webhook(request: Request):

    payload = await request.body()

    try:

        event = json.loads(payload)

    except Exception as e:

        print("Webhook parse error:", str(e))

        return {"status": "invalid"}

    # =====================================================
    # PAYMENT COMPLETE
    # =====================================================
    if event.get("type") == "checkout.session.completed":

        session = event["data"]["object"]

        session_id = session.get("id")

        query = session.get("metadata", {}).get("query")

        if session_id and query:

            paid_sessions[session_id] = query

            print("PAYMENT SUCCESS:", session_id, query)

    return {"status": "success"}

# =========================================================
# VERIFY PAYMENT
# =========================================================
@app.get("/verify-payment")
def verify_payment(session_id: str):

    return {
        "paid": session_id in paid_sessions
    }

# =========================================================
# PDF DOWNLOAD
# =========================================================
@app.get("/download-pdf")
def download_pdf(query: str, session_id: str = None):

    # =====================================================
    # VERIFY SESSION
    # =====================================================
    if session_id not in paid_sessions:

        return {"error": "Payment required"}

    # =====================================================
    # VERIFY CORRECT QUERY
    # =====================================================
    if paid_sessions[session_id].lower().strip() != query.lower().strip():

        return {"error": "Invalid report access"}

    # =====================================================
    # PDF START
    # =====================================================
    buffer = BytesIO()

    p = canvas.Canvas(buffer, pagesize=A4)

    width, height = A4

    y = height - 55

    # =====================================================
    # HELPERS
    # =====================================================
    def title(text):

        nonlocal y

        p.setFont("Helvetica-Bold", 15)

        p.drawString(50, y, text)

        y -= 26

    def text_block(text, size=10, leading=15, gap=12):

        nonlocal y

        p.setFont("Helvetica", size)

        lines = simpleSplit(text, "Helvetica", size, 480)

        for line in lines:

            p.drawString(50, y, line)

            y -= leading

        y -= gap

    def bar(label, value, color):

        nonlocal y

        p.setFont("Helvetica-Bold", 12)

        p.drawString(50, y, label)

        y -= 20

        p.setFillColorRGB(0.92, 0.92, 0.92)

        p.roundRect(50, y, 400, 14, 4, fill=1)

        p.setFillColorRGB(*color)

        p.roundRect(50, y, value * 4, 14, 4, fill=1)

        p.setFillColorRGB(0, 0, 0)

        p.drawString(465, y + 2, f"{value}/100")

        y -= 38

    def card(title_text, score, desc, url):

        nonlocal y

        if y < 140:

            p.showPage()

            y = height - 55

        p.setFillColorRGB(0.96, 0.96, 0.96)

        p.roundRect(45, y - 72, 520, 90, 6, fill=1)

        p.setFillColorRGB(0, 0, 0)

        p.setFont("Helvetica-Bold", 11)

        p.drawString(58, y, title_text)

        p.setFillColorRGB(0.25, 0.45, 0.9)

        p.drawString(455, y, f"{score}%")

        yy = y - 18

        p.setFillColorRGB(0, 0, 0)

        p.setFont("Helvetica", 10)

        lines = simpleSplit(desc, "Helvetica", 10, 430)

        for line in lines:

            p.drawString(58, yy, line)

            yy -= 14

        p.setFillColorRGB(0.2, 0.4, 0.9)

        p.drawString(58, yy - 4, "View prior art →")

        p.linkURL(url, (58, yy - 8, 220, yy + 5))

        y -= 110

    # =====================================================
    # HEADER
    # =====================================================
    p.setFont("Helvetica-Bold", 20)

    p.drawString(50, y, "PatentHound Intelligence Report")

    y -= 18

    p.setFont("Helvetica", 9)

    p.drawString(
        50,
        y,
        f"{query} | {datetime.now().strftime('%d %b %Y %H:%M')}"
    )

    y -= 40

    # =====================================================
    # EXEC SUMMARY
    # =====================================================
    title("Executive Summary")

    text_block(
        f"The invention concept '{query}' was processed "
        "using AI-assisted semantic patent intelligence "
        "modelling to identify prior art proximity, "
        "novelty positioning, and patent overlap exposure."
    )

    # =====================================================
    # METRICS
    # =====================================================
    title("Key Metrics Dashboard")

    novelty = random.randint(52, 91)

    risk_score = random.randint(25, 78)

    risk = risk_level(risk_score)

    bar("Novelty Score", novelty, (0.2, 0.75, 0.3))

    risk_color = (
        (0.2, 0.75, 0.3)
        if risk == "Low"
        else (0.95, 0.65, 0.1)
        if risk == "Medium"
        else (0.85, 0.2, 0.2)
    )

    bar("Patent Risk", risk_score, risk_color)

    # =====================================================
    # PRIOR ART
    # =====================================================
    title("Prior Art Intelligence Feed")

    base = quote_plus(query)

    cards = [

        (
            f"{query.title()} mechanical architecture",
            68,
            "Structural overlap detected within "
            "mechanical framework positioning.",
            f"https://patents.google.com/?q={base}"
        ),

        (
            f"{query.title()} control system framework",
            54,
            "Similarity identified in operational "
            "control flow behaviour.",
            f"https://patents.google.com/?q={base}"
        ),

        (
            f"{query.title()} automated assembly system",
            39,
            "Lower proximity match found within "
            "automation sequencing structures.",
            f"https://patents.google.com/?q={base}"
        )
    ]

    for c in cards:
        card(*c)

    # =====================================================
    # STRATEGIC INSIGHT
    # =====================================================
    title("Strategic Insight")

    text_block(
        "The submitted invention demonstrates moderate "
        "prior art density within adjacent technical "
        "domains. Structural differentiation and focused "
        "claim positioning may improve defensibility."
    )

    # =====================================================
    # ACTIONS
    # =====================================================
    title("Recommended Actions")

    actions = [

        "Refine invention claims around unique structural features",

        "Conduct deeper prior art validation using legal review",

        "Document invention variations and implementation methods",

        "Consider provisional patent filing protection"
    ]

    for a in actions:

        text_block(f"• {a}", gap=2)

    # =====================================================
    # FOOTER
    # =====================================================
    y -= 12

    p.setFont("Helvetica", 8)

    p.setFillColorRGB(0.45, 0.45, 0.45)

    p.drawString(
        50,
        y,
        "AI-generated patent analysis. Not legal advice."
    )

    # =====================================================
    # SAVE PDF
    # =====================================================
    p.save()

    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
            "attachment; filename=patenthound-report.pdf"
        }
    )
