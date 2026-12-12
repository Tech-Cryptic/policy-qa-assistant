from dataclasses import dataclass
from pathlib import Path
import re

SECTION_RE = re.compile(r"^## (\d+)\. (.+)$")


@dataclass
class Chunk:
    doc_id: str      # e.g. "04_business_travel_policy"
    doc_title: str   # e.g. "Business Travel Policy"
    section: str     # e.g. "4"  (a string, not a number)
    heading: str     # e.g. "Accommodation"
    text: str        # the section's text, exactly as written


def load_chunks(folder: str) -> list[Chunk]:
    chunks = []

    for path in sorted(Path(folder).glob("*.md")):    # every .md file, in order
        doc_id = path.stem                             # filename without ".md"
        lines = path.read_text(encoding="utf-8").splitlines()

        doc_title = ""
        current = None                                 # the box we're holding

        for line in lines:
            if line.startswith("# "):
                doc_title = line[2:]  # TODO 1: set doc_title to this line without its first 2 characters

            m = SECTION_RE.match(line)
            if m:
                # TODO 2: if current is not None, strip its text and put it on the shelf
                if current is not None:
                    current.text = current.text.strip()
                    chunks.append(current)

                # TODO 3: open a new box
                current = Chunk(doc_id, doc_title, m.group(1), m.group(2), "")
            elif current is not None:
                current.text += line + "\n"

        # TODO 5: after the loop, do the same as TODO 2 for the last box
        if current is not None:
            current.text = current.text.strip()
            chunks.append(current)

    return chunks


if __name__ == "__main__":
    chunks = load_chunks("data/policies")
    print(len(chunks), "chunks")
    for c in chunks:
        print(c.doc_id, c.section, c.heading)
    # print(chunks[0].text) Just for testing, to see the text of the first chunk