import io
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
import logging

logger = logging.getLogger("stackwell-backend.integrations.tally")


def generate_tally_voucher_xml(document_id: str, counterparty: str, amount: float, utr_allocated: str) -> str:
    """Generate a single Tally ERP XML voucher."""
    tally_date = datetime.now().strftime("%Y%m%d")
    envelope = ET.Element("ENVELOPE")
    header = ET.SubElement(envelope, "HEADER")
    ET.SubElement(header, "TALLYREQUEST").text = "Import Data"
    body = ET.SubElement(envelope, "BODY")
    import_data = ET.SubElement(body, "IMPORTDATA")
    request_desc = ET.SubElement(import_data, "REQUESTDESC")
    ET.SubElement(request_desc, "REPORTNAME").text = "Vouchers"
    request_data = ET.SubElement(import_data, "REQUESTDATA")
    tally_msg = ET.SubElement(request_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
    voucher = ET.SubElement(tally_msg, "VOUCHER", {"VTYPE": "Receipt", "ACTION": "Create", "OBJVIEW": "Accounting Voucher View"})
    ET.SubElement(voucher, "DATE").text = tally_date
    ET.SubElement(voucher, "VOUCHERTYPENAME").text = "Receipt"
    ET.SubElement(voucher, "REFERENCE").text = document_id
    ET.SubElement(voucher, "NARRATION").text = f"Auto-reconciled via Stackwell Core. UTR: {utr_allocated}. Invoice Ref: {document_id}"
    cr = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
    ET.SubElement(cr, "LEDGERNAME").text = counterparty
    ET.SubElement(cr, "ISDEEMEDPOSITIVE").text = "No"
    ET.SubElement(cr, "AMOUNT").text = f"{amount:.2f}"
    dr = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
    ET.SubElement(dr, "LEDGERNAME").text = "Bank Account (Automated)"
    ET.SubElement(dr, "ISDEEMEDPOSITIVE").text = "Yes"
    ET.SubElement(dr, "AMOUNT").text = f"-{amount:.2f}"
    raw = ET.tostring(envelope, encoding="utf-8")
    return b'<?xml version="1.0" encoding="utf-8"?>\n' + raw.decode("utf-8")


def generate_batch_tally_xml(invoices: list[dict]) -> bytes:
    """Generate a single XML file containing multiple TALLYMESSAGE blocks."""
    tally_date = datetime.now().strftime("%Y%m%d")
    envelope = ET.Element("ENVELOPE")
    header = ET.SubElement(envelope, "HEADER")
    ET.SubElement(header, "TALLYREQUEST").text = "Import Data"
    body = ET.SubElement(envelope, "BODY")
    import_data = ET.SubElement(body, "IMPORTDATA")
    request_desc = ET.SubElement(import_data, "REQUESTDESC")
    ET.SubElement(request_desc, "REPORTNAME").text = "Vouchers"
    request_data = ET.SubElement(import_data, "REQUESTDATA")

    for inv in invoices:
        tally_msg = ET.SubElement(request_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
        voucher = ET.SubElement(tally_msg, "VOUCHER", {"VTYPE": "Receipt", "ACTION": "Create", "OBJVIEW": "Accounting Voucher View"})
        ET.SubElement(voucher, "DATE").text = tally_date
        ET.SubElement(voucher, "VOUCHERTYPENAME").text = "Receipt"
        ET.SubElement(voucher, "REFERENCE").text = inv["document_id"]
        ET.SubElement(voucher, "NARRATION").text = f"Auto-reconciled via Stackwell Core. UTR: {inv.get('utr', 'PENDING')}. Invoice Ref: {inv['document_id']}"
        cr = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
        ET.SubElement(cr, "LEDGERNAME").text = inv["counterparty"]
        ET.SubElement(cr, "ISDEEMEDPOSITIVE").text = "No"
        ET.SubElement(cr, "AMOUNT").text = f"{inv['amount']:.2f}"
        dr = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
        ET.SubElement(dr, "LEDGERNAME").text = "Bank Account (Automated)"
        ET.SubElement(dr, "ISDEEMEDPOSITIVE").text = "Yes"
        ET.SubElement(dr, "AMOUNT").text = f"-{inv['amount']:.2f}"

    raw = ET.tostring(envelope, encoding="utf-8")
    return b'<?xml version="1.0" encoding="utf-8"?>\n' + raw


def generate_batch_zip(invoices: list[dict]) -> bytes:
    """Generate a ZIP file containing individual XML files per invoice."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for inv in invoices:
            xml_content = generate_tally_voucher_xml(
                document_id=inv["document_id"],
                counterparty=inv["counterparty"],
                amount=inv["amount"],
                utr_allocated=inv.get("utr", "PENDING"),
            )
            zf.writestr(f"TALLY_{inv['document_id']}.xml", xml_content)
    buf.seek(0)
    return buf.getvalue()
