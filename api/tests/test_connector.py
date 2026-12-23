"""The MCP endpoint, called the way Claude's connector client calls it:
JSON-RPC over POST /mcp (no trailing slash), answered as Server-Sent Events."""

import json

import pytest

from tests.conftest import CONNECTOR_KEY

HEADERS = {
    "content-type": "application/json",
    "accept": "application/json, text/event-stream",
    "authorization": f"Bearer {CONNECTOR_KEY}",
}


def rpc(client, method, params=None, headers=HEADERS):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    r = client.post("/mcp", json=body, headers=headers)
    assert r.status_code == 200, r.text
    data = next(line[5:] for line in r.text.splitlines() if line.startswith("data:"))
    return json.loads(data)


def call(client, tool, **arguments):
    result = rpc(client, "tools/call", {"name": tool, "arguments": arguments})["result"]
    assert not result.get("isError"), result
    if "structuredContent" in result:
        return result["structuredContent"]
    return json.loads(result["content"][0]["text"])


@pytest.fixture
def mcp_client(anon):
    return anon


def test_lists_tools(mcp_client):
    tools = {t["name"] for t in rpc(mcp_client, "tools/list")["result"]["tools"]}
    assert tools == {
        "get_today_plan",
        "get_due_reviews",
        "save_session",
        "save_grammar_chapter",
        "save_grammar_practice",
        "save_unit",
        "get_course",
        "list_grammar_chapters",
        "search_words",
        "get_progress",
        "get_mission",
        "finish_mission",
        "save_mission",
        "save_dialogue",
    }


def test_requires_a_key(mcp_client):
    r = mcp_client.post("/mcp", json={}, headers={**HEADERS, "authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_oauth_discovery_is_404_not_401(mcp_client):
    assert mcp_client.get("/.well-known/oauth-authorization-server").status_code == 404


def test_rejects_unknown_host(mcp_client):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    r = mcp_client.post("/mcp", json=body, headers={**HEADERS, "host": "evil.example"})
    assert r.status_code == 421


def test_save_session_then_plan(mcp_client):
    saved = call(
        mcp_client,
        "save_session",
        words=[{"article": "die", "lemma": "Katze", "plural": "Katzen", "translation": "cat"}],
        mistakes=[
            {"wrong": "Ich bin 20 Jahre.", "correct": "Ich bin 20 Jahre alt.", "rule": "alt"}
        ],
    )
    assert (saved["words_created"], saved["mistakes_created"]) == (1, 1)

    call(
        mcp_client,
        "save_session",
        mistakes=[{"wrong": "Ich bin 20 Jahre.", "correct": "Ich bin 20 Jahre alt."}],
    )

    plan = call(mcp_client, "get_today_plan")
    assert plan["due_now"] == 2
    assert plan["frequent_mistakes"][0]["times"] == 2
    assert plan["frequent_mistakes"][0]["rule"] == "alt"  # kept when the repeat had none

    found = call(mcp_client, "search_words", query="cat")["result"]
    assert found == [{"article": "die", "lemma": "Katze", "plural": "Katzen", "translation": "cat"}]


def test_invalid_word_is_a_tool_error(mcp_client):
    result = rpc(
        mcp_client,
        "tools/call",
        {"name": "save_session", "arguments": {"words": [{"lemma": "x", "translation": ""}]}},
    )["result"]
    assert result["isError"]


def test_progress_counts_reviews(mcp_client, client):
    call(client, "save_session", words=[{"lemma": "gehen", "translation": "to go"}])
    card = client.get("/api/reviews/due").json()[0]
    client.post(f"/api/reviews/word/{card['id']}", json={"grade": 2})
    days = call(client, "get_progress", days=7)["days"]
    assert days[-1]["reviews"] == 1 and days[-1]["passed"] == 0
