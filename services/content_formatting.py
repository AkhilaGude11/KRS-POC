import re

BOILERPLATE_PATTERNS = [
    re.compile(
        r"QMentisAI Reference Technical Architecture v[\d.]+\s*",
        re.IGNORECASE,
    ),
    re.compile(r"QualiZeal\s*[—\-]\s*Draft for Internal Review", re.IGNORECASE),
    re.compile(r"©\s*\d{4}\s*QualiZeal\.?\s*Internal\.?", re.IGNORECASE),
    re.compile(r"Draft for Internal Review", re.IGNORECASE),
]

SECTION_HEADING_LINE = re.compile(
    r"^\d+\.\d+\s+[A-Za-z][A-Za-z0-9 ,\-/]{2,90}$",
    re.IGNORECASE,
)
SECTION_HEADING_INLINE = re.compile(
    r"^\d+\.\d+\s+[A-Za-z][A-Za-z0-9 ,\-/]{2,90}(?=\s+[a-z])",
    re.IGNORECASE,
)
TABLE_HEADER_INLINE = re.compile(
    r"\bTier\s+Nature\s+Storage\s+Class\s+Retrieval\s+Shape\b\s*",
    re.IGNORECASE,
)
TABLE_TITLE_LINE = re.compile(r"^Table:\s*.+$", re.IGNORECASE | re.MULTILINE)


def normalize_for_dedup(text):
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip().lower())


def normalize_display_text(text):
    if not text:
        return ""

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        lines.append(line)

    cleaned_lines = []
    previous_blank = False
    for line in lines:
        if not line:
            if not previous_blank:
                cleaned_lines.append("")
            previous_blank = True
            continue
        cleaned_lines.append(line)
        previous_blank = False

    return strip_document_boilerplate("\n".join(cleaned_lines).strip())


