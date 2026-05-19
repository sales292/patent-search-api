from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

import os
import stripe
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

WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")

print("STRIPE KEY LOADED:", bool(stripe.api_key))
print("WEBHOOK SECRET LOADED:", bool(WEBHOOK_SECRET))

# =========================================================
# TEMP MEMORY STORE
# =========================================================
paid_sessions = {}

# =========================================================
# HOME
# =========================================================
@app.get("/")
def home():
    return {
        "status": "PatentHound API Live"
    }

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
# MOCK PATENT SEARCH
# =========================================================
def patent_search(query: str):

    return [{
        "title": f"{query.title()} Patent Intelligence",
        "abstract": (
            "AI-assisted prior art similarity analysis "
            "using semantic patent indexing."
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

        saved_query = paid_sessions[session_id]

        print("MATCHED PAID SESSION")

        if saved_query.lower().strip() == query.lower().strip():

            paid = True

            print("PAID ACCESS GRANTED")

        else:

            print("QUERY MISMATCH")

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

                    # =====================================
                    # TEMP £1 TEST PRICE
                    # =====================================
                    "unit_amount": 100,
                },

                "quantity": 1,
            }],

            metadata={
                "query": query
            },

            success_url=(
                "https://patenthound.co.uk/patent-analyzer"
                "?session_id={CHECKOUT_SESSION_ID}"
                f"&query={quote_plus(query)}"
            ),

            cancel_url=(
                "https://patenthound.co.uk/patent-analyzer"
            )

        )

        print("CHECKOUT SESSION CREATED:", session.id)

        return {
            "url": session.url
        }

    except Exception as e:

        print("CHECKOUT ERROR:", str(e))

        return {
            "error": str(e)
        }

# =========================================================
# STRIPE WEBHOOK
# =========================================================
@app.post("/stripe-webhook")
async def stripe_webhook(request: Request):

    print("=== WEBHOOK HIT ===")

    payload = await request.body()

    sig_header = request.headers.get("stripe-signature")

    print("SIGNATURE:", sig_header)

    try:

        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            WEBHOOK_SECRET
        )

        print("=== WEBHOOK VERIFIED ===")

    except Exception as e:

        print("=== WEBHOOK ERROR ===")
        print(str(e))

        return {"status": "invalid"}

    print("EVENT TYPE:", event["type"])

    # =====================================================
    # PAYMENT COMPLETE
    # =====================================================
    if event["type"] == "checkout.session.completed":

        session = event["data"]["object"]

        session_id = session.get("id")

        query = session.get("metadata", {}).get("query")

        print("SESSION ID:", session_id)
        print("QUERY:", query)

        if session_id and query:

            paid_sessions[session_id] = query

            print("=== PAYMENT SUCCESS ===")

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

    print("PDF DOWNLOAD")
    print("QUERY:", query)
    print("SESSION:", session_id)

    if session_id not in paid_sessions:

        print("PDF BLOCKED")

        return {"error": "Payment required"}

    if paid_sessions[session_id].lower().strip() != query.lower().strip():

        print("PDF QUERY MISMATCH")

        return {"error": "Invalid report access"}

    buffer = BytesIO()

    p = canvas.Canvas(buffer, pagesize=A4)

    width, height = A4

    y = height - 55

    p.setFont("Helvetica-Bold", 20)

    p.drawString(50, y, "PatentHound Intelligence Report")

    y -= 40

    p.setFont("Helvetica", 12)

    p.drawString(50, y, f"Invention: {query}")

    y -= 30

    p.drawString(
        50,
        y,
        f"Generated: {datetime.now().strftime('%d %b %Y %H:%M')}"
    )

    y -= 40

    p.setFont("Helvetica", 11)

    lines = simpleSplit(
        "AI-generated patent intelligence analysis report.",
        "Helvetica",
        11,
        480
    )

    for line in lines:

        p.drawString(50, y, line)

        y -= 18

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
