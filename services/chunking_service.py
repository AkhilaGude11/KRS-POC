import re

MAX_CHUNK_SIZE = 700


def chunk_text(text):
    """Split extracted PDF text into semantic chunks for retrieval.

    The algorithm preserves paragraph and sentence boundaries, keeps
    complete sentences together, and overlaps one sentence between
    consecutive chunks when possible.

    Args:
        text (str): Extracted PDF text.

    Returns:
        list: Ordered list of chunk strings.
    """
    if not text or not text.strip():
        return []

    normalized = _normalize_excess_whitespace(text)
    paragraphs = _split_paragraphs(normalized)

    chunks = []
    for paragraph in paragraphs:
        if len(paragraph) <= MAX_CHUNK_SIZE:
            chunks.append(paragraph)
            continue

        sentences = _split_into_sentences(paragraph)
        sentence_units = []
        for sentence in sentences:
            if len(sentence) <= MAX_CHUNK_SIZE:
                sentence_units.append(sentence)
            else:
                sentence_units.extend(_split_long_sentence(sentence, MAX_CHUNK_SIZE))

        chunks.extend(_build_chunks_with_sentence_overlap(sentence_units))

    return chunks


def _normalize_excess_whitespace(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    normalized_lines = []

    for line in lines:
        if not line.strip():
            normalized_lines.append("")
            continue

        indent_match = re.match(r"^(\s*)", line)
        indent = indent_match.group(1)
        content = line[len(indent) :]
        content = re.sub(r"[ \t]{2,}", " ", content).rstrip()
        normalized_lines.append(indent + content)

    normalized_text = "\n".join(normalized_lines)
    normalized_text = re.sub(r"\n{3,}", "\n\n", normalized_text)
    return normalized_text.strip("\n")


def _split_paragraphs(text):
    paragraphs = re.split(r"\n\s*\n+", text)
    return [paragraph.strip() for paragraph in paragraphs if paragraph.strip()]


def _split_into_sentences(paragraph):
    sentences = []
    start = 0
    index = 0
    length = len(paragraph)

    while index < length:
        character = paragraph[index]
        if character in ".!?":
            index += 1
            while index < length and paragraph[index] in '"\')]}':
                index += 1

            if index >= length or paragraph[index].isspace():
                sentence = paragraph[start:index].strip()
                if sentence:
                    sentences.append(sentence)

                while index < length and paragraph[index].isspace():
                    index += 1
                start = index
                continue

        index += 1

    if start < length:
        remaining = paragraph[start:].strip()
        if remaining:
            sentences.append(remaining)

    return sentences


def _split_long_sentence(sentence, max_length):
    words = sentence.split()
    if not words:
        return [sentence]

    segments = []
    current = ""

    for word in words:
        if len(word) > max_length:
            if current:
                segments.append(current)
                current = ""
            segments.extend(_split_long_word(word, max_length))
            continue

        if not current:
            current = word
        elif len(current) + 1 + len(word) <= max_length:
            current = f"{current} {word}"
        else:
            segments.append(current)
            current = word

    if current:
        segments.append(current)

    return segments


def _split_long_word(word, max_length):
    return [word[i : i + max_length] for i in range(0, len(word), max_length)]


def _build_chunks_with_sentence_overlap(sentences):
    chunks = []
    current_chunk = []
    current_length = 0

    for sentence in sentences:
        if not current_chunk:
            current_chunk = [sentence]
            current_length = len(sentence)
            continue

        next_length = current_length + 1 + len(sentence)
        if next_length <= MAX_CHUNK_SIZE:
            current_chunk.append(sentence)
            current_length = next_length
            continue

        chunks.append(" ".join(current_chunk))
        overlap_sentence = current_chunk[-1]
        overlap_length = len(overlap_sentence)

        if overlap_length + 1 + len(sentence) <= MAX_CHUNK_SIZE:
            current_chunk = [overlap_sentence, sentence]
            current_length = overlap_length + 1 + len(sentence)
        else:
            chunks.append(overlap_sentence)
            current_chunk = [sentence]
            current_length = len(sentence)

    if current_chunk:
        chunks.append(" ".join(current_chunk))

    return chunks
