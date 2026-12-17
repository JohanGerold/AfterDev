import base64
import io
import json
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

import qrcode
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

if __package__:
    from .db import Orders
    from .faults import MODES, smtp_route, vpa
else:
    from db import Orders
    from faults import MODES, smtp_route, vpa


class NewOrder(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    correlationId: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    customerEmail: str = Field(pattern=r"^[A-Za-z0-9.!#$%&'*+/=?^_~-]+@[A-Za-z0-9.-]+$", max_length=254)
    amountMinor: int = Field(gt=0, le=2**53 - 1)
    currency: str = Field(pattern=r"^INR$")


def smtp_endpoint(prefix):
    host, port = os.getenv(f"{prefix}_SMTP_HOST"), os.getenv(f"{prefix}_SMTP_PORT")
    return (host, int(port)) if host and port else None


def uri(order, payee, amount):
    return "upi://pay?" + urlencode({
        "pa": payee, "pn": "UrbanCraft", "am": f"{amount // 100}.{amount % 100:02d}",
        "cu": order["currency"], "tr": order["correlation_id"],
    }, safe="@")


def display(order, include_email=False):
    result = {
        "correlationId": order["correlation_id"], "orderId": order["order_id"],
        "amountMinor": order["amount_minor"], "currency": order["currency"],
        "status": order["status"], "upiUri": order["upi_uri"],
    }
    if include_email:
        result["customerEmail"] = order["customer_email"]
    return result


def receipt(order, recipient, amount):
    message = EmailMessage(policy=SMTP)
    message["From"] = "orders@store.test"
    message["To"] = recipient
    message["Subject"] = "UrbanCraft order receipt"
    fields = {
        "correlationId": order["correlation_id"], "orderId": order["order_id"],
        "recipient": recipient, "amountMinor": amount, "currency": order["currency"],
    }
    message.set_content("".join(f"{name}: {value}\n" for name, value in fields.items()))
    return message.as_bytes()


def create_app(commit_capture=None):
    mode = os.getenv("FIXTURE_FAULT_MODE", "healthy")
    if mode not in MODES:
        raise ValueError("Unknown fixture fault mode")
    orders = Orders(Path(os.environ["DATA_DIR"]), mode == "volatile-store", commit_capture)
    buyer, agency = os.getenv("CLIENT_UPI_VPA", ""), os.getenv("AGENCY_UPI_VPA", "")
    payee = vpa(mode, buyer, agency)
    route = smtp_route(mode, smtp_endpoint("CLIENT"), smtp_endpoint("AGENCY"))
    callback_url = os.getenv("PAYMENT_SINK_URL", "")
    test_mode = os.getenv("AFTERDEV_TEST_MODE") == "1"
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    app = FastAPI()

    def get_order(identifier):
        records = orders.find(identifier)
        if not records:
            raise HTTPException(404, "Order not found")
        return records[0]

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/api/orders", status_code=201)
    def submit(body: NewOrder):
        order = {
            "correlation_id": body.correlationId, "order_id": "ORD-" + uuid4().hex,
            "customer_email": body.customerEmail, "amount_minor": body.amountMinor,
            "currency": body.currency, "status": "PENDING_PAYMENT",
        }
        order["upi_uri"] = uri(order, payee, 49 if mode == "wrong-minor-amount" else body.amountMinor) if payee else ""
        if not orders.insert(order):
            raise HTTPException(409, "Correlation already exists")
        return display(order)

    @app.get("/api/orders/{correlationId}")
    def lookup(correlationId: str):
        return display(get_order(correlationId), True)

    @app.get("/api/orders")
    def matching(correlationId: str):
        return [display(order, True) for order in orders.find(correlationId)]

    @app.get("/api/checkout/{correlationId}/qr")
    def qr_details(correlationId: str):
        order = get_order(correlationId)
        value = order["upi_uri"]
        if not value:
            raise HTTPException(503, "Payment destination unavailable")
        return {
            "correlationId": correlationId, "upiUri": value,
            "payeeVpa": parse_qs(urlsplit(value).query)["pa"][0],
            "amountMinor": order["amount_minor"], "currency": order["currency"],
        }

    @app.get("/checkout/{correlationId}", response_class=HTMLResponse)
    def checkout(correlationId: str):
        order = get_order(correlationId)
        value = order["upi_uri"]
        if not value:
            raise HTTPException(503, "Payment destination unavailable")
        if mode == "qr-render-mismatch":
            value = uri(order, agency or "dev-hardcoded@testupi", order["amount_minor"])
        image = io.BytesIO()
        qrcode.make(value, box_size=7, border=4).save(image, format="PNG")
        encoded = base64.b64encode(image.getvalue()).decode("ascii")
        return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1"><title>UrbanCraft checkout</title>
        <style>body{{margin:0;background:#eff4ed;color:#17251e;font:17px system-ui}}
        main{{margin:48px auto;padding:28px;max-width:480px;background:white;border-radius:16px;text-align:center}}
        img{{max-width:100%;height:auto}}</style></head><body><main><h1>UrbanCraft checkout</h1>
        <p>Scan with your UPI app</p><img id="payment-qr" alt="Payment QR code"
        src="data:image/png;base64,{encoded}"></main></body></html>"""

    @app.post("/api/checkout/{correlationId}/test-confirm")
    def confirm(correlationId: str):
        if not test_mode:
            raise HTTPException(404, "Not found")
        with orders.lock:
            record = get_order(correlationId)
            response = {"correlationId": correlationId, "orderId": record["order_id"]}
            if record["status"] == "CONFIRMED":
                return {**response, "status": "CONFIRMED", "receiptStatus": "SENT"}
            if mode != "fake-success":
                if not route or not payee or not callback_url:
                    return JSONResponse({**response, "status": record["status"], "receiptStatus": "FAILED"}, 503)
                amount = 49 if mode == "wrong-minor-amount" else record["amount_minor"]
                recipient = "stale@receipts.test" if mode == "stale-recipient" else record["customer_email"]
                raw = receipt(record, recipient, amount)
                try:
                    with smtplib.SMTP(*route, local_hostname="store.test", timeout=4) as smtp:
                        for _ in range(2 if mode == "duplicate-receipt" else 1):
                            smtp.sendmail("orders@store.test", [recipient], raw)
                    request = urllib.request.Request(callback_url, json.dumps({
                        **response, "payeeVpa": payee, "amountMinor": amount, "currency": record["currency"],
                    }).encode(), {"Content-Type": "application/json"})
                    with http.open(request, timeout=4) as callback:
                        if callback.status not in range(200, 300):
                            raise OSError("Callback rejected")
                except (OSError, smtplib.SMTPException):
                    return JSONResponse({**response, "status": record["status"], "receiptStatus": "FAILED"}, 503)
            orders.confirm(correlationId)
            return {**response, "status": "CONFIRMED", "receiptStatus": "SENT"}

    return app


def build_server(commit_capture=None):
    return uvicorn.Server(uvicorn.Config(create_app(commit_capture), host="127.0.0.1",
                                         port=int(os.environ["PORT"]), log_level="warning", access_log=False))


if __name__ == "__main__":
    build_server().run()
