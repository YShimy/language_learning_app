import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas import ChapterIn
from tests.test_connector import call, mcp_client, rpc  # noqa: F401

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "grammar-sample-akkusativ.json"


def chapter(**over) -> dict:
    base = json.loads(SAMPLE.read_text())
    return {**base, **over}


def test_sample_chapter_is_valid():
    parsed = ChapterIn.model_validate(chapter())
    assert parsed.slug == "akkusativ-direct-object"
    assert sum(b.type == "example" for b in parsed.blocks) >= 6


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: {"slug": "Bad Slug"},
        lambda c: {"when_to_use": "short"},
        lambda c: {"blocks": [b for b in c["blocks"] if b["type"] != "example"]},
        lambda c: {
            "blocks": [
                *c["blocks"],
                {"type": "example", "de": "Ich sehe.", "en": "x", "highlight": "den"},
            ]
        },
        lambda c: {
            "blocks": [*c["blocks"], {"type": "table", "columns": ["a", "b"], "rows": [["1"]]}]
        },
        lambda c: {"blocks": [*c["blocks"], {"type": "nonsense"}]},
    ],
)
def test_invalid_chapters_are_rejected(mutate):
    base = chapter()
    with pytest.raises(ValidationError):
        ChapterIn.model_validate({**base, **mutate(base)})


def test_save_list_get_and_idempotent_resave(client):
    first = client.put("/api/grammar/akkusativ-direct-object", json=chapter())
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True

    again = client.put("/api/grammar/akkusativ-direct-object", json=chapter(title="Akkusativ v2"))
    assert again.json()["created"] is False

    listing = client.get("/api/grammar").json()
    assert [c["slug"] for c in listing] == ["akkusativ-direct-object"]
    assert listing[0]["title"] == "Akkusativ v2"
    assert listing[0]["examples"] == 6

    got = client.get("/api/grammar/akkusativ-direct-object").json()
    assert got["blocks"][0]["type"] == "decision"
    assert client.get("/api/grammar/missing").status_code == 404


def test_put_slug_must_match_body(client):
    r = client.put("/api/grammar/other-slug", json=chapter())
    assert r.status_code == 422


def test_mistake_links_to_chapter_and_unknown_slug_only_warns(client):
    client.put("/api/grammar/akkusativ-direct-object", json=chapter())
    body = {
        "mistakes": [
            {
                "wrong": "Ich sehe der Mann",
                "correct": "Ich sehe den Mann",
                "rule": "masc. akk",
                "chapter": "akkusativ-direct-object",
            },
            {
                "wrong": "Ich habe ein Hund",
                "correct": "Ich habe einen Hund",
                "rule": "masc. akk",
                "chapter": "no-such-chapter",
            },
        ]
    }
    r = client.post("/api/import", json=body)
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["mistakes_created"] == 2  # an unknown slug never fails the save
    assert len(result["warnings"]) == 1 and "no-such-chapter" in result["warnings"][0]

    got = client.get("/api/grammar/akkusativ-direct-object").json()
    assert [m["correct"] for m in got["mistakes"]] == ["Ich sehe den Mann"]

    # Re-saving the chapter keeps the link.
    client.put("/api/grammar/akkusativ-direct-object", json=chapter(title="Again"))
    assert len(client.get("/api/grammar/akkusativ-direct-object").json()["mistakes"]) == 1

    sess = client.get("/api/session", params={"chapter": "akkusativ-direct-object"}).json()
    refs = [e["chapter"] for e in sess["exercises"] if e["chapter"]]
    assert refs and refs[0]["slug"] == "akkusativ-direct-object"


def test_connector_saves_and_lists_chapters(mcp_client):  # noqa: F811
    saved = call(mcp_client, "save_grammar_chapter", chapter=chapter())
    assert saved["created"] is True and saved["slug"] == "akkusativ-direct-object"
    listed = call(mcp_client, "list_grammar_chapters")
    items = listed["result"] if isinstance(listed, dict) else listed
    assert items[0]["slug"] == "akkusativ-direct-object"


def test_connector_rejects_invalid_chapter(mcp_client):  # noqa: F811
    result = rpc(
        mcp_client,
        "tools/call",
        {"name": "save_grammar_chapter", "arguments": {"chapter": chapter(when_to_use="x")}},
    )["result"]
    assert result.get("isError")
