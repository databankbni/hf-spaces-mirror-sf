import xml.etree.ElementTree as ET
from datetime import datetime
import logging

logger = logging.getLogger("stackwell-backend.tally_service")

def generate_tally_voucher_xml(document_id: str, counterparty: str, amount: float, utr_allocated: str) -> str:
    """
    Compiles a reconciled transaction entry into a valid Tally ERP / TallyPrime 
    Accounting XML voucher payload schema.
    """
    logger.info(f"Compiling accounting XML token for document: {document_id}")
    
    # Format today's date to match Tally's expected internal registry layout (YYYYMMDD)
    tally_date = datetime.now().strftime("%Y%m%d")
    
    # Build Root Structure
    envelope = ET.Element("ENVELOPE")
    
    header = ET.SubElement(envelope, "HEADER")
    tally_request = ET.SubElement(header, "TALLYREQUEST")
    tally_request.text = "Import Data"
    
    body = ET.SubElement(envelope, "BODY")
    import_data = ET.SubElement(body, "IMPORTDATA")
    
    request_desc = ET.SubElement(import_data, "REQUESTDESC")
    report_name = ET.SubElement(request_desc, "REPORTNAME")
    report_name.text = "Vouchers"
    
    request_data = ET.SubElement(import_data, "REQUESTDATA")
    tally_msg = ET.SubElement(request_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
    
    # 1. Open Voucher Node (Accounting Journal / Receipt type)
    voucher = ET.SubElement(tally_msg, "VOUCHER", {
        "VTYPE": "Receipt", 
        "ACTION": "Create",
        "OBJVIEW": "Accounting Voucher View"
    })
    
    # 2. Structural Header Fields
    ET.SubElement(voucher, "DATE").text = tally_date
    ET.SubElement(voucher, "VOUCHERTYPENAME").text = "Receipt"
    ET.SubElement(voucher, "REFERENCE").text = document_id
    ET.SubElement(voucher, "NARRATION").text = f"Auto-reconciled via Stackwell Core. UTR: {utr_allocated}. Invoice Ref: {document_id}"
    
    # 3. Credit Entry Ledger (The Counterparty paying us)
    all_ledger_entries_cr = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
    ET.SubElement(all_ledger_entries_cr, "LEDGERNAME").text = counterparty
    ET.SubElement(all_ledger_entries_cr, "ISDEEMEDPOSITIVE").text = "No" # Credit
    ET.SubElement(all_ledger_entries_cr, "AMOUNT").text = f"{amount:.2f}"
    
    # 4. Debit Entry Ledger (Our Bank receiving the funds)
    all_ledger_entries_dr = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
    ET.SubElement(all_ledger_entries_dr, "LEDGERNAME").text = "Bank Account (Automated)"
    ET.SubElement(all_ledger_entries_dr, "ISDEEMEDPOSITIVE").text = "Yes" # Debit
    ET.SubElement(all_ledger_entries_dr, "AMOUNT").text = f"-{amount:.2f}" # Tally expects Debits as negative strings in standard XML imports
    
    # Convert tree element map to clean output string format
    raw_xml = ET.tostring(envelope, encoding="utf-8")
    formatted_xml = b'<?xml version="1.0" encoding="utf-8"?>\n' + raw_xml
    
    logger.info(f"Tally ledger schema compilation successful for {document_id}.")
    return formatted_xml.decode("utf-8")
