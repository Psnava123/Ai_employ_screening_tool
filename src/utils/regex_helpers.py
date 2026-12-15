import re


def extract_email(text: str) -> str | None:
    """Finds the first email address in the text."""
    pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
    match = re.search(pattern, text)
    return match.group(0) if match else None


def extract_phone(text: str) -> str | None:
    """
    Finds a valid phone number while ignoring dates and 12-digit ID/Aadhaar numbers.
    - 10 digits: accepted as a standard phone number.
    - 11 to 13 digits: accepted ONLY if it starts with '+' or '0'.
    """
    pattern = r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?)\d{3,5}[\s.-]?\d{3,5}"
    bad_prefixes = ("document ref", "ref number", "aadhaar", "passport", "account", "invoice")

    for match in re.finditer(pattern, text):
        cleaned = match.group(0).strip()
        digits_only = re.sub(r"\D", "", cleaned)

        # Check the 25 characters right before the number for non-phone labels
        context_before = text[max(0, match.start() - 25):match.start()].lower()
        if any(label in context_before for label in bad_prefixes):
            continue

        # Standard 10-digit number
        if len(digits_only) == 10:
            return cleaned

        # 11-13 digit numbers must have a '+' country code or leading '0'
        if 11 <= len(digits_only) <= 13 and (cleaned.startswith("+") or digits_only.startswith("0")):
            return cleaned

    return None

def extract_employee_id(text: str) -> str | None:
    """
    Looks for Employee ID, Emp ID, Staff ID, PS ID, Badge Number, or Personnel ID.
    """
    pattern = (
        r"(?:employee\s*id|emp\s*id|staff\s*id|ps\s*id|badge\s*(?:number|no\.?|id)?|personnel\s*id|id\s*no\.?)"
        r"\s*[:#-]?\s*([A-Za-z0-9_-]+)"
    )
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1) if match else None


def extract_employee_id(text: str) -> str | None:
    """
    Looks for labels like 'Employee ID:', 'Emp ID:', 'Staff ID:', or 'PS ID:'
    followed by letters or numbers.
    """
    pattern = r"(?:employee\s*id|emp\s*id|staff\s*id|ps\s*id|id\s*no\.?)\s*[:#-]?\s*([A-Za-z0-9_-]+)"
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1) if match else None


def extract_employee_details(text: str) -> dict:
    """Runs all three finders and returns one clean dictionary."""
    if not text:
        return {
            "email": None,
            "phone": None,
            "employee_id": None,
        }

    return {
        "email": extract_email(text),
        "phone": extract_phone(text),
        "employee_id": extract_employee_id(text),
    }