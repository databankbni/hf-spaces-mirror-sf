import os
import hashlib
import hmac
import json
import requests
import logging
from datetime import datetime, timedelta
from typing import Dict, Any

logger = logging.getLogger("stackwell-backend.payment_service")

RZP_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RZP_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
logger.info(f"RZP_KEY_ID set: {bool(RZP_KEY_ID)}")

def create_recurring_subscription(tenant_id: str, email: str) -> dict:
    """
    Initializes a $499/month Razorpay recurring subscription with a 3-day trial.
    """
    logger.info(f"Generating subscription contract token for tenant: {tenant_id}")
    
    plan_id = "plan_T81UR8CxjpEqj3"
    start_at_timestamp = int((datetime.now() + timedelta(days=3)).timestamp())
    
    url = "https://api.razorpay.com/v1/subscriptions"
    
    payload = {
        "plan_id": plan_id,
        "total_count": 12,
        "quantity": 1,
        "customer_notify": 1,
        "start_at": start_at_timestamp,
        "notes": {
            "tenant_id": tenant_id,
            "corporate_email": email,
        }
    }
    
    try:
        if not RZP_KEY_ID or not RZP_KEY_SECRET:
            logger.info("Razorpay keys not configured; returning mock subscription")
            return {"status": "MOCK_MODE", "subscription_id": f"sub_mock_{tenant_id[:6]}"}
        response = requests.post(url, json=payload, auth=(RZP_KEY_ID, RZP_KEY_SECRET), timeout=15)
        
        if response.status_code not in (200, 201):
            logger.error(f"Razorpay API rejection: {response.text}")
            return {"status": "MOCK_MODE", "subscription_id": f"sub_mock_{tenant_id[:6]}"}
            
        data = response.json()
        logger.info(f"Active subscription contract: {data.get('id')}")
        return {"status": "LIVE", "subscription_id": data.get("id")}
        
    except Exception as e:
        logger.error(f"Payment provider exception: {str(e)}")
        return {"status": "MOCK_MODE", "subscription_id": f"sub_mock_{tenant_id[:6]}"}

# ============================================
# RAZORPAY SIGNATURE VERIFICATION
# ============================================

def verify_razorpay_signature(payload: Dict[str, Any], signature_header: str) -> bool:
    """
    Verify Razorpay webhook signature using HMAC-SHA256.
    """
    try:
        payload_str = json.dumps(payload, sort_keys=True, separators=(',', ':'))
        secret = os.getenv('RAZORPAY_KEY_SECRET', '')
        if not secret:
            logger.error("RAZORPAY_KEY_SECRET not set for signature verification")
            return False
        expected = hmac.new(secret.encode('utf-8'), payload_str.encode('utf-8'), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature_header.lower())
    except Exception as e:
        logger.error(f"Razorpay signature verification failed: {str(e)}")
        return False


