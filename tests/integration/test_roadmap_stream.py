"""
Integration tests for POST /roadmap/stream — the SSE hybrid streaming endpoint.

Verifies that the route emits per-token events followed by a final structured
`result` event built from the same post-processing pipeline used by the
non-streaming /roadmap/ route.
"""
import json


VALID_REQUEST = {
    "skill_gaps": ["scikit-learn", "PyTorch", "Statistics"],
    "target_role": "Machine Learning Engineer",
    "timeline_weeks": 4,
}


def _full_roadmap_json(num_weeks: int = 4) -> str:
    milestones = [
        {
            "week": i + 1,
            "focus": f"Focus week {i + 1}",
            "skills": ["scikit-learn"] if i < 2 else ["PyTorch"],
            "resources": [f"Resource {i + 1}"],
            "deliverable": f"Deliverable for week {i + 1}",
        }
        for i in range(num_weeks)
    ]
    return json.dumps({
        "milestones": milestones,
        "summary": "Four-week journey from ML basics to a deployable project.",
        "tips": ["Code daily", "Build in public"],
    })


def _parse_sse(raw: str) -> list[tuple[str, dict]]:
    """Parse an SSE byte stream into a list of (event, data) tuples."""
    events: list[tuple[str, dict]] = []
    for frame in raw.split("\n\n"):
        if not frame.strip():
            continue
        event_name = ""
        data_line = ""
        for line in frame.splitlines():
            if line.startswith("event:"):
                event_name = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data_line = line[len("data:"):].strip()
        events.append((event_name, json.loads(data_line)))
    return events


def test_roadmap_stream_emits_tokens_then_result(client, fake_ai):
    """
    Chunked LLM output should arrive as sequential `token` events; once the
    stream closes, the post-processed RoadmapResponse arrives as a `result`
    event with the right shape.
    """
    full_json = _full_roadmap_json(4)
    # Split arbitrarily so multiple `token` events are emitted.
    chunks = [full_json[i:i + 40] for i in range(0, len(full_json), 40)]
    fake_ai.queue_stream(*chunks)

    res = client.post("/roadmap/stream", json=VALID_REQUEST)

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse(res.text)
    token_events = [(name, data) for name, data in events if name == "token"]
    result_events = [(name, data) for name, data in events if name == "result"]

    # Tokens arrived in order and reconstruct the original JSON.
    assert len(token_events) == len(chunks)
    assert "".join(t["text"] for _, t in token_events) == full_json

    # Exactly one structured result event.
    assert len(result_events) == 1
    result = result_events[0][1]
    assert result["target_role"] == VALID_REQUEST["target_role"]
    assert result["timeline_weeks"] == VALID_REQUEST["timeline_weeks"]
    assert len(result["milestones"]) == 4
    assert result["milestones"][0]["week"] == 1
    assert result["summary"].startswith("Four-week")
    # include_meta default = False → llm_meta omitted.
    assert result.get("llm_meta") is None


def test_roadmap_stream_include_meta_attaches_llm_meta(client, fake_ai):
    """When ?include_meta=true, the result event carries llm_meta."""
    fake_ai.queue_stream(_full_roadmap_json(4))

    res = client.post("/roadmap/stream?include_meta=true", json=VALID_REQUEST)

    assert res.status_code == 200
    events = _parse_sse(res.text)
    result = next(data for name, data in events if name == "result")
    assert result["llm_meta"] is not None
    assert result["llm_meta"]["model"] == "fake-model"

# ─── Error event paths ──────────────────────────────────────────────────────

def test_roadmap_stream_value_error_emits_error_event_400(client, fake_ai):
    """
    If the streaming pipeline raises ValueError (e.g. a safety-block from the
    LLM provider, or a JSON parse failure), the endpoint must emit a single
    SSE `error` event with code=400 instead of `result`. HTTP status stays 200
    because the response has already started streaming.
    """
    # FakeAIClient.stream raises whatever is on .raises before yielding.
    fake_ai.raises = ValueError("Prompt was blocked by safety filters.")

    res = client.post("/roadmap/stream", json=VALID_REQUEST)
    assert res.status_code == 200

    events = _parse_sse(res.text)
    assert any(name == "error" and data["code"] == 400 for name, data in events)
    # No result event should be emitted on the error path.
    assert not any(name == "result" for name, _ in events)


def test_roadmap_stream_generic_error_emits_error_event_500(client, fake_ai):
    """Non-ValueError exceptions yield code=500 with a generic detail string."""
    fake_ai.raises = RuntimeError("provider exploded")

    res = client.post("/roadmap/stream", json=VALID_REQUEST)
    assert res.status_code == 200

    events = _parse_sse(res.text)
    error_events = [(name, data) for name, data in events if name == "error"]
    assert len(error_events) == 1
    assert error_events[0][1]["code"] == 500
    assert error_events[0][1]["detail"] == "Roadmap streaming failed"


# ─── ?save_html=true side-effect on streaming ──────────────────────────────

def test_roadmap_stream_save_html_writes_file_and_surfaces_path(
    client, fake_ai, tmp_path, monkeypatch
):
    """
    With ?save_html=true on the streaming endpoint, after the LLM stream
    completes the helper writes an HTML file under reports/ and the path is
    surfaced on the `result` event's payload as `html_report_path`.
    """
    monkeypatch.setattr(
        "app.utils.report_writer.DEFAULT_REPORTS_DIR", tmp_path
    )
    fake_ai.queue_stream(_full_roadmap_json(4))

    res = client.post("/roadmap/stream?save_html=true", json=VALID_REQUEST)
    assert res.status_code == 200

    events = _parse_sse(res.text)
    result = next(data for name, data in events if name == "result")
    assert result["html_report_path"] is not None

    saved = tmp_path / result["html_report_path"].rsplit("/", 1)[-1]
    assert saved.exists()
    assert "<h1>Machine Learning Engineer</h1>" in saved.read_text("utf-8")


def test_roadmap_stream_default_does_not_write_html(
    client, fake_ai, tmp_path, monkeypatch
):
    """Without the flag, no file is written and html_report_path stays None."""
    monkeypatch.setattr(
        "app.utils.report_writer.DEFAULT_REPORTS_DIR", tmp_path
    )
    fake_ai.queue_stream(_full_roadmap_json(4))

    res = client.post("/roadmap/stream", json=VALID_REQUEST)
    assert res.status_code == 200

    events = _parse_sse(res.text)
    result = next(data for name, data in events if name == "result")
    assert result["html_report_path"] is None
    assert list(tmp_path.iterdir()) == []
