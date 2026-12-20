"""SYNTHETIC one-font-per-line PDFs, for layouts the real fixtures do not have."""


def pdf(*pages):
    """A PDF of the given pages. Each page is a list of lines, top to bottom; a line is a str
    (normal font) or a list of (text, bold) runs. "" is a blank line."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", None,
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    for lines in pages:
        stream = []
        for at, line in enumerate(lines):
            runs = [(line, False)] if isinstance(line, str) else line
            stream.append("BT 1 0 0 1 40 {} Tm".format(800 - 14 * at))
            for text, bold in runs:
                text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                stream.append("/F{} 10 Tf ({}) Tj".format(2 if bold else 1, text))
            stream.append("ET")
        body = "\n".join(stream).encode("cp1252")
        kids.append(len(objects) + 1)
        objects.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 842] /Resources "
                       "<< /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {} 0 R >>".format(
                           len(objects) + 2).encode())
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body))
    objects[1] = "<< /Type /Pages /Kids [{}] /Count {} >>".format(
        " ".join("{} 0 R".format(k) for k in kids), len(kids)).encode()
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, obj)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1, xref)
    return bytes(out)
