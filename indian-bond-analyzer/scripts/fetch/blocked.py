"""Recognise a CAPTCHA, challenge, block or login page served with status 200.

Detection only: nothing here or elsewhere tries to get past such a page.
"""

import re

# A page this small has no real content beside a challenge or CAPTCHA widget.
SMALL = 20 * 1024
BLOCK_TITLE = re.compile(r"(just a moment|access denied|attention required|captcha|"
                         r"request rejected|security check|are you (a )?(human|robot)|"
                         r"verify (that )?you are|403 ([-:] )?forbidden|access to this page has been denied|"
                         r"pardon our interruption)")
SITE_SUFFIX = re.compile(r"\s+[|\u2013\u2014-]\s+")
LOGIN_TITLE = re.compile(r"\b(log ?in|log-in|sign ?in|sign-in)\b")
# A password box, or the mobile number / OTP box of a password-less sign-in.
LOGIN_FIELD = re.compile(r"type\s*=\s*[\"']?(password|tel\b)|<input[^<>]*(otp|mobile)")
SMALL_PAGE_MARKERS = ("_incapsula_resource", "incapsula incident id", "cf_chl_opt",
                      "cf-browser-verification", "cf-challenge", "g-recaptcha", "h-captcha",
                      "cf-turnstile",
                      "hcaptcha.com/1/api.js")


def is_blocked(headers, body):
    if headers.get("cf-mitigated") == "challenge":
        return True
    encoding = "utf-16" if body[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    text = body.decode(encoding, "replace").lstrip("\ufeff \t\r\n")
    if not text.startswith("<"):
        return False  # not HTML, for example a PDF
    text = text.lower()
    found = re.search(r"<title[^<>]*>([^<]*)", text[:200000])
    title = " ".join(found.group(1).split()) if found else ""
    small = len(body) < SMALL
    # "Access Denied | SiteName": the block phrase is the whole title once the site name goes.
    words = SITE_SUFFIX.split(title)[0].rstrip(" .!\u2026")
    if BLOCK_TITLE.match(title) and (small or BLOCK_TITLE.fullmatch(words)):
        return True
    if LOGIN_TITLE.search(title) and LOGIN_FIELD.search(text):
        return True
    if not small:
        return False
    if any(marker in text for marker in SMALL_PAGE_MARKERS):
        return True
    # reCAPTCHA v3 (api.js?render=<key>) is invisible and sits on ordinary pages.
    scripts = re.findall(r"recaptcha/api\.js(\?render=(?!explicit|onload)[^\"'&]+)?", text)
    return bool(scripts) and (not all(scripts) or _visible_length(text) < 200)


def _visible_length(text):
    text = re.sub(r"(?s)<(script|style|title)\b.*?</\1>", " ", text)
    return len(" ".join(re.sub(r"<[^<>]*>", " ", text).split()))
