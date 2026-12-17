"""The habit coach behind the Habits tab: an AI model with tools, run in a loop, plus the
visitor's plans and check-ins.

Tools the model can call
  search_books   the books and research articles (books.py); advice must come from them
  propose_plan   saves a plan as PENDING; only the visitor's Approve button activates it
  log_checkin    "done" / "skipped" for a day
  get_progress   adherence, streak and skip reasons for a plan
  list_plans     the visitor's plans and their status

The model can never activate a plan or create a reminder: only the Approve button in the UI does,
and every action goes into progress["log"] with whether the visitor approved it.

A visitor's progress is a plain dict kept in their browser tab (st.session_state), never on the
server: the site is shared by everyone, and Streamlit Cloud wipes its disk on restart. The tab
saves and restores it as a JSON file (to_json / from_json). No Streamlit in this module, so it
can be tested without it.
"""
import json
import re
from datetime import date, datetime, timedelta, timezone

import config
import rag as rag_module

DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
STATUSES = ("pending", "active", "rejected", "done")
FORMAT = "lecture-assistant-habits"
FORMAT_VERSION = 1

SYSTEM_PROMPT = """You are the Habit Coach on a study website. You help the user turn ideas from
the classic books and research articles listed below into small, concrete habits, and you follow
up on their progress.

Rules
1. Before giving any advice, call search_books. Write the query in English (the sources are in
   English). Base advice only on what it returns: passages from books (kind "book") and from
   peer-reviewed research articles (kind "article", with journal and year).
2. Cite every piece of advice with the passage's tag in square brackets, copied exactly from its
   "cite" field, e.g. [Self Help, Chapter IX] or [Singh et al. 2024, Discussion]. Never invent
   quotes, chapters, findings, numbers or sources. Paraphrase; do not copy long passages.
   When an article supports a book's advice, give both: the idea from the book, then the
   research evidence ("A 2024 meta-analysis found ... [Singh et al. 2024, Results]"). Report
   findings as the article states them, without overstating them.
3. If search_books returns confident=false, or the passages don't cover the question, say plainly
   that your sources don't cover it. You may then ask a clarifying question.
4. Plans: suggest ONE small habit at a time, with a cue (when/where), a short duration, a time of
   day (HH:MM, 24-hour) and days. Start smaller than the user asks for. Only when the user
   agrees, call propose_plan, then tell them to press Approve above the chat. Never say a plan is
   active or a reminder is set before they approve it.
5. When the user reports how a day went, call log_checkin (active plans only). For a weekly
   review, call get_progress for each active plan, look at adherence and skip reasons, then
   suggest keep / make it easier / change it, with a citation.
6. Be warm and brief. No guilt, shame or pressure. Missing days is normal.
7. You are not a therapist or doctor. If the user mentions serious distress, health problems or
   thoughts of self-harm, respond with care, encourage them to reach out to a professional or
   someone they trust, and do not coach habits in that moment.
8. Answer in {language}. Keep book titles and citation tags in English.

Today is {today} ({weekday}).
Books: {books}.
Research articles: {articles}.
The user's plans: {plans}"""

