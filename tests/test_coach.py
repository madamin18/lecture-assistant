"""Habits tab: the coach's tool loop, plans and check-ins, the progress file, calendar reminders,
and the book search. Fake embedder and fake AI client, so no API key or model download."""
import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import books
import coach
import config
from conftest import FakeClient, FakeEmbedder, make_rag, status_error

TODAY = date(2026, 12, 17)  # a Thursday
PLAN_ARGS = {"goal": "Review lectures", "habit": "Read one page of notes",
             "cue": "after dinner", "duration_minutes": 5, "time_of_day": "8:30",
             "days": ["fr", "MO", "XX"], "citations": ["Self Help, Chapter IX"]}


class ToolClient(FakeClient):
    """Like FakeClient, but a scripted result may be a whole message (e.g. with tool calls)."""

    def create(self, model, messages, stream=False, **kwargs):
        self.calls.append({"model": model, "messages": list(messages), **kwargs})
        queue = self.script.get(model)
        result = queue.pop(0) if queue else self.default
        if isinstance(result, Exception):
            raise result
        msg = result if isinstance(result, SimpleNamespace) else SimpleNamespace(
            content=result, tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def tool_call(name, args, call_id="c1"):
    return SimpleNamespace(id=call_id, type="function", function=SimpleNamespace(
        name=name, arguments=json.dumps(args)))


def calls(*tool_calls):
    return SimpleNamespace(content=None, tool_calls=list(tool_calls))


BOOK_CHUNKS = [
    {"book": "Talks to Teachers", "where": "VIII. The Laws Of Habit",
     "text": "Habits form in the nervous system; start new habits with a strong initiative."},
    {"book": "Self Help", "where": "Chapter IX",
     "text": "Perseverance and patient effort matter more than genius."},
    {"book": "Meditations", "where": "The Second Book",
     "text": "Begin the morning by saying to thyself: I shall meet the busy-body and the arrogant."},
]
for _c in BOOK_CHUNKS:
    _c["cite"] = books.cite_tag(_c)


def make_books():
    embedder = FakeEmbedder()
    return books.BookSearch(BOOK_CHUNKS, books.embed(BOOK_CHUNKS, embedder), embedder)


def make_coach(client):
    return coach.Coach(make_rag(client=client), make_books())


@pytest.fixture(autouse=True)
def low_threshold(monkeypatch):
    monkeypatch.setattr(config, "BOOK_MIN_SCORE", 0.3)  # bag-of-words scores are lower than e5's


def active_plan(progress=None):
    progress = progress or coach.new_progress()
    plan = coach.add_plan(progress, coach.check_plan(PLAN_ARGS))
    coach.set_status(progress, plan["id"], "active")
    return progress, plan


# ---------- plans ----------
def test_plan_is_cleaned_up():
    plan = coach.check_plan(PLAN_ARGS)
    assert plan["time_of_day"] == "08:30"
    assert plan["days"] == ["MO", "FR"]  # week order, unknown days dropped


@pytest.mark.parametrize("change", [{"time_of_day": "25:00"}, {"time_of_day": "evening"},
                                    {"days": []}, {"days": ["XX"]}, {"duration_minutes": 0},
                                    {"duration_minutes": "a while"}, {"habit": " "}])
def test_bad_plans_are_sent_back_to_the_model(change):
    with pytest.raises(ValueError):
        coach.check_plan({**PLAN_ARGS, **change})


def test_only_approval_activates_a_plan_and_it_is_logged():
    progress = coach.new_progress()
    plan = coach.add_plan(progress, coach.check_plan(PLAN_ARGS))
    assert plan["status"] == "pending"
    with pytest.raises(ValueError, match="approved"):
        coach.add_checkin(progress, plan["id"], True, "", TODAY.isoformat())
    coach.set_status(progress, plan["id"], "active")
    assert [(e["action"], e["approved"]) for e in progress["log"]] == [
        ("propose_plan", False), ("approve_plan", True)]


def test_stats_streak_and_skip_reasons():
    progress, plan = active_plan()
    pid = plan["id"]
    for days_ago, done, note in [(40, False, "too old"), (4, True, ""), (3, False, "tired"),
                                 (2, True, ""), (1, True, ""), (0, True, "")]:
        coach.add_checkin(progress, pid, done, note, (TODAY - timedelta(days=days_ago)).isoformat())
    coach.add_checkin(progress, pid, True, "", TODAY.isoformat())  # same day: replaces
    s = coach.stats(progress, pid, TODAY)
    assert (s["checkins"], s["done"], s["current_streak"]) == (5, 4, 3)
    assert s["adherence"] == 0.8 and s["skip_notes"] == ["tired"]


# ---------- progress file ----------
def test_progress_file_round_trip():
    progress, plan = active_plan()
    coach.add_checkin(progress, plan["id"], False, "rain", TODAY.isoformat())
    restored = coach.from_json(coach.to_json(progress))
    assert restored["plans"] == progress["plans"]
    assert restored["checkins"] == progress["checkins"]
    assert coach.add_plan(restored, coach.check_plan(PLAN_ARGS))["id"] == plan["id"] + 1


@pytest.mark.parametrize("text", ["not json", "[]", '{"plans": []}',
                                  '{"format": "lecture-assistant-habits", "plans": [{"id": 1}]}'])
def test_other_files_are_not_restored(text):
    with pytest.raises(ValueError):
        coach.from_json(text)


# ---------- calendar ----------
def test_calendar_reminder():
    _, plan = active_plan()
    ics = coach.plan_to_ics({**plan, "cue": "after dinner, at my desk; " + "x" * 120},
                            "Asia/Seoul", TODAY)
    assert "DTSTART;TZID=Asia/Seoul:20261218T083000" in ics  # Friday, the next plan day
    assert "DTEND;TZID=Asia/Seoul:20261218T083500" in ics
    assert "RRULE:FREQ=WEEKLY;BYDAY=MO,FR" in ics and "TRIGGER:-PT5M" in ics
    assert "after dinner\\, at my desk\\;" in ics.replace("\r\n ", "")
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))


