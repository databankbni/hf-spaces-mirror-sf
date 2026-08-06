import httpx
import logging

logger = logging.getLogger("stackwell-backend.integrations.quickbooks")

QB_BASE = "https://quickbooks.api.intuit.com/v3/company"


class QuickBooksClient:
    def __init__(self, access_token: str, company_id: str, sandbox: bool = False):
        self.access_token = access_token
        self.company_id = company_id
        base = "https://sandbox-quickbooks.api.intuit.com/v3/company" if sandbox else QB_BASE
        self.base_url = f"{base}/{company_id}"
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def create_invoice(self, invoice_data: dict) -> dict:
        url = f"{self.base_url}/invoice"
        payload = self._build_invoice_payload(invoice_data)
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload, headers=self.headers)
        if resp.status_code >= 400:
            logger.error(f"QuickBooks API error {resp.status_code}: {resp.text}")
            resp.raise_for_status()
        return resp.json()

    def _build_invoice_payload(self, data: dict) -> dict:
        line_amount = float(data.get("amount", 0))
        return {
            "DocNumber": data.get("document_id", ""),
            "TxnDate": data.get("date", ""),
            "Line": [
                {
                    "DetailType": "SalesItemLineDetail",
                    "Amount": line_amount,
                    "SalesItemLineDetail": {
                        "ItemRef": {"value": data.get("item_id", "1"), "name": data.get("vendor", "Services")}
                    },
                }
            ],
            "CustomerRef": {"name": data.get("vendor", "Customer")},
        }


class XeroClient:
    def __init__(self, access_token: str, tenant_id: str):
        self.access_token = access_token
        self.tenant_id = tenant_id
        self.base_url = "https://api.xero.com/api.xro/2.0"
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Xero-tenant-id": tenant_id,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def create_invoice(self, invoice_data: dict) -> dict:
        url = f"{self.base_url}/Invoices"
        payload = self._build_invoice_payload(invoice_data)
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, json=payload, headers=self.headers)
        if resp.status_code >= 400:
            logger.error(f"Xero API error {resp.status_code}: {resp.text}")
            resp.raise_for_status()
        return resp.json()

    def _build_invoice_payload(self, data: dict) -> dict:
        line_amount = float(data.get("amount", 0))
        return {
            "Type": "ACCREC",
            "Contact": {"Name": data.get("vendor", "Customer")},
            "Date": data.get("date", ""),
            "DueDate": data.get("due_date", data.get("date", "")),
            "Reference": data.get("document_id", ""),
            "LineItems": [
                {
                    "Description": data.get("description", "Services"),
                    "Quantity": 1.0,
                    "UnitAmount": line_amount,
                    "AccountCode": data.get("account_code", "200"),
                }
            ],
        }