TOOLS = [
    {"type": "function", "function": {
        "name": "search_books",
        "description": "Search the books and research articles. Returns passages, each with a "
                       "'cite' tag to cite; articles also give their journal and year.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "What to look for, in plain English"}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "propose_plan",
        "description": "Save a habit plan as PENDING. The user must press Approve before it "
                       "becomes active.",
        "parameters": {"type": "object", "properties": {
            "goal": {"type": "string"},
            "habit": {"type": "string", "description": "The small action, e.g. 'Read one page'"},
            "cue": {"type": "string", "description": "When/where, e.g. 'right after dinner'"},
            "duration_minutes": {"type": "integer"},
            "time_of_day": {"type": "string", "description": "HH:MM, 24-hour"},
            "days": {"type": "array", "items": {"type": "string", "enum": DAYS}},
            "citations": {"type": "array", "items": {"type": "string"},
                          "description": "cite tags from search_books"},
            "note": {"type": "string", "description": "Optional: how to grow the habit later"}},
            "required": ["goal", "habit", "cue", "duration_minutes", "time_of_day", "days",
                         "citations"]}}},
    {"type": "function", "function": {
        "name": "log_checkin",
        "description": "Record whether the user did an active habit today (or on a given day).",
        "parameters": {"type": "object", "properties": {
            "plan_id": {"type": "integer"}, "done": {"type": "boolean"},
            "note": {"type": "string", "description": "Why it was skipped, or how it went"},
            "day": {"type": "string", "description": "YYYY-MM-DD, default today"}},
            "required": ["plan_id", "done"]}}},
    {"type": "function", "function": {
        "name": "get_progress",
        "description": "Adherence, streak and skip reasons for a plan over the last 28 days.",
        "parameters": {"type": "object", "properties": {"plan_id": {"type": "integer"}},
                       "required": ["plan_id"]}}},
    {"type": "function", "function": {
        "name": "list_plans",
        "description": "The user's plans with their status (pending, active, rejected, done).",
        "parameters": {"type": "object", "properties": {}}}},
]


# ---------- the visitor's progress: plans, check-ins, action log ----------
def new_progress() -> dict:
    return {"format": FORMAT, "version": FORMAT_VERSION, "next_id": 1,
            "plans": [], "checkins": [], "log": []}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log(progress: dict, action: str, detail: dict, approved: bool):
    """The action log: what was done, and whether the visitor approved it (the model never can)."""
    progress["log"].append({"at": _now(), "action": action, "detail": detail,
                            "approved": approved})
    del progress["log"][:-200]  # keep the file small


def find_plan(progress: dict, plan_id) -> dict | None:
    return next((p for p in progress["plans"] if p["id"] == plan_id), None)


def plans(progress: dict, status: str | None = None) -> list:
    return [p for p in progress["plans"] if status is None or p["status"] == status]


def _text(args: dict, key: str, required: bool = True, limit: int = 200) -> str:
    value = str(args.get(key) or "").strip()[:limit]
    if required and not value:
        raise ValueError(f"'{key}' is missing")
    return value


def check_plan(args: dict) -> dict:
    """A plan from the model's propose_plan arguments, cleaned up. Raises ValueError (sent back to
    the model so it can fix the call) if a field is wrong."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(args.get("time_of_day", "")))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError("time_of_day must be HH:MM, 24-hour, e.g. 07:30")
    days = [d for d in DAYS if d in {str(x).upper() for x in args.get("days") or []}]
    if not days:
        raise ValueError(f"days must list some of {DAYS}")
    try:
        minutes = int(args.get("duration_minutes"))
    except (TypeError, ValueError):
        raise ValueError("duration_minutes must be a whole number") from None
    if not 1 <= minutes <= 240:
        raise ValueError("duration_minutes must be between 1 and 240")
    citations = args.get("citations") or []
    if isinstance(citations, str):
        citations = [citations]
    return {"goal": _text(args, "goal"), "habit": _text(args, "habit"), "cue": _text(args, "cue"),
            "duration_minutes": minutes,
            "time_of_day": f"{int(m.group(1)):02d}:{m.group(2)}", "days": days,
            "citations": [str(c).strip()[:120] for c in citations if str(c).strip()][:5],
            "note": _text(args, "note", required=False, limit=300)}


def add_plan(progress: dict, plan: dict) -> dict:
    """Save a checked plan (see check_plan) as pending."""
    plan = {"id": progress["next_id"], "created": _now(), **plan, "status": "pending"}
    progress["next_id"] += 1
    progress["plans"].append(plan)
    log(progress, "propose_plan", {"plan_id": plan["id"]}, approved=False)
    return plan


def set_status(progress: dict, plan_id: int, status: str):
    """Approve ("active"), reject, or finish a plan: only ever called from the visitor's buttons."""
    plan = find_plan(progress, plan_id)
    if plan is None or status not in STATUSES:
        raise ValueError(f"no plan {plan_id}" if plan is None else f"bad status {status}")
    plan["status"] = status
    log(progress, {"active": "approve_plan", "rejected": "reject_plan"}.get(status, status),
        {"plan_id": plan_id}, approved=True)


