"""Builds a made-up resume as a PDF or Word file, in memory."""
import io

from docx import Document

LINES = [
    "Asha Verma", "Hyderabad, India | asha.verma@example.com | +91 98765 43210 | linkedin.com/in/asha-example",
    "EXPERIENCE", "AI Engineering Intern, Sample Mango Labs, January 2026 to December 2026",
    "Built a RAG chatbot with Python, LangGraph and FastAPI that answers questions from 400 documents.",
    "Wrote tests for retrieval quality and cut wrong answers by a third.",
    "PROJECTS", "Resume matcher using LLMs, vector databases and SQL. Deployed with Docker.",
    "SKILLS", "Python, RAG, LangGraph, FastAPI, LLMs, SQL, Docker, Git",
    "EDUCATION", "B.Tech in Computer Science, Sample University, 2022 to 2026",
]


def word() -> bytes:
    doc, out = Document(), io.BytesIO()
    for line in LINES:
        doc.add_paragraph(line)
    doc.save(out)
    return out.getvalue()


def pdf() -> bytes:
    """A small hand-made PDF, so tests need no extra library."""
    text = "BT /F1 10 Tf 40 780 Td 14 TL " + " ".join(f"({line}) Tj T*" for line in LINES) + " ET"
    parts = [
        "<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, places = "%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(out))
        out += f"{number} 0 obj\n{part}\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(parts) + 1}\n0000000000 65535 f \n" + "".join(f"{p:010d} 00000 n \n" for p in places)
    return (out + f"trailer << /Size {len(parts) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF").encode()
