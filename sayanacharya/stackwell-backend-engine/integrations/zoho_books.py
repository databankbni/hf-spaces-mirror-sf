import httpx
import logging

logger = logging.getLogger("stackwell-backend.integrations.zoho_books")

ZOHO_BASE = "https://books.zoho.com/api/v3"


class ZohoBooksClient:
    def __init__(self, access_token: str, organization_id: str):
        self.access_token = access_token
        self.organization_id = organization_id
        self.base_url = ZOHO_BASE
        self.headers = {
            "Authorization": f"Zoho-oauthtoken {access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def create_invoice(self, invoice_data: dict) -> dict:
        url = f"{self.base_url}/invoices?organization_id={self.organization_id}"
        payload = self._build_invoice_payload(invoice_data)
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload, headers=self.headers)
        if resp.status_code >= 400:
            logger.error(f"Zoho Books API error {resp.status_code}: {resp.text}")
            resp.raise_for_status()
        return resp.json()

    def _build_invoice_payload(self, data: dict) -> dict:
        line_amount = float(data.get("amount", 0))
        return {
            "customer_name": data.get("vendor", "Customer"),
            "invoice_number": data.get("document_id", ""),
            "date": data.get("date", ""),
            "due_date": data.get("due_date", data.get("date", "")),
            "line_items": [
                {
                    "name": data.get("description", "Services"),
                    "description": data.get("description", ""),
                    "rate": line_amount,
                    "quantity": 1,
                }
            ],
        }