def strip_document_boilerplate(text):
    if not text:
        return ""

    cleaned = text
    for pattern in BOILERPLATE_PATTERNS:
        cleaned = pattern.sub(" ", cleaned)

    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def strip_heading_noise(text):
    if not text:
        return ""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    filtered_lines = []

    for line in cleaned.split("\n"):
        stripped = line.strip()
        if not stripped:
            filtered_lines.append("")
            continue
        if TABLE_TITLE_LINE.match(stripped):
            continue
        if SECTION_HEADING_LINE.match(stripped) and len(stripped.split()) <= 12:
            continue
        filtered_lines.append(stripped)

    cleaned = "\n".join(filtered_lines)
    cleaned = strip_table_title_prefix(cleaned)

    paragraph_parts = []
    for paragraph in re.split(r"\n\s*\n+", cleaned):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        paragraph = SECTION_HEADING_INLINE.sub("", paragraph).strip()
        if paragraph:
            paragraph_parts.append(paragraph)

    cleaned = "\n\n".join(paragraph_parts)
    cleaned = TABLE_HEADER_INLINE.sub("", cleaned)
    cleaned = re.sub(
        r"\b\d+\.\d+\s+Storage Choices by Tier\b\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def split_text_segments(text):
    if not text:
        return []

    segments = []
    for paragraph in re.split(r"\n\s*\n+", text.strip()):
        paragraph = paragraph.strip()
        if not paragraph:
            continue

        if len(paragraph) <= 240 or paragraph.startswith("|"):
            segments.append(paragraph)
            continue

        sentence_parts = re.split(r"(?<=[.!?])\s+", paragraph)
        buffer = ""
        for sentence in sentence_parts:
            sentence = sentence.strip()
            if not sentence:
                continue
            if buffer:
                buffer = f"{buffer} {sentence}"
            else:
                buffer = sentence
            if len(buffer) >= 180:
                segments.append(buffer.strip())
                buffer = ""
        if buffer:
            segments.append(buffer.strip())

    return segments


def segment_overlap_ratio(left, right):
    left_words = set(left.split())
    right_words = set(right.split())
    if not left_words or not right_words:
        return 0.0

    overlap = len(left_words & right_words)
    return overlap / min(len(left_words), len(right_words))


def is_duplicate_segment(segment, seen_segments):
    normalized = normalize_for_dedup(segment)
    if not normalized:
        return True

    for seen in seen_segments:
        if normalized == seen:
            return True
        if len(normalized) >= 50 and len(seen) >= 50:
            if normalized in seen or seen in normalized:
                return True
            if segment_overlap_ratio(normalized, seen) >= 0.82:
                return True

    return False


def trim_redundant_segment(segment, seen_segments):
    normalized = normalize_for_dedup(segment)
    if not normalized:
        return None

    for seen in seen_segments:
        if len(normalized) >= 40 and normalized in seen:
            return None

        if len(seen) >= 40 and len(normalized) >= 40:
            segment_words = normalized.split()
            seen_words = seen.split()
            match_count = 0
            for left, right in zip(segment_words, seen_words):
                if left == right:
                    match_count += 1
                else:
                    break

            min_overlap = min(10, max(6, len(seen_words) // 3))
            if match_count >= min_overlap:
                original_words = segment.split()
                remainder = " ".join(original_words[match_count:]).strip()
                remainder_norm = normalize_for_dedup(remainder)
                if not remainder_norm or len(remainder_norm) < 25:
                    return None
                if is_duplicate_segment(remainder, seen_segments):
                    return None
                return remainder

    return segment


def deduplicate_text_segments(segments):
    seen_segments = []
    unique_segments = []

    for segment in segments:
        segment = segment.strip()
        if not segment:
            continue

        segment = trim_redundant_segment(segment, seen_segments)
        if not segment:
            continue
        if is_duplicate_segment(segment, seen_segments):
            continue

        seen_segments.append(normalize_for_dedup(segment))
        unique_segments.append(segment)

    return unique_segments


def build_deduplicated_composite_text(texts):
    segments = []

    for text in texts:
        if not text:
            continue

        cleaned = strip_heading_noise(strip_document_boilerplate(text))
        if cleaned.startswith("[Table]") or cleaned.startswith("[Image]"):
            segments.append(cleaned)
            continue

        segments.extend(split_text_segments(cleaned))

    unique_segments = deduplicate_text_segments(segments)
    unique_segments = [
        segment
        for segment in unique_segments
        if normalize_for_dedup(strip_heading_noise(segment))
    ]
    return "\n\n".join(unique_segments)


def clean_table_cell(cell):
    if cell is None:
        return ""
    text = str(cell).replace("\n", " ").replace("\r", " ")
    return re.sub(r"[ \t]+", " ", text).strip()


def normalize_table_rows(rows):
    cleaned_rows = []
    for row in rows:
        if row is None:
            continue
        cells = [clean_table_cell(cell) for cell in row]
        if any(cells):
            cleaned_rows.append(cells)

    if not cleaned_rows:
        return []

    column_count = max(len(row) for row in cleaned_rows)
    normalized_rows = []
    for row in cleaned_rows:
        padded = row + [""] * (column_count - len(row))
        normalized_rows.append(padded[:column_count])

    return normalized_rows


def rows_to_markdown_table(rows):
    normalized_rows = normalize_table_rows(rows)
    if not normalized_rows:
        return ""

    header = "| " + " | ".join(normalized_rows[0]) + " |"
    separator = "| " + " | ".join(["---"] * len(normalized_rows[0])) + " |"
    body = "\n".join(
        "| " + " | ".join(row) + " |" for row in normalized_rows[1:]
    )

    if body:
        markdown = f"{header}\n{separator}\n{body}"
    else:
        markdown = f"{header}\n{separator}"

    return clean_table_markdown(markdown)


def clean_table_markdown(markdown):
    if not markdown:
        return ""

    cleaned_lines = []
    for line in markdown.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [clean_table_cell(cell) for cell in stripped.strip("|").split("|")]
            if not any(cells):
                continue
            if all(set(cell) <= {"-", " "} for cell in cells):
                cleaned_lines.append(stripped)
                continue

        cleaned_lines.append(stripped)

    return "\n".join(cleaned_lines).strip()


def strip_table_title_prefix(content):
    lines = content.split("\n")
    if lines and lines[0].strip().lower().startswith("table:"):
        return "\n".join(lines[1:])
    return content


def trim_empty_edge_columns(rows):
    if not rows:
        return []

    column_count = max(len(row) for row in rows)
    padded_rows = [row + [""] * (column_count - len(row)) for row in rows]

    start = 0
    while start < column_count and all(not row[start] for row in padded_rows):
        start += 1

    end = column_count
    while end > start and all(not row[end - 1] for row in padded_rows):
        end -= 1

    trimmed_rows = [row[start:end] for row in padded_rows]
    return [row for row in trimmed_rows if any(cell for cell in row)]


def make_unique_headers(headers):
    seen = {}
    unique_headers = []

    for index, header in enumerate(headers):
        name = header.strip() or f"Column {index + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name} ({seen[name]})"
        else:
            seen[name] = 0
        unique_headers.append(name)

    return unique_headers


def drop_all_empty_columns(rows):
    if not rows:
        return []

    column_count = max(len(row) for row in rows)
    padded_rows = [row + [""] * (column_count - len(row)) for row in rows]
    keep_indices = [
        index
        for index in range(column_count)
        if any(row[index] for row in padded_rows)
    ]

    if not keep_indices:
        return []

    return [[row[index] for index in keep_indices] for row in padded_rows]


def build_table_display_rows(content):
    rows = drop_all_empty_columns(
        trim_empty_edge_columns(parse_table_to_rows(strip_table_title_prefix(content)))
    )
    if len(rows) < 2:
        return None

    headers = make_unique_headers(rows[0])
    column_count = len(headers)
    data_rows = []

    for row in rows[1:]:
        padded = row + [""] * (column_count - len(row))
        data_rows.append(padded[:column_count])

    if not data_rows:
        return None

    return headers, data_rows


def parse_table_to_rows(content):
    if not content:
        return []

    content = strip_table_title_prefix(content)
    markdown_rows = []
    for line in content.split("\n"):
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            continue

        cells = [clean_table_cell(cell) for cell in stripped.strip("|").split("|")]
        if all(set(cell) <= {"-", " "} for cell in cells):
            continue
        if any(cells):
            markdown_rows.append(cells)

    if len(markdown_rows) >= 2:
        return normalize_table_rows(markdown_rows)

    tab_rows = []
    for line in content.split("\n"):
        if "\t" not in line:
            continue
        cells = [clean_table_cell(cell) for cell in line.split("\t")]
        if any(cells):
            tab_rows.append(cells)

    if len(tab_rows) >= 2:
        return normalize_table_rows(tab_rows)

    return normalize_table_rows(markdown_rows)


def query_term_overlap(query, text):
    query_norm = normalize_for_dedup(query)
    text_norm = normalize_for_dedup(text)
    if not query_norm or not text_norm:
        return 0.0

    stop_words = {"what", "given", "from", "that", "this", "with", "about", "into"}
    query_words = [
        word
        for word in re.findall(r"[a-z0-9]+", query_norm)
        if len(word) > 2 and word not in stop_words
    ]
    if not query_words:
        return 0.0

    matches = sum(1 for word in query_words if word in text_norm)
    return matches / len(query_words)


def is_table_focused_query(query):
    query_lower = query.lower()
    return "table" in query_lower or "tabular" in query_lower


def is_image_focused_query(query):
    query_lower = query.lower()
    image_signals = (
        "image",
        "images",
        "picture",
        "pictures",
        "photo",
        "photos",
        "diagram",
        "diagrams",
        "figure",
        "figures",
        "screenshot",
        "chart",
        "charts",
        "illustration",
    )
    return any(signal in query_lower for signal in image_signals)


def is_parameter_value_table(text):
    normalized = normalize_for_dedup(text)
    if not normalized:
        return False
    has_parameter_value = "parameter" in normalized and "value" in normalized
    has_tier_rows = any(token in normalized for token in ("tier 1", "tier 2", "tier 3"))
    has_tier_columns = all(
        token in normalized
        for token in ("tier", "nature", "storage class", "retrieval shape")
    )
    return has_parameter_value and not has_tier_rows and not has_tier_columns


def table_query_match_score(query, document, table_title=None):
    query_norm = normalize_for_dedup(query)
    text_norm = normalize_for_dedup(f"{table_title or ''} {document}")
    if not query_norm or not text_norm:
        return 0.0

    score = query_term_overlap(query, f"{table_title or ''} {document}")

    tier_query = any(
        token in query_norm
        for token in (
            "storage choices",
            "storage choice",
            "three tier",
            "tier 1",
            "tier 2",
            "tier 3",
        )
    )
    if tier_query:
        if "storage choices" in text_norm or "storage choice" in text_norm:
            score += 0.35
        if all(token in text_norm for token in ("tier", "nature", "storage class")):
            score += 0.25
        if any(token in text_norm for token in ("tier 1", "tier 2", "tier 3")):
            score += 0.15
        if is_parameter_value_table(document):
            score -= 0.45

    if table_title:
        title_norm = normalize_for_dedup(table_title)
        for phrase in re.findall(r"[a-z0-9 ]{4,40}", query_norm):
            phrase = phrase.strip()
            if len(phrase) >= 8 and phrase in title_norm:
                score += 0.2

    return score


def is_mixed_table_text_query(query):
    if not is_table_focused_query(query):
        return False

    query_lower = query.lower()
    explanation_signals = (
        "what are",
        "what is",
        "explain",
        "describe",
        "how does",
        "how do",
        "three tier",
        "3 tier",
        "tier 1",
        "tier 2",
        "tier 3",
        "architecture",
        "overview",
        "and the",
    )
    return any(signal in query_lower for signal in explanation_signals)


def build_explanation_query(query):
    text = query.strip()
    lowered = text.lower()
    split_markers = (
        " and the storage choices",
        " given in the table",
        " in the table",
        " from the table",
    )

    for marker in split_markers:
        index = lowered.find(marker)
        if index != -1:
            text = text[:index]
            break

    text = re.sub(r"\btable\b.*$", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" ,?.")
    return text or query


def explanation_topic_boost(query, document):
    query_lower = query.lower()
    if not any(token in query_lower for token in ("tier", "three", "architecture")):
        return 0.0

    text_norm = normalize_for_dedup(document)
    tier_signals = (
        "tier 1",
        "tier 2",
        "tier 3",
        "three tier",
        "universal",
        "enterprise",
        "team intelligence",
        "knowledge architecture",
        "curated",
        "slow changing",
    )
    hits = sum(1 for signal in tier_signals if signal in text_norm)
    return min(0.16, hits * 0.04)


def item_modality(item):
    metadata = item.get("metadata") or {}
    return item.get("modality") or metadata.get("modality", "text")
