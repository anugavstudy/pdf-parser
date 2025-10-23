import pdfplumber
import os
import re
import pandas as pd


pdf_dir = "statements"  # Folder containing PDFs
THRESHOLD = 20000.0     # High balance threshold (₹)


def safe_parse_amount(amount_str):
    """Convert extracted amount string like '24,680.32' to float 24680.32."""
    if not amount_str:
        return None
    cleaned = amount_str.replace(',', '').strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_credit_card_statement(pdf_path):
    data = {}
    try:
        with pdfplumber.open(pdf_path) as pdf:
            text = "\n".join(page.extract_text() for page in pdf.pages if page.extract_text())

        # Card Member
        member_match = re.search(r"Card Member:\s*(.*)", text)
        if member_match:
            data["Card Member"] = member_match.group(1).strip()

        # Card Number (last 4 digits)
        card_match = re.search(r"Card Number:\s*.*(\d{4})", text)
        if card_match:
            data["Card Last 4"] = card_match.group(1)

        # Card Variant
        variant_match = re.search(r"Card Variant:\s*(.*)", text)
        if variant_match:
            data["Card Variant"] = variant_match.group(1).strip()

        # Statement Period
        period_match = re.search(r"Statement Period:\s*(.*)", text)
        if period_match:
            data["Statement Period"] = period_match.group(1).strip()

        # Payment Due Date
        due_match = re.search(r"Payment Due Date:\s*(.*)", text)
        if due_match:
            data["Payment Due Date"] = due_match.group(1).strip()

        # Total Amount Due / Balance
        balance_match = re.search(r"(?:Total Amount Due|New Balance):\s*₹?\s*([\d,]+\.\d{2})", text)
        balance_value = None
        if balance_match:
            balance_value = safe_parse_amount(balance_match.group(1))
            data["Balance To Be Paid (raw)"] = balance_match.group(1).strip()
            data["Balance To Be Paid"] = balance_value
        else:
            data["Balance To Be Paid"] = None

        # High Balance Flag
        high_balance_flag = False
        if balance_value is not None:
            high_balance_flag = balance_value > THRESHOLD
        data["High Balance Flag"] = high_balance_flag

        # Customer Identification Number (Fraud check)
        cin_match = re.search(r"Customer Identification Number:\s*(\S+)", text)
        fraud_flag = False
        if cin_match:
            data["Customer ID"] = cin_match.group(1).strip()
        else:
            data["Customer ID"] = None
            fraud_flag = True
        data["Fraud Flag"] = fraud_flag

        # Risk Scoring
        risk_points = 0
        if high_balance_flag:
            risk_points += 1
        if fraud_flag:
            risk_points += 2

        if risk_points == 0:
            severity = "Low"
        elif risk_points == 1:
            severity = "Medium"
        else:
            severity = "High"

        data["Risk Points"] = risk_points
        data["Risk Severity"] = severity

        return data

    except Exception as e:
        print(f"Error parsing {pdf_path}: {e}")
        return {}


pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith(".pdf")]
all_data = []

for pdf_file in pdf_files:
    path = os.path.join(pdf_dir, pdf_file)
    parsed_data = parse_credit_card_statement(path)
    if parsed_data:
        parsed_data["source_file"] = pdf_file
        all_data.append(parsed_data)

print(f"Parsed {len(all_data)} statements.\n")

high_risk = [d for d in all_data if d.get("Risk Severity") == "High"]
if high_risk:
    print("High Risk Statements:")
    for d in high_risk:
        print(f"- {d.get('source_file')}: Card Member: {d.get('Card Member','-')} | Risk Points: {d.get('Risk Points')} | Note: {'Missing Customer ID' if d.get('Fraud Flag') else 'High Balance'}")
else:
    print("No high risk statements.")

df = pd.DataFrame(all_data)
df.to_csv("parsed_statements_with_risk.csv", index=False)
print("\nSaved parsed_statements_with_risk.csv")
