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
# STRIPE CONFIG
# =========================================================
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")

# =========================================================
# MEMORY STORE (replace with DB later)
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
# PATENT SEARCH (mock)
# =========================================================
def patent_search(query: str):
    return [{
        "title": f"{query.title()} Patent Intelligence",
        "abstract": "AI-assisted semantic patent similarity analysis.",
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

    paid = False

    if session_id in paid_sessions:
        if paid_sessions[session_id].lower().strip() == query.lower().strip():
            paid = True
        else:
            return {"error": "Session mismatch. Start new checkout."}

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
# CREATE CHECKOUT (YOUR £8.99 MODEL IS CORRECT)
# =========================================================
@app.post("/create-checkout")
async def create_checkout(request: Request):

    body = await request.json()
    query = body.get("query", "").strip()

    if not query:
        return {"error": "Missing invention query"}

    try:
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
                "quantity": 1,
            }],

            metadata={"query": query},

            success_url=(
                f"https://patenthound.co.uk/patent-analyzer"
                f"?session_id={{CHECKOUT_SESSION_ID}}"
                f"&query={quote_plus(query)}"
            ),

            cancel_url="https://patenthound.co.uk/patent-analyzer"
        )

        return {"url": session.url}

    except Exception as e:
        return {"error": str(e)}

# =========================================================
# STRIPE WEBHOOK (SECURE - FIXED)
# =========================================================
@app.post("/stripe-webhook")
async def stripe_webhook(request: Request):

    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")

    try:
        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            WEBHOOK_SECRET
        )
    except Exception as e:
        print("Webhook verification failed:", str(e))
        return {"status": "invalid"}

    if event["type"] == "checkout.session.completed":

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
    return {"paid": session_id in paid_sessions}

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

    # HEADER
    p.setFont("Helvetica-Bold", 20)
    p.drawString(50, y, "PatentHound Intelligence Report")
    y -= 40

    title("Executive Summary")
    text_block(f"The invention '{query}' was analysed using AI patent intelligence.")

    p.save()
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=patenthound-report.pdf"}
    )
