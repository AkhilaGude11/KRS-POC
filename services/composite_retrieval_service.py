import re

from services.content_formatting import (
    build_deduplicated_composite_text,
    build_explanation_query,
    clean_table_markdown,
    explanation_topic_boost,
    is_image_focused_query,
    is_mixed_table_text_query,
    is_parameter_value_table,
    item_modality,
    normalize_display_text,
    normalize_for_dedup,
    query_term_overlap,
    segment_overlap_ratio,
    is_table_focused_query,
    table_query_match_score,
)
from services.pinecone_retrieval_service import search_collection, search_image_collection


def _item_dedup_key(item):
    metadata = item.get("metadata") or {}
    modality = metadata.get("modality", "text")
    document = item.get("document", "")

    if modality == "table":
        document = clean_table_markdown(document)
    else:
        document = normalize_display_text(document)

    return (
        modality,
        normalize_for_dedup(document),
        metadata.get("media_path", ""),
    )


def _is_near_duplicate_text(text, seen_texts):
    normalized = normalize_for_dedup(text)
    if not normalized:
        return True

    for seen in seen_texts:
        if normalized == seen:
            return True
        if len(normalized) >= 80 and (normalized in seen or seen in normalized):
            return True
        if len(normalized) >= 80 and len(seen) >= 80:
            if segment_overlap_ratio(normalized, seen) >= 0.82:
                return True

    return False


def _prepare_item_document(item):
    metadata = item.get("metadata") or {}
    modality = metadata.get("modality", "text")
    document = item.get("document", "")

    if modality == "table":
        return clean_table_markdown(document)
    return normalize_display_text(document)


def _format_context_item(item):
    metadata = item.get("metadata") or {}
    modality = metadata.get("modality", "text")
    text = _prepare_item_document(item)

    if modality == "image":
        return f"[Image] {text}"
    if modality == "table":
        return f"[Table]\n{text}"
    return text


def _calibrate_modality_distances(items):
    """
    Normalize distances within each embedding space so OpenCLIP image scores
    can compete with BGE text/table scores in the shared ranking.
    """
    groups = {"image": [], "other": []}
    for item in items:
        modality = (item.get("metadata") or {}).get("modality", "text")
        key = "image" if modality == "image" else "other"
        groups[key].append(item)

    for group in groups.values():
        if not group:
            continue
        if len(group) == 1:
            group[0]["distance"] = 0.0
            continue

        distances = [item["distance"] for item in group]
        dmin = min(distances)
        dmax = max(distances)
        span = dmax - dmin
        if span <= 1e-9:
            for item in group:
                item["distance"] = 0.0
            continue

        for item in group:
            item["distance"] = (item["distance"] - dmin) / span

    return items


def _rerank_by_query(items, query):
    table_focused = is_table_focused_query(query)
    image_focused = is_image_focused_query(query)

    for item in items:
        overlap = query_term_overlap(query, item["document"])
        modality = item.get("metadata", {}).get("modality", "text")
        bonus = overlap * 0.25

        if table_focused and modality == "table":
            metadata = item.get("metadata") or {}
            bonus += 0.12 + table_query_match_score(
                query,
                item["document"],
                metadata.get("table_title"),
            )
            if is_parameter_value_table(item["document"]) and any(
                token in query.lower()
                for token in ("storage choices", "three tier", "tier 1", "tier 2", "tier 3")
            ):
                bonus -= 0.25
        elif table_focused and modality == "text":
            bonus += explanation_topic_boost(query, item["document"])
            if overlap >= 0.25:
                bonus += 0.06
            elif overlap < 0.2 and not is_mixed_table_text_query(query):
                bonus -= 0.04

        if image_focused and modality == "image":
            bonus += 0.35
        elif image_focused and modality != "image":
            bonus -= 0.08

        item["distance"] = max(0.0, item["distance"] - bonus)

    return sorted(items, key=lambda item: item["distance"])


def _should_skip_text_duplicate_of_table(item, table_signatures):
    metadata = item.get("metadata") or {}
    if metadata.get("modality", "text") != "text":
        return False

    text_norm = normalize_for_dedup(item["document"])
    if len(text_norm) < 40:
        return False

    for table_norm in table_signatures:
        if len(table_norm) < 40:
            continue
        if table_norm not in text_norm and text_norm not in table_norm:
            continue

        text_words = set(text_norm.split())
        table_words = set(table_norm.split())
        unique_words = text_words - table_words
        if len(unique_words) >= 8:
            return False
        if len(text_norm) > len(table_norm) * 1.2:
            return False
        return True

    return False


