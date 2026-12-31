import re

from pydantic import BaseModel


def normalize_review_text(text: str | None = None) -> str:
    if not text:
        return ""

    text = re.sub(
        r"\[wimpLink\b[^\]]*\](.*?)\[/wimpLink\]",
        r"\1",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )

    text = re.sub(r"\[/?wimpLink\b[^\]]*\]", "", text, flags=re.IGNORECASE)

    return text.strip()


class AlbumReview(BaseModel):
    text: str

    def normalized_text(self) -> str:
        return normalize_review_text(self.text)