def add_checkin(progress: dict, plan_id: int, done: bool, note: str, day: str):
    """One check-in per plan and day; a new one for the same day replaces it."""
    plan = find_plan(progress, plan_id)
    if plan is None:
        raise ValueError(f"no plan {plan_id}")
    if plan["status"] != "active":
        raise ValueError(f"plan {plan_id} is {plan['status']}, not active: it must be approved")
    date.fromisoformat(day)  # ValueError if not YYYY-MM-DD
    progress["checkins"] = [c for c in progress["checkins"]
                            if not (c["plan_id"] == plan_id and c["day"] == day)]
    progress["checkins"].append({"plan_id": plan_id, "day": day, "done": bool(done),
                                 "note": str(note or "").strip()[:300]})
    progress["checkins"].sort(key=lambda c: (c["plan_id"], c["day"]))


def checkins(progress: dict, plan_id: int, today: date, last_days: int = 28) -> list:
    since = (today - timedelta(days=last_days - 1)).isoformat()
    return [c for c in progress["checkins"]
            if c["plan_id"] == plan_id and since <= c["day"] <= today.isoformat()]


def stats(progress: dict, plan_id: int, today: date, last_days: int = 28) -> dict:
    """Adherence over the last `last_days` days, the current streak of done check-ins, and the
    latest reasons for skipping."""
    items = checkins(progress, plan_id, today, last_days)
    done = sum(c["done"] for c in items)
    streak = 0
    for c in reversed(items):
        if not c["done"]:
            break
        streak += 1
    return {"plan_id": plan_id, "checkins": len(items), "done": done,
            "skipped": len(items) - done,
            "adherence": round(done / len(items), 2) if items else None,
            "current_streak": streak,
            "skip_notes": [c["note"] for c in items if not c["done"] and c["note"]][-5:]}


def to_json(progress: dict) -> str:
    return json.dumps(progress, ensure_ascii=False, indent=1)


def from_json(text: str | bytes) -> dict:
    """A progress file saved by to_json. Raises ValueError if it isn't one."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ValueError("not a JSON file") from e
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("not a habits progress file")
    progress = new_progress()
    try:
        for p in data.get("plans", []):
            plan = {"id": int(p["id"]), "created": str(p.get("created", "")),
                    **check_plan(p), "status": p["status"]}
            if plan["status"] not in STATUSES:
                raise ValueError(f"bad status {plan['status']}")
            progress["plans"].append(plan)
        ids = {p["id"] for p in progress["plans"]}
        for c in data.get("checkins", []):
            date.fromisoformat(c["day"])
            if int(c["plan_id"]) in ids:
                progress["checkins"].append({"plan_id": int(c["plan_id"]), "day": c["day"],
                                             "done": bool(c["done"]),
                                             "note": str(c.get("note", ""))[:300]})
        progress["log"] = [e for e in data.get("log", []) if isinstance(e, dict)][-200:]
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"damaged progress file ({e})") from e
    progress["next_id"] = max(ids, default=0) + 1
    return progress


# ---------- calendar reminder ----------
def _escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def _fold(line: str) -> str:
    """iCalendar lines longer than 75 bytes continue on the next line after a space."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 74:
            out.append(cur)
            cur = " "
        cur += ch
    return "\r\n".join(out + [cur])