def _select_balanced_items(unique_items, top_k, query):
    if top_k <= 0:
        return []

    tables = [item for item in unique_items if item_modality(item) == "table"]
    texts = [item for item in unique_items if item_modality(item) == "text"]
    images = [item for item in unique_items if item_modality(item) == "image"]
    mixed = is_mixed_table_text_query(query)
    table_focused = is_table_focused_query(query)
    image_focused = is_image_focused_query(query)

    if image_focused and images:
        min_images = min(len(images), max(1, (top_k + 1) // 2))
        selected = []
        for item in images[:min_images]:
            selected.append(item)
        ranked_remaining = sorted(unique_items, key=lambda item: item["distance"])
        for item in ranked_remaining:
            if len(selected) >= top_k:
                break
            if item not in selected:
                selected.append(item)
        return selected[:top_k]

    if not table_focused or (not tables and not texts):
        return unique_items[:top_k]

    min_tables = 1 if tables else 0
    min_texts = 0
    if texts:
        if mixed and top_k >= 3:
            min_texts = min(2, top_k - min_tables)
        elif table_focused and top_k >= 2:
            min_texts = 1

    if min_tables == 0 and min_texts == 0:
        return unique_items[:top_k]

    selected = []
    ranked_tables = sorted(
        tables,
        key=lambda item: table_query_match_score(
            query,
            item.get("document", ""),
            (item.get("metadata") or {}).get("table_title"),
        ),
        reverse=True,
    )
    for item in ranked_tables[:min_tables]:
        selected.append(item)
    for item in texts:
        if len(selected) >= top_k or sum(1 for x in selected if item_modality(x) == "text") >= min_texts:
            break
        if item not in selected:
            selected.append(item)

    ranked_remaining = sorted(unique_items, key=lambda item: item["distance"])
    while len(selected) < top_k:
        added = False
        for item in ranked_remaining:
            if item in selected:
                continue

            table_count = sum(1 for x in selected if item_modality(x) == "table")
            text_count = sum(1 for x in selected if item_modality(x) == "text")
            modality = item_modality(item)

            if mixed and modality == "table" and table_count >= min_tables and text_count < min_texts:
                continue

            selected.append(item)
            added = True
            break

        if not added:
            break

    return selected[:top_k]


def _collect_search_items(query, search_top_k):
    items = []

    for tier in ("Universal", "Enterprise", "Team"):
        for results in (
            search_collection(tier, query, search_top_k),
            search_image_collection(tier, query, search_top_k),
        ):
            documents = results.get("documents", [[]])[0]
            metadatas = results.get("metadatas", [[]])[0]
            distances = results.get("distances", [[]])[0]

            for document, metadata, distance in zip(documents, metadatas, distances):
                items.append(
                    {
                        "document": document,
                        "metadata": metadata,
                        "distance": distance,
                    }
                )

    return items


def composite_retrieval(query, top_k):
    """
    Perform semantic retrieval from all tiers and return merged, deduplicated results
    along with a Composite Context string.
    """
    if is_table_focused_query(query) or is_image_focused_query(query):
        search_top_k = top_k * 4
    else:
        search_top_k = top_k * 2

    all_items = _collect_search_items(query, search_top_k)

    if is_mixed_table_text_query(query):
        explanation_query = build_explanation_query(query)
        if normalize_for_dedup(explanation_query) != normalize_for_dedup(query):
            all_items.extend(
                _collect_search_items(explanation_query, max(top_k * 3, 10))
            )

    all_items = _calibrate_modality_distances(all_items)
    reranked_items = _rerank_by_query(all_items, query)

    seen_keys = set()
    seen_text_signatures = []
    table_signatures = []
    unique_items = []

    for item in reranked_items:
        metadata = item.get("metadata") or {}
        modality = metadata.get("modality", "text")
        prepared_document = _prepare_item_document(item)
        item = {
            **item,
            "document": prepared_document,
        }

        if _should_skip_text_duplicate_of_table(item, table_signatures):
            continue

        key = _item_dedup_key(item)
        if key in seen_keys:
            continue

        if modality in {"text", "table"} and _is_near_duplicate_text(
            prepared_document, seen_text_signatures
        ):
            continue

        seen_keys.add(key)
        seen_text_signatures.append(normalize_for_dedup(prepared_document))
        if modality == "table":
            table_signatures.append(normalize_for_dedup(prepared_document))
        unique_items.append(item)

    if is_image_focused_query(query):
        unique_items.sort(
            key=lambda item: (
                0 if item.get("metadata", {}).get("modality") == "image" else 1,
                item["distance"],
            )
        )
    elif is_table_focused_query(query) and not is_mixed_table_text_query(query):
        unique_items.sort(
            key=lambda item: (
                0 if item.get("metadata", {}).get("modality") == "table" else 1,
                item["distance"],
            )
        )
    else:
        unique_items.sort(key=lambda item: item["distance"])

    unique_items = _select_balanced_items(unique_items, top_k, query)

    composite_context = build_deduplicated_composite_text(
        [_format_context_item(item) for item in unique_items]
    )

    return {
        "items": unique_items,
        "composite_context": composite_context,
    }
