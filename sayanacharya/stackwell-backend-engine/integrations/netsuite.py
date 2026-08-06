import httpx
import logging

logger = logging.getLogger("stackwell-backend.integrations.netsuite")

NETSUITE_BASE = "https://{account_id}.suitetalk.api.netsuite.com/services/rest/record/v1"


class NetSuiteClient:
    def __init__(self, access_token: str, account_id: str):
        self.access_token = access_token
        self.account_id = account_id
        self.base_url = NETSUITE_BASE.format(account_id=account_id)
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Prefer": "respond-async",
        }

    def create_invoice(self, invoice_data: dict) -> dict:
        url = f"{self.base_url}/invoice"
        payload = self._build_invoice_payload(invoice_data)
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload, headers=self.headers)
        if resp.status_code >= 400:
            logger.error(f"NetSuite API error {resp.status_code}: {resp.text}")
            resp.raise_for_status()
        return resp.json()

    def _build_invoice_payload(self, data: dict) -> dict:
        line_amount = float(data.get("amount", 0))
        return {
            "tranId": data.get("document_id", ""),
            "trandate": data.get("date", ""),
            "entity": {"name": data.get("vendor", "Customer")},
            "item": {
                "items": [
                    {
                        "item": {"name": data.get("description", "Services")},
                        "quantity": 1,
                        "rate": line_amount,
                    }
                ]
            },
        }
