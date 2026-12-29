"""Safety checks written in plain code, so they never depend on the model."""
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
LINK = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin|github)\.com/\S+|"
                  r"\b[\w-]+\.(?:github\.io|vercel\.app|netlify\.app|me|dev)\b\S*", re.I)
PHONE = re.compile(r"(?<![\w.])(?:\+?\d[\s().-]{0,2}){9,14}\d(?!\w)")


def hide_contacts(text: str) -> str:
    """Take out emails, links and phone numbers before text goes to Gemini, the portal or the database."""
    text = EMAIL.sub("[email hidden]", text)
    text = LINK.sub("[link hidden]", text)
    return PHONE.sub("[phone hidden]", text)


def _facts(text: str) -> set[str]:
    """Every number, email and web address in a text, written one standard way."""
    text = text.lower().replace("**", "")
    text = re.sub(r"(?<=\d),(?=\d)", "", text)          # 20,060 -> 20060
    text = re.sub(r"(?<=\d)\s*(?:st|nd|rd|th)\b", "", text)  # 7th -> 7
    found = set(EMAIL.findall(text))
    text = EMAIL.sub(" ", text)
    for site in re.findall(r"\b(?:[a-z0-9-]+\.)+(?:com|in|org|io|ai|net|co)\b(?:/[\w./-]*)?", text):
        found.add(site.removeprefix("www.").rstrip("/."))
    found.update(n.rstrip(".") for n in re.findall(r"\d+(?:\.\d+)?", text))
    return found


def unsupported_facts(answer: str, allowed_text: str) -> set[str]:
    """Numbers, emails and links in the answer that the allowed text does not contain.

    An empty result means the answer passed the fact check.
    """
    answer = re.sub(r"(?m)^\s*\d+[.)]\s", "", answer)  # list numbers are not facts
    allowed = _facts(allowed_text)
    # A bare site such as alumnx.com is fine when the text has alumnx.com/jobs.
    return {f for f in _facts(answer) if f not in allowed and not any(a.startswith(f + "/") for a in allowed)}
