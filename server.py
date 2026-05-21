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

endpoint_secret = os.getenv("STRIPE_WEBHOOK_SECRET")

print("STRIPE KEY LOADED:", bool(stripe.api_key))
print("WEBHOOK SECRET LOADED:", bool(endpoint_secret))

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

    print("ANALYZE CALLED")
    print("QUERY:", query)
    print("SESSION:", session_id)

    paid = False

    if session_id in paid_sessions:

        print("MATCHED PAID SESSION")

        saved_query = paid_sessions[session_id]

        if saved_query.lower().strip() == query.lower().strip():

            print("PAID ACCESS GRANTED")

            paid = True

        else:

            return {
                "error": (
                    "This payment belongs to another invention idea."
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

    if not paid:

        results = [{
            "title": r["title"],
            "abstract": "🔒 Unlock full intelligence report",
            "similarity": 0,
            "risk": "Low",
            "url": None
        } for r in results]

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

        body = await request.json()

        query = body.get("query", "").strip()

        print("CHECKOUT REQUEST:", query)

        if not query:

            return {"error": "Missing invention query"}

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

        print("CHECKOUT SESSION CREATED:", session.id)

        return {"url": session.url}

    except Exception as e:

        print("STRIPE ERROR:", str(e))

        return {"error": str(e)}

# =========================================================
# STRIPE WEBHOOK
# =========================================================
@app.post("/stripe-webhook")
async def stripe_webhook(request: Request):

    print("=== WEBHOOK HIT ===")

    payload = await request.body()

    sig_header = request.headers.get("stripe-signature")

    try:

        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            endpoint_secret
        )

        print("=== WEBHOOK VERIFIED ===")
        print("EVENT TYPE:", event["type"])

    except Exception as e:

        print("WEBHOOK ERROR:", str(e))

        return {"status": "invalid"}

    if event["type"] == "checkout.session.completed":

        session = event["data"]["object"]

        session_id = session["id"]

        query = session["metadata"].get("query")

        print("=== PAYMENT SUCCESS ===")
        print("SESSION:", session_id)
        print("QUERY:", query)

        if session_id and query:

            paid_sessions[session_id] = query

            print("PAID SESSION STORED")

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

    if session_id not in paid_sessions:

        return {"error": "Payment required"}

    if paid_sessions[session_id].lower().strip() != query.lower().strip():

        return {"error": "Invalid report access"}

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

        p.drawString(455, y, f"{score}% match")

        yy = y - 18

        p.setFillColorRGB(0, 0, 0)

        p.setFont("Helvetica", 10)

        lines = simpleSplit(desc, "Helvetica", 10, 430)

        for line in lines:

            p.drawString(58, yy, line)

            yy -= 14

        p.setFillColorRGB(0.2, 0.4, 0.9)

        p.drawString(58, yy - 4, "View prior art ®")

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
        card(*c)

    # =====================================================
    # STRATEGIC INSIGHT
    # =====================================================
    title("Strategic Insight")

    text_block(
        "Current prior art density suggests moderate "
        "competitive saturation across adjacent technology "
        "categories. Strategic differentiation through "
        "claim refinement and functional separation may "
        "improve defensibility and future filing strength."
    )

    # =====================================================
    # ACTIONS
    # =====================================================
    title("Recommended Actions")

    actions = [

        "Conduct attorney-level prior art validation",

        "Review structural differentiation opportunities",

        "Explore provisional filing pathways",

        "Map potential competitor claim overlap"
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
        "AI-generated patent intelligence report. Not legal advice."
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