# ---------- citations and search ----------
def test_book_citations_become_badges_other_brackets_stay():
    text = "Start small [Self Help, Chapter IX]. See [1] and [Meditations, The Second Book; " \
           "Self Help, Chapter IX]."
    out = coach.badge_citations(text, ["Self Help", "Meditations"])
    assert ":violet-badge[Self Help, Chapter IX]" in out
    assert ":violet-badge[Meditations, The Second Book] :violet-badge[Self Help, Chapter IX]" in out
    assert "See [1]" in out


def test_book_search_finds_the_right_book():
    out = make_books().search("How do habits form in the nervous system?", k=2)
    assert out["results"][0]["book"] == "Talks to Teachers" and out["confident"]
    assert not make_books().search("kimchi fried rice recipe")["confident"]


def test_gutenberg_chapters_and_passages(tmp_path):
    body = "\n".join(["*** START OF THE PROJECT GUTENBERG EBOOK X ***", "", "CHAPTER IX.", "",
                      "word " * 300, "", "*** END OF THE PROJECT GUTENBERG EBOOK X ***",
                      "license text"])
    path = tmp_path / "Self Help - Samuel Smiles.txt"
    path.write_text(body)
    records = books.read_notes(path)
    assert [(r["book"], r["where"]) for r in records] == [("Self Help", "Chapter IX")]
    assert "license" not in records[0]["text"]
    assert len(books.split_passages(records[0], size=220, overlap=40)) == 2


# ---------- the coach's tool loop ----------
def test_coach_searches_then_proposes_a_pending_plan():
    client = ToolClient({"m1": [
        calls(tool_call("search_books", {"query": "habit"})),
        calls(tool_call("propose_plan", PLAN_ARGS)),
        "Saved! Press Approve [Talks to Teachers, VIII. The Laws Of Habit]."]})
    progress, info = coach.new_progress(), {}
    text, sources = make_coach(client).run(progress, [], "help me read daily", TODAY, info=info)
    assert text.startswith("Saved!") and info["model"] == "m1"
    assert info["tools"] == ["search_books", "propose_plan"] and info["proposed"] == [1]
    assert [p["status"] for p in progress["plans"]] == ["pending"]  # never active by itself
    assert sources and all("cite" in s for s in sources)
    tool_msg = json.loads(client.calls[1]["messages"][-1]["content"])
    assert tool_msg["results"][0]["cite"] and "confident" in tool_msg
    assert client.calls[0]["tools"] == coach.TOOLS
    assert "Today is 2026-12-17 (Thursday)" in client.calls[0]["messages"][0]["content"]


def test_bad_tool_arguments_go_back_to_the_model():
    client = ToolClient({"m1": [calls(tool_call("propose_plan", {**PLAN_ARGS, "days": []})),
                                calls(tool_call("log_checkin", {"plan_id": 7, "done": True})),
                                "Fixed"]})
    progress = coach.new_progress()
    text, _ = make_coach(client).run(progress, [], "hi", TODAY)
    assert text == "Fixed" and progress["plans"] == []
    assert "error" in json.loads(client.calls[1]["messages"][-1]["content"])
    assert "no plan 7" in client.calls[2]["messages"][-1]["content"]


