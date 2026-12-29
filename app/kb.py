"""Tool 1: search the Knowledge Base.

The document is small (about 5,000 words), so there is no vector database.
We cut it into sections at each heading and rank the sections with BM25,
a standard keyword-ranking formula. The planner in agent.py adds related
search words, so "how much does it cost" also finds the section on fees.
"""
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

DOCUMENT = Path(__file__).parent / "knowledge" / "knowledge_base.md"

STOP_WORDS = set(
    "a an and any are as at be by can could did do does for from get give has have how i if in is it "
    "its me my of on or our please should tell than that the their them there they this to up us was "
    "we were what when where which who will with would you your about alumnx ai labs lab know want "
    "need like more much many some also just so am im hi hello".split()
)

# Words people use, mapped to the word the document uses.
SAME_MEANING = {
    "cost": "fee", "price": "fee", "pricing": "fee", "charge": "fee", "pay": "fee", "amount": "fee",
    "ceo": "founder", "owner": "founder", "teacher": "instructor",
    "trainer": "instructor", "teach": "instructor", "address": "office", "located": "office",
    "location": "office", "course": "program", "bootcamp": "program", "syllabus": "curriculum",
    "topic": "curriculum", "timing": "session", "schedule": "session", "class": "session",
    "alumni": "story", "placed": "story", "testimonial": "story", "review": "story",
    "reward": "prize", "win": "prize", "phone": "contact", "call": "contact", "email": "contact",
    "fresher": "student", "beginner": "student", "resume": "job", "opening": "job",
}


@dataclass
class Section:
    id: str      # "S12"
    title: str   # "3.1 AI FDE Accelerator > How the week works"
    text: str


def stem(w: str) -> str:
    """Cut common endings so 'programs' and 'program', or 'guaranteed' and 'guarantee', match."""
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    for ending, shortest in (("ing", 4), ("ed", 4), ("s", 3)):
        if w.endswith(ending) and len(w) - len(ending) >= shortest and not w.endswith("ss"):
            w = w[: -len(ending)]
            break
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


_same = {stem(k): stem(v) for k, v in SAME_MEANING.items()}


def words(text: str) -> list[str]:
    """The words that matter in a text, in their short form."""
    stems = [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP_WORDS]
    return [_same.get(w, w) for w in stems]


def load_sections() -> list[Section]:
    """Cut the document at every heading. Each section keeps its parent headings."""
    sections: list[Section] = []
    path: list[str] = []
    body: list[str] = []

    def save():
        text = "\n".join(body).strip()
        if text:
            sections.append(Section(f"S{len(sections) + 1}", " > ".join(path) or "Cover page", text))

    for line in DOCUMENT.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"^(#+)\s+(.*)$", line)
        if heading:
            save()
            body = []
            level = len(heading.group(1))
            title = re.sub(r"\s+", " ", heading.group(2).replace("*", "")).strip()
            path = path[: level - 1] + [title]
        else:
            body.append(line)
    save()
    return sections


SECTIONS = load_sections()
FULL_TEXT = "\n\n".join(f"[{s.id}] {s.title}\n{s.text}" for s in SECTIONS)



def pieces(section: Section) -> list[str]:
    """Split a long section at its paragraphs, bullets and table rows, about 700 characters each."""
    parts = [""]
    for block in re.split(r"\n+", section.text):
        if len(parts[-1]) + len(block) > 700 and parts[-1]:
            parts.append("")
        parts[-1] += block + "\n"
    return parts


# We search small pieces, because a precise match gets lost in a long section.
# We return the whole section, because the answer often needs the lines around the match.
# A heading says what a section is about, so its words are added to every piece.
_pieces = [
    (section, Counter(words(section.title) + words(piece)))
    for section in SECTIONS
    for piece in pieces(section)
]
_bags = [bag for _, bag in _pieces]
_average = sum(sum(bag.values()) for bag in _bags) / len(_bags)


def rarity(word: str) -> float:
    n = sum(1 for bag in _bags if word in bag)
    return math.log(1 + (len(_bags) - n + 0.5) / (n + 0.5))


def search(query: str, top: int = 6) -> list[tuple[Section, float]]:
    """Return the best sections with their scores, highest first."""
    best: dict[str, tuple[Section, float]] = {}
    for section, bag in _pieces:
        length, score = sum(bag.values()), 0.0
        for w in set(words(query)):
            count = bag.get(w, 0)
            if count:
                score += rarity(w) * count * 2.5 / (count + 1.5 * (0.25 + 0.75 * length / _average))
        if score > best.get(section.id, (section, 0.0))[1]:
            best[section.id] = (section, score)
    return sorted(best.values(), key=lambda pair: -pair[1])[:top]


def coverage(query: str, text: str) -> float:
    """How much of the question, 0 to 1, a text talks about. Rare words weigh more."""
    asked, present = set(words(query)), set(words(text))
    total = sum(rarity(w) for w in asked)
    return sum(rarity(w) for w in asked & present) / total if total else 0.0
