from __future__ import annotations

import pytest

from app.services.document_service import DocumentError, extract_text, retrieve_relevant_text


def test_extract_text_file():
    assert extract_text("traffic.txt", b"Evening traffic is busiest near the bridge.").startswith("Evening traffic")


def test_retrieval_prefers_relevant_paragraphs():
    text = "\n".join(["Road design affects safety.", "Average traffic volume rises in the evening near the bridge.", "The report recommends improved signage."])
    selected = retrieve_relevant_text("What happens to evening traffic volume?", text)
    assert "Average traffic volume" in selected
    assert "Road design" not in selected


def test_document_size_is_limited():
    with pytest.raises(DocumentError, match="8 MB"):
        extract_text("notes.txt", b"x" * (8 * 1024 * 1024 + 1))


def test_unsupported_document_type_has_clear_error():
    with pytest.raises(DocumentError, match="PDF, DOCX, or TXT"):
        extract_text("table.csv", b"a,b\n1,2\n")