def test_checkin_tool_and_no_future_days():
    progress, plan = active_plan()
    future = (TODAY + timedelta(days=1)).isoformat()
    client = ToolClient({"m1": [
        calls(tool_call("log_checkin", {"plan_id": plan["id"], "done": True, "day": future})),
        calls(tool_call("log_checkin", {"plan_id": plan["id"], "done": False, "note": "tired"})),
        "Logged"]})
    make_coach(client).run(progress, [], "skipped today", TODAY)
    assert progress["checkins"] == [{"plan_id": plan["id"], "day": TODAY.isoformat(),
                                     "done": False, "note": "tired"}]


def test_coach_falls_back_and_keeps_the_model_that_answered():
    client = ToolClient({"m1": [status_error(503)],
                         "m2": [calls(tool_call("list_plans", {})), "Done"]})
    info = {}
    text, _ = make_coach(client).run(coach.new_progress(), [], "hi", TODAY, info=info)
    assert text == "Done" and info["model"] == "m2"
    assert [c["model"] for c in client.calls] == ["m1", "m2", "m2"]
    assert info["failed"] == [["m1", "overloaded"]]


def test_busy_and_stuck():
    busy = ToolClient({"m1": [status_error(503)] * 2, "m2": [status_error(503)] * 2})
    info = {}
    assert make_coach(busy).run(coach.new_progress(), [], "hi", TODAY, info=info)[0] is None
    assert info["problem"] == "busy"
    loop = ToolClient(default=calls(tool_call("list_plans", {})))
    info = {}
    assert make_coach(loop).run(coach.new_progress(), [], "hi", TODAY, info=info)[0] is None
    assert info["problem"] == "stuck" and len(loop.calls) == config.COACH_MAX_TOOL_ROUNDS


def test_complete_skips_empty_replies():
    client = ToolClient({"m1": [SimpleNamespace(content="  ", tool_calls=None)]}, default="ok")
    info = {}
    assert make_rag(client=client).complete([{"role": "user", "content": "x"}], info).content \
        == "ok"
    assert info["model"] == "m2"


# ---------- research articles ----------
ARTICLE_CHUNKS = BOOK_CHUNKS + [
    {"book": "Singh et al. 2024", "where": "Discussion", "kind": "article",
     "title": "Time to form a habit", "text": "Habits form in a median of two months of daily "
     "repetition; habits form faster with morning routines."},
    {"book": "Big Book", "where": "Chapter I", "text": "habits habits habits form form form one"},
    {"book": "Big Book", "where": "Chapter II", "text": "habits habits form form form two"},
    {"book": "Big Book", "where": "Chapter III", "text": "habits habits form form form three"},
]
for _c in ARTICLE_CHUNKS:
    _c["cite"] = books.cite_tag(_c)
CATALOGUE = {"Singh et al. 2024": {"kind": "article", "title": "Time to form a habit",
                                   "journal": "Healthcare", "year": "2024"}}


def article_search():
    embedder = FakeEmbedder()
    return books.BookSearch(ARTICLE_CHUNKS, books.embed(ARTICLE_CHUNKS, embedder), embedder,
                            CATALOGUE)


def test_articles_are_searched_separately_and_one_source_cant_fill_the_list():
    out = article_search().search("how do habits form", k=3, k_articles=1)
    kinds = [r.get("kind", "book") for r in out["results"]]
    assert kinds == ["book", "book", "book", "article"]
    assert sum(r["book"] == "Big Book" for r in out["results"]) <= config.BOOK_MAX_PER_SOURCE


def test_coach_sees_articles_with_journal_and_year():
    client = ToolClient({"m1": [calls(tool_call("search_books", {"query": "habits form"})),
                                "ok"]})
    coach.Coach(make_rag(client=client), article_search()).run(
        coach.new_progress(), [], "how long?", TODAY)
    system = client.calls[0]["messages"][0]["content"]
    assert "Singh et al. 2024 (Time to form a habit, Healthcare)" in system
    assert "Big Book" in system.split("Research articles:")[0]
    passages = json.loads(client.calls[1]["messages"][-1]["content"])["results"]
    article = next(p for p in passages if p["kind"] == "article")
    assert (article["journal"], article["year"], article["cite"]) == (
        "Healthcare", "2024", "Singh et al. 2024, Discussion")


def test_article_section_numbers_are_dropped_from_citations(tmp_path):
    path = tmp_path / "Singh et al. 2024 - Time to form.md"
    path.write_text("# Abstract\nHabits take time to form, often weeks.\n\n"
                    "# 4.1. Discussion\nForming habits took a median of two months.\n")
    assert [r["where"] for r in books.read_notes(path)] == ["Abstract", "Discussion"]
