import hashlib
import hmac
import json
import os
import secrets
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import firebase_admin
from firebase_admin import auth, credentials, firestore
from flask import Flask, jsonify, request

app = Flask(__name__)
ALLOWED_ORIGINS = {origin.strip() for origin in os.environ.get("ALLOWED_ORIGIN", "https://tharsan7708.github.io,capacitor://localhost,http://localhost,https://localhost").split(",") if origin.strip()}
OTP_TTL_SECONDS = 300
MAX_ATTEMPTS = 5


def initialize_firebase():
    if firebase_admin._apps:
        return
    raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON", "")
    if not raw:
        raise RuntimeError("FIREBASE_SERVICE_ACCOUNT_JSON is not configured")
    info = json.loads(raw)
    firebase_admin.initialize_app(credentials.Certificate(info))


def get_db():
    initialize_firebase()
    return firestore.client()


def otp_digest(uid, code):
    secret = os.environ.get("OTP_HASH_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("OTP_HASH_SECRET must contain at least 32 characters")
    return hmac.new(secret.encode(), f"{uid}:{code}".encode(), hashlib.sha256).hexdigest()


def send_otp_email(to_email, username, code):
    api_key = os.environ.get("BREVO_API_KEY", "").strip()
    sender_email = os.environ.get("BREVO_SENDER_EMAIL", "").strip()
    if not api_key or not sender_email:
        raise RuntimeError("BREVO_API_KEY and BREVO_SENDER_EMAIL must be configured")

    payload = {
        "sender": {"name": "SaveSphere", "email": sender_email},
        "to": [{"email": to_email, "name": username}],
        "subject": "Your SaveSphere password reset code",
        "textContent": (
            f"Hello {username},\n\n"
            "We received a request to reset your SaveSphere password.\n\n"
            f"Your one-time verification code is: {code}\n\n"
            "This code expires in 5 minutes and can only be used once. "
            "If you did not request this reset, you can ignore this email.\n\n"
            "— SaveSphere Team"
        ),
    }
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={"api-key": api_key, "accept": "application/json", "content-type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            if response.status not in (200, 201, 202):
                raise RuntimeError(f"Brevo returned HTTP {response.status}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Brevo email API returned HTTP {exc.code}: {detail}") from exc

@app.after_request
def cors_headers(response):
    origin = request.headers.get("Origin")
    if origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS, GET"
    return response


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"ok": True, "service": "SaveSphere OTP"})


@app.route("/api/password-reset/request", methods=["POST", "OPTIONS"])
def request_password_reset():
    if request.method == "OPTIONS":
        return ("", 204)
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    if not email or len(email) > 254 or "@" not in email:
        return jsonify({"message": "If the account exists, a verification code will be sent."}), 200

    try:
        db = get_db()
        matches = list(db.collection("usernames").where("email", "==", email).limit(1).stream())
        if not matches:
            return jsonify({"message": "If the account exists, a verification code will be sent."}), 200
        account = matches[0].to_dict() or {}
        username = matches[0].id
        uid, registered_email, registered_username = account.get("uid"), account.get("email"), account.get("username", username)
        if registered_email and registered_email.strip().lower() != email:
            return jsonify({"message": "If the account exists, a verification code will be sent."}), 200
        email = registered_email
        if not uid or not email:
            return jsonify({"message": "Unable to process this account. Please contact support."}), 400

        code = f"{secrets.randbelow(1_000_000):06d}"
        record = {
            "code_hash": otp_digest(uid, code),
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=OTP_TTL_SECONDS),
            "attempts": 0,
            "created_at": firestore.SERVER_TIMESTAMP,
        }
        db.collection("password_reset_otps").document(uid).set(record)
        try:
            send_otp_email(email, registered_username, code)
        except Exception:
            db.collection("password_reset_otps").document(uid).delete()
            raise
        return jsonify({"message": "If the account exists, a verification code will be sent."}), 200
    except Exception:
        app.logger.exception("Could not issue password-reset OTP")
        return jsonify({"message": "Unable to send the code right now. Please try again later."}), 503


@app.route("/api/password-reset/verify", methods=["POST", "OPTIONS"])
def verify_password_reset():
    if request.method == "OPTIONS":
        return ("", 204)
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    code = str(data.get("otp", "")).strip()
    new_password = str(data.get("new_password", ""))
    if not email or not code.isdigit() or len(code) != 6:
        return jsonify({"message": "Enter the registered email and the 6-digit code."}), 400
    if len(new_password) < 8:
        return jsonify({"message": "New password must contain at least 8 characters."}), 400

    try:
        db = get_db()
        matches = list(db.collection("usernames").where("email", "==", email).limit(1).stream())
        if not matches:
            return jsonify({"message": "Invalid or expired code. Request a new one."}), 400
        user_doc = matches[0]
        account = user_doc.to_dict() or {}
        if str(account.get("email", "")).strip().lower() != email:
            return jsonify({"message": "Invalid or expired code. Request a new one."}), 400
        uid = account.get("uid")
        if not uid:
            return jsonify({"message": "Invalid or expired code. Request a new one."}), 400

        otp_ref = db.collection("password_reset_otps").document(uid)
        transaction = db.transaction()

        @firestore.transactional
        def consume(tx):
            snap = otp_ref.get(transaction=tx)
            if not snap.exists:
                return False
            record = snap.to_dict() or {}
            expires_at = record.get("expires_at")
            if not expires_at or expires_at <= datetime.now(timezone.utc) or record.get("attempts", 0) >= MAX_ATTEMPTS:
                tx.delete(otp_ref)
                return False
            if not hmac.compare_digest(record.get("code_hash", ""), otp_digest(uid, code)):
                tx.update(otp_ref, {"attempts": firestore.Increment(1)})
                return False
            tx.delete(otp_ref)
            return True

        if not consume(transaction):
            return jsonify({"message": "Invalid or expired code. Check it or request a new one."}), 400

        auth.update_user(uid, password=new_password)
        return jsonify({"message": "Password updated successfully. You can now log in."}), 200
    except Exception:
        app.logger.exception("Could not verify password-reset OTP")
        return jsonify({"message": "Unable to reset the password right now. Please try again."}), 503


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