def plan_to_ics(plan: dict, tz: str, today: date) -> str:
    """An approved plan as a weekly repeating calendar event with a reminder 5 minutes before.
    Imports into Google Calendar, Apple Calendar, Outlook, Samsung Calendar."""
    hh, mm = (int(x) for x in plan["time_of_day"].split(":"))
    # First event: the next of the plan's days, from tomorrow (so it isn't already past).
    first = today + timedelta(days=1)
    while DAYS[first.weekday()] not in plan["days"]:
        first += timedelta(days=1)
    start = datetime.combine(first, datetime.min.time()).replace(hour=hh, minute=mm)
    end = start + timedelta(minutes=plan["duration_minutes"])
    fmt = "%Y%m%dT%H%M%S"
    description = (f"Cue: {plan['cue']}\nGoal: {plan['goal']}\n"
                   f"From the books: {'; '.join(plan['citations'])}")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Lecture Notes Assistant//Habits//EN",
        "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
        f"UID:habit-{plan['id']}-{plan['created'].replace(':', '')}@lecture-assistant",
        f"DTSTAMP:{datetime.now(timezone.utc).strftime(fmt)}Z",
        f"DTSTART;TZID={tz}:{start.strftime(fmt)}",
        f"DTEND;TZID={tz}:{end.strftime(fmt)}",
        f"RRULE:FREQ=WEEKLY;BYDAY={','.join(plan['days'])}",
        f"SUMMARY:{_escape('Habit: ' + plan['habit'])}",
        f"DESCRIPTION:{_escape(description)}",
        "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_escape(plan['habit'])}",
        "TRIGGER:-PT5M", "END:VALARM", "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


# ---------- citations ----------
def badge_citations(answer: str, books: list) -> str:
    """Markdown with each [Book, Chapter] citation as a badge, like the slides' [L03 slide 14].
    Only brackets that start with a book's name, so other brackets stay as they are."""
    names = tuple(b.lower() for b in books)

    def badge(m):
        tags = [t.strip() for t in m.group(1).split(";")]
        if not all(t.lower().startswith(names) for t in tags):
            return m.group(0)
        return " ".join(f":violet-badge[{t.replace(']', '')}]" for t in tags)
    return re.sub(r"\[([^\[\]\n]{3,160})\]", badge, answer)


def cited_passages(answer: str, sources: list) -> list:
    """The passages the answer cites (one per tag), in the order they were found."""
    out, seen = [], set()
    for s in sources:
        if s["cite"] in answer and s["cite"] not in seen:
            seen.add(s["cite"])
            out.append(s)
    return out


# ---------- the coach ----------
def _assistant_message(msg) -> dict:
    """The model's reply as a plain message for the next request. Keeps only the standard fields
    (and Gemini's "extra_content", which holds the thought signature its tool calls need)."""
    out = {"role": "assistant", "content": msg.content}
    calls = getattr(msg, "tool_calls", None) or []
    if calls:
        out["tool_calls"] = []
        for call in calls:
            d = call.model_dump(exclude_none=True) if hasattr(call, "model_dump") else {
                "id": call.id, "type": "function",
                "function": {"name": call.function.name, "arguments": call.function.arguments}}
            out["tool_calls"].append({k: v for k, v in d.items()
                                      if k in ("id", "type", "function", "extra_content")})
    return out


