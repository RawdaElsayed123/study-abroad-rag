
import re


def clean_text(text: str) -> str:
    """
    Clean extracted PDF text while preserving numbers,
    punctuation, Arabic text, and paragraph boundaries.
    """

    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Remove invisible characters
    text = text.replace("\u200b", "")
    text = text.replace("\ufeff", "")
    text = text.replace("\u00ad", "")

    # Normalize non-breaking spaces
    text = text.replace("\u00a0", " ")

    # Normalize spaces and tabs without removing line breaks
    text = re.sub(r"[ \t]+", " ", text)

    # Remove spaces before punctuation
    text = re.sub(
        r"[ \t]+([،؛؟,.!?;:])",
        r"\1",
        text
    )

    protected_address_punctuation = set()
    email_pattern = (
        r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
        r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"
    )
    url_pattern = r"(?:https?://|www\.)[^\s<>\"']+"

    for match in re.finditer(email_pattern, text):
        protected_address_punctuation.update(
            index
            for index in range(match.start(), match.end())
            if text[index] in "،؛؟,.!?;:"
        )

    for match in re.finditer(url_pattern, text, flags=re.IGNORECASE):
        end = match.end()
        while end > match.start() and text[end - 1] in "،؛؟,.!?;:":
            end -= 1

        protected_address_punctuation.update(
            index
            for index in range(match.start(), end)
            if text[index] in "،؛؟,.!?;:"
        )

    # Add space after punctuation,
    # except decimal/thousands separators between digits
    text = re.sub(
        r"([،؛؟,.!?;:])(?=\S)",
        lambda match: (
            match.group(1)
            if match.start() in protected_address_punctuation
            or (
                match.group(1) in {",", "."}
                and re.match(r"\d", text[match.end():])
                and match.start() > 0
                and text[match.start() - 1].isdigit()
            )
            else match.group(1) + " "
        ),
        text
    )

    # Add space between Arabic letters and numbers
    text = re.sub(
        r"(?<=[\u0600-\u06FF])(?=\d)",
        " ",
        text
    )

    # Remove excessive empty lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()
