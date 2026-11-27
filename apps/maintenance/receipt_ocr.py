import logging
import os
import re
import subprocess
from datetime import datetime

from django.conf import settings

logger = logging.getLogger(__name__)

DECIMAL = r"(\d{1,3}(?:,\d{3})+\.\d{2,3}|\d+\.\d{2,3})(?![\d.])"


def read_receipt_text(image):
    executable = os.environ.get("RECEIPT_TESSERACT")
    if executable or os.name != "nt":
        command = [executable or "tesseract", "stdin", "stdout", "--psm", "6"]
    else:
        command = [
            "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File",
            str(settings.BASE_DIR / "scripts" / "read_vehicle_receipt.ps1"),
        ]
    try:
        result = subprocess.run(
            command, input=image, capture_output=True, check=True, timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Vehicle receipt OCR unavailable (%s).", type(exc).__name__)
        return ""
    return result.stdout.decode("utf-8-sig", errors="replace").strip()[:12000]


def extract_receipt_fields(text, *, fuel):
    def find(pattern):
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        return match.group(1).strip() if match else ""

    amount = r"\b[ \t:()=]*(?:RM|MYR)?[ \t:()=]*" + DECIMAL
    total = (
        find(r"^(?:grand\s+total|total\s+(?:amount(?:\s+paid)?|paid)|amount\s+paid|jumlah\s+bayaran)" + amount)
        or find(r"^(?:total(?:\s+(?:due|sale))?|jumlah)" + amount)
    )
    date_label = find(
        r"\b(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})\b"
    )
    receipt_date = ""
    for date_format in ("%Y-%m-%d", "%d-%m-%Y"):
        try:
            receipt_date = datetime.strptime(date_label.replace("/", "-"), date_format).date().isoformat()
        except ValueError:
            continue
        break

    merchant = find(r"^(?:workshop|station|merchant|bengkel|stesen)[ \t]*:[ \t]*(\S[^\r\n]*)")
    if not merchant:
        merchant = next(
            (
                line.strip() for line in text.splitlines()[:6]
                if re.search(r"\b(?:sdn\.?\s*bhd|petronas|petron|shell|caltex|bhpetrol|bengkel|workshop|automotive)\b", line, re.I)
            ),
            "",
        )

    if fuel:
        litres = find(r"^(?:total[ \t]+)?(?:litres?|liters?|volume|quantity|qty)\b[ \t:()=]*(?:l\b[ \t:()=]*)?" + DECIMAL)
        litres = litres or find(r"\b" + DECIMAL + r"[ \t]*(?:litres?|liters?|l)\b")
        unit_price = find(
            r"^(?:price\s*(?:(?:per\s+|/\s*)(?:litre|liter|l)|\(\s*RM\s*/\s*l\s*\))|unit\s+price|harga\s*/\s*l)"
            r"[ \t:()=]*(?:(?:RM|MYR)(?:[ \t]*/[ \t]*l\b)?)?[ \t:()=]*" + DECIMAL
        )
        fuel_type = find(r"\b(diesel|petrol|ron\s*(?:95|97))\b")
        mileage = find(r"\b(?:vehicle\s+)?(?:mileage|odometer|odo)\s*[:= -]*([\d,]+)")
        time_text = find(
            r"\b(?:refill\s+time|transaction\s+time|time)\s*[:= -]*"
            r"(\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM)?)"
        )
        if not time_text:
            time_text = find(r"\b(\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM)?)\b")
        time_text = re.sub(r"(?i)(\d)(AM|PM)$", r"\1 \2", time_text).upper()
        refill_time = ""
        for time_format in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M:%S %p"):
            try:
                refill_time = datetime.strptime(time_text.upper(), time_format).time().isoformat(timespec="minutes")
            except ValueError:
                continue
            break
        fields = {
            "fuel_station": merchant[:150],
            "refill_date": receipt_date,
            "refill_time": refill_time,
            "litres": litres.replace(",", ""),
            "price_per_litre": unit_price.replace(",", ""),
            "receipt_total": total.replace(",", ""),
            "mileage": mileage.replace(",", ""),
            "fuel_type": ("Diesel" if fuel_type.lower() == "diesel" else "Petrol") if fuel_type else "",
        }
    else:
        service_time = find(
            r"\b(?:service\s+time|time)\s*[:= -]*"
            r"(\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM)?)"
        )
        if not service_time:
            service_time = find(r"\b(\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM)?)\b")
        service_time = re.sub(r"(?i)(\d)(AM|PM)$", r"\1 \2", service_time).upper()
        normalized_service_time = ""
        for time_format in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M:%S %p"):
            try:
                normalized_service_time = datetime.strptime(service_time, time_format).time().isoformat(timespec="minutes")
            except ValueError:
                continue
            break
        fields = {
            "workshop": merchant[:150],
            "service_date": receipt_date,
            "start_time": normalized_service_time,
            "cost": total.replace(",", ""),
        }
        mileage = find(r"\b(?:mileage|odometer|odo)\s*[:=]?[ \t]*(\d[\d,]*)")
        fields["mileage"] = mileage.replace(",", "")
        next_service_mileage = find(
            r"\bnext\s+service\s+(?:mileage|odometer|km|at)\s*[:= -]*([\d,]+)\s*(?:km)?"
        )
        fields["next_service_mileage"] = next_service_mileage.replace(",", "")
    return {name: value for name, value in fields.items() if value}