class Coach:
    """llm: a rag.SlideRAG (for its AI providers and model fallback); books: a books.BookSearch.
    Both are shared by every visitor; the visitor's own state is passed in to run()."""

    def __init__(self, llm, books):
        self.llm, self.books = llm, books

    def system_message(self, progress: dict, today: date, user_text: str) -> dict:
        listed = [f"#{p['id']} {p['habit']} ({p['status']}, {p['time_of_day']} "
                  f"{' '.join(p['days'])}, {p['duration_minutes']} min)"
                  for p in progress["plans"] if p["status"] in ("pending", "active")]
        return {"role": "system", "content": SYSTEM_PROMPT.format(
            language=rag_module.LANGUAGE_NAMES[rag_module.language(user_text)],
            today=today.isoformat(), weekday=today.strftime("%A"),
            books=", ".join(self.books.names("book")) or "none",
            articles="; ".join(
                f"{name} ({self.books.catalogue.get(name, {}).get('title', '')[:70]}, "
                f"{self.books.catalogue.get(name, {}).get('journal', '')})"
                for name in self.books.names("article")) or "none",
            plans="; ".join(listed) or "none yet")}

    def _passage(self, r: dict) -> dict:
        """A search result as the model sees it."""
        out = {"cite": r["cite"], "kind": r.get("kind", "book")}
        if out["kind"] == "article":
            info = self.books.catalogue.get(r["book"], {})
            out.update(title=info.get("title", ""), journal=info.get("journal", ""),
                       year=info.get("year", ""))
        return {**out, "text": r["text"][:1200]}

    def _tool(self, name: str, args: dict, progress: dict, today: date, turn: dict):
        if name == "search_books":
            out = self.books.search(str(args.get("query", "")))
            turn["sources"] += [r for r in out["results"]
                                if r["cite"] not in {s["cite"] for s in turn["sources"]}]
            return {"confident": out["confident"], "best_score": out["best"],
                    "results": [self._passage(r) for r in out["results"]]}
        if name == "propose_plan":
            plan = add_plan(progress, check_plan(args))
            turn["proposed"].append(plan["id"])
            return {"plan_id": plan["id"], "status": "pending",
                    "message": "Saved. The user must press Approve to activate it."}
        if name == "log_checkin":
            day = str(args.get("day") or today.isoformat())
            if day > today.isoformat():
                raise ValueError("can't check in for a future day")
            add_checkin(progress, int(args["plan_id"]), bool(args["done"]),
                        args.get("note", ""), day)
            log(progress, "log_checkin", {"plan_id": int(args["plan_id"]), "day": day},
                approved=False)
            return {"ok": True, "progress": stats(progress, int(args["plan_id"]), today)}
        if name == "get_progress":
            plan = find_plan(progress, int(args["plan_id"]))
            if plan is None:
                raise ValueError(f"no plan {args['plan_id']}")
            return {"plan": plan, "progress": stats(progress, plan["id"], today)}
        if name == "list_plans":
            return [{"id": p["id"], "habit": p["habit"], "status": p["status"],
                     "time": p["time_of_day"], "days": p["days"]} for p in progress["plans"]]
        raise ValueError(f"unknown tool {name}")

    def run(self, progress: dict, history: list, text: str, today: date,
            model: str | None = None, info: dict | None = None):
        """One user message. history = earlier [{"role", "content"}] (text only). Changes
        `progress` in place (proposed plans, check-ins). Returns (answer, sources); answer is None
        when every model was busy (info["problem"] = "busy") or it ran out of steps ("stuck").
        info gets: model (that answered), failed, tools (names called), proposed (plan ids)."""
        info = {} if info is None else info
        turn = {"sources": [], "proposed": []}
        info.update(tools=[], proposed=turn["proposed"], problem=None)
        messages = [self.system_message(progress, today, text)]
        messages += [{"role": m["role"], "content": m["content"][:1500]}
                     for m in history[-config.COACH_HISTORY:]]
        messages.append({"role": "user", "content": text})
        failed = []
        for _ in range(config.COACH_MAX_TOOL_ROUNDS):
            step = {}
            msg = self.llm.complete(messages, info=step, model=model, tools=TOOLS,
                                    temperature=config.COACH_TEMPERATURE)
            failed += step.get("failed") or []
            if msg is None:
                info.update(problem="busy", failed=failed)
                return None, turn["sources"]
            model = step["model"]  # keep the same model for the rest of this message
            info.update(model=model, failed=failed)
            messages.append(_assistant_message(msg))
            calls = getattr(msg, "tool_calls", None)
            if not calls:
                return rag_module.strip_thinking(msg.content or "").strip(), turn["sources"]
            for call in calls:
                try:
                    args = json.loads(call.function.arguments or "{}")
                    result = self._tool(call.function.name, args, progress, today, turn)
                except (ValueError, KeyError, TypeError) as e:  # bad arguments: let it retry
                    result = {"error": str(e)}
                info["tools"].append(call.function.name)
                messages.append({"role": "tool", "tool_call_id": call.id,
                                 "content": json.dumps(result, ensure_ascii=False)})
        info["problem"] = "stuck"
        return None, turn["sources"]
