"""Habits tab: a habit coach that turns ideas from self-improvement books into small habits.
The coach (coach.py) proposes plans; only the Approve button here activates one and offers its
calendar reminder. Plans and check-ins live in this browser tab (st.session_state.habits) and
are saved / restored as a JSON file, since the site is shared and its disk is wiped on restart."""
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st
from openai import APIStatusError

import coach
import config
from ui import common as c
from ui import i18n, resources
from ui.i18n import t


# ---------- this visitor's state ----------
def progress() -> dict:
    return st.session_state.habits


def time_zone() -> str:
    """The visitor's time zone, as reported by their browser."""
    tz = getattr(st.context, "timezone", None) or config.HABIT_TIMEZONE
    try:
        ZoneInfo(tz)
        return tz
    except (KeyError, ValueError):
        return config.HABIT_TIMEZONE


def today() -> date:
    return datetime.now(ZoneInfo(time_zone())).date()


def day_names(days: list) -> str:
    names = t("hb_weekdays")
    return " ".join(names[coach.DAYS.index(d)] for d in days)


# ---------- callbacks ----------
def ask(text: str):
    st.session_state.habit_pending = text


def pick_starter(key: str, options: dict):
    ask(options[st.session_state[key]])
    st.session_state[key] = None


def new_chat():
    st.session_state.habit_chat = []


def approve(plan_id: int):
    coach.set_status(progress(), plan_id, "active")
    st.toast(t("hb_approved"), icon=":material/check_circle:")


def reject(plan_id: int):
    coach.set_status(progress(), plan_id, "rejected")
    st.toast(t("hb_rejected"), icon=":material/block:")


def finish(plan_id: int):
    coach.set_status(progress(), plan_id, "done")
    st.toast(t("hb_finished"), icon=":material/celebration:")


def save_checkin(plan_id: int):
    done = st.session_state[f"hb_done_{plan_id}"] == "done"
    coach.add_checkin(progress(), plan_id, done, st.session_state[f"hb_note_{plan_id}"],
                      today().isoformat())
    coach.log(progress(), "checkin_button", {"plan_id": plan_id}, approved=True)
    st.session_state[f"hb_note_{plan_id}"] = ""
    st.toast(t("hb_checkin_saved"), icon=":material/task_alt:")


def restore():
    file = st.session_state.get("hb_restore_file")
    if file is None:
        return
    try:
        st.session_state.habits = coach.from_json(file.getvalue())
    except ValueError as e:
        st.toast(t("hb_restore_bad", reason=str(e)), icon=":material/error:")
        return
    n = len(st.session_state.habits["plans"])
    st.toast(t("hb_restored", n=n), icon=":material/restore:")


# ---------- plans ----------
def plan_details(p: dict):
    st.markdown(f"**{p['habit']}**  \n" + t("hb_plan_line", cue=p["cue"],
                                             minutes=p["duration_minutes"],
                                             time=p["time_of_day"], days=day_names(p["days"])))
    if p["citations"]:
        st.markdown(" ".join(f":violet-badge[{cite.replace(']', '')}]"
                             for cite in p["citations"]))


def pending_plans():
    for p in coach.plans(progress(), "pending"):
        with st.container(border=True):
            st.markdown(f":orange-badge[:material/pending: {t('hb_pending')}]")
            plan_details(p)
            if p.get("note"):
                st.caption(p["note"])
            with st.container(horizontal=True, gap="small"):
                st.button(t("hb_approve"), key=f"hb_ok_{p['id']}", type="primary",
                          icon=":material/check:", on_click=approve, args=(p["id"],))
                st.button(t("hb_reject"), key=f"hb_no_{p['id']}", icon=":material/close:",
                          on_click=reject, args=(p["id"],))


def last_days(p: dict, n: int = 14) -> str:
    """The last n days as coloured dots: done, skipped, or no check-in."""
    by_day = {ch["day"]: ch["done"] for ch in coach.checkins(progress(), p["id"], today(), n)}
    dots = []
    for i in range(n - 1, -1, -1):
        done = by_day.get((today() - timedelta(days=i)).isoformat())
        dots.append(":gray[○]" if done is None else ":green[●]" if done else ":red[●]")
    return " ".join(dots)


def active_plans():
    active = coach.plans(progress(), "active")
    with st.expander(t("hb_active", n=len(active)), icon=":material/self_improvement:",
                     expanded=bool(active) and not st.session_state.habit_chat):
        if not active:
            st.caption(t("hb_none_active"))
        for p in active:
            with st.container(border=True):
                plan_details(p)
                s = coach.stats(progress(), p["id"], today())
                with st.container(horizontal=True):
                    st.metric(t("hb_adherence"), "–" if s["adherence"] is None
                              else f"{round(s['adherence'] * 100)}%")
                    st.metric(t("hb_streak"), s["current_streak"])
                    st.metric(t("hb_skipped"), s["skipped"])
                st.markdown(f"{t('hb_last_days')}: {last_days(p)}", help=t("hb_days_help"))
                if s["skip_notes"]:
                    st.caption(t("hb_skip_reasons", notes=" · ".join(s["skip_notes"])))
                with st.form(f"hb_checkin_{p['id']}", border=False):
                    st.segmented_control(t("hb_checkin"), ["done", "skipped"], default="done",
                                         required=True, key=f"hb_done_{p['id']}",
                                         format_func=lambda v: t(f"hb_{v}"))
                    st.text_input(t("hb_note"), key=f"hb_note_{p['id']}")
                    st.form_submit_button(t("hb_save_checkin"), icon=":material/task_alt:",
                                          on_click=save_checkin, args=(p["id"],))
                with st.container(horizontal=True, gap="small"):
                    st.download_button(
                        t("hb_calendar"), coach.plan_to_ics(p, time_zone(), today()),
                        file_name=f"habit_{p['id']}.ics", mime="text/calendar",
                        icon=":material/event:", on_click="ignore", key=f"hb_ics_{p['id']}")
                    st.button(t("hb_finish"), key=f"hb_finish_{p['id']}",
                              icon=":material/flag:", on_click=finish, args=(p["id"],))


# ---------- chat ----------
def welcome():
    with st.container(border=True):
        st.subheader(t("hb_welcome_title"), anchor=False)
        st.markdown(t("hb_welcome_text"))
        options = t("hb_starters")
        key = f"hb_starter_{i18n.lang()}"
        st.pills(t("hb_try"), list(options), key=key, on_change=pick_starter,
                 args=(key, options))


def trace(m: dict):
    """How an answer was made: the tools the coach used and the model that answered."""
    tr = m["trace"]
    with st.expander(t("hb_trace", n=len(m["sources"]), s=tr["seconds"]), type="compact",
                     icon=":material/manage_search:"):
        for name in tr["tools"]:
            with st.status(t(f"hb_tool_{name}") if f"hb_tool_{name}" in i18n.EN else name,
                           type="step", state="complete"):
                pass
        for ref, why in tr.get("failed") or []:
            with st.status(t("step_failed", model=c.model_name(ref)), type="step",
                           state="error"):
                st.caption(i18n.reason(why))
        if tr.get("model"):
            with st.status(t("step_answer", model=c.model_name(tr["model"])), type="step",
                           state="complete"):
                pass


def source_line(name: str, catalogue: dict) -> str:
    """Markdown naming a source: an article's authors, year, title, journal and DOI link, or a
    book's author and Gutenberg link, plus its license (CC BY asks for credit and the license)."""
    info = catalogue.get(name, {})
    if info.get("kind") == "article":
        return (f":blue-badge[{t('hb_kind_article')}] {info['authors']} ({info['year']}). "
                f"[{info['title']}]({info['url']}). *{info['journal']}*. "
                f":gray[[{t('hb_license')}]({info['license']})]")
    link = f"[{name}]({info['url']})" if info.get("url") else name
    return (f":green-badge[{t('hb_kind_book')}] {link}"
            + (f", {info['author']}" if info.get("author") else "")
            + (f". :gray[{t('hb_public_domain')}]" if info.get("url") else ""))


def sources(m: dict, catalogue: dict):
    cited = coach.cited_passages(m["content"], m["sources"])
    others = [s for s in m["sources"] if s not in cited]
    with st.expander(t("hb_passages", n=len(m["sources"])), icon=":material/menu_book:"):
        for s in cited + others:
            badge = f" :violet-badge[{t('hb_cited')}]" if s in cited else ""
            st.markdown(f"**{s['book']}** · {s['where']}{badge}  \n"
                        f"{source_line(s['book'], catalogue)} · "
                        f":gray[{t('col_relevance')} {s['score']:.2f}]")
            st.caption(s["text"][:500] + ("…" if len(s["text"]) > 500 else ""))


def all_sources(books_index):
    """Every book and article the coach can cite, with links and licenses."""
    n_books, n_articles = len(books_index.names("book")), len(books_index.names("article"))
    with st.expander(t("hb_sources_list", books=n_books, articles=n_articles),
                     icon=":material/library_books:"):
        st.caption(t("hb_sources_intro"))
        for name in books_index.names("article") + books_index.names("book"):
            st.markdown(f"- {source_line(name, books_index.catalogue)}")


def show_chat(books: list, catalogue: dict):
    for m in st.session_state.habit_chat:
        with st.chat_message(m["role"]):
            if m["role"] == "user":
                st.markdown(m["content"])
                continue
            st.markdown(coach.badge_citations(m["content"], books))
            if m.get("trace"):
                trace(m)
            if m.get("sources"):
                sources(m, catalogue)


def answer(question: str, books_index):
    history = [{"role": m["role"], "content": m["content"]}
               for m in st.session_state.habit_chat]
    with st.chat_message("user"):
        st.markdown(question)
    info, t0 = {}, time.time()
    with st.chat_message("assistant"):
        try:
            with st.spinner(t("hb_thinking")):
                text, found = coach.Coach(c.rag(), books_index).run(
                    progress(), history, question, today(), model=c.chosen_model(), info=info)
        except APIStatusError as e:
            c.api_error(e)
            return
    if text is None:
        st.warning(t("busy" if info["problem"] == "busy" else "hb_stuck"),
                   icon=":material/hourglass_top:")
        return
    st.session_state.habit_chat += [
        {"role": "user", "content": question},
        {"role": "assistant", "content": text, "sources": found,
         "trace": {"tools": info["tools"], "model": info.get("model"),
                   "failed": info.get("failed"), "seconds": time.time() - t0}}]
    if info["proposed"]:
        st.toast(t("hb_proposed_toast"), icon=":material/pending:")
    st.rerun()  # redraw with the new plan card, sources and trace


# ---------- page ----------
def toolbar():
    data = progress()
    with st.container(horizontal=True, gap="small"):
        st.button(t("hb_review"), icon=":material/insights:", on_click=ask,
                  args=(t("hb_review_q"),), disabled=not coach.plans(data, "active"))
        st.button(t("hb_new_chat"), icon=":material/refresh:", on_click=new_chat,
                  disabled=not st.session_state.habit_chat)
        st.download_button(t("hb_download"), coach.to_json(data),
                           file_name=f"habits_{today().isoformat()}.json",
                           mime="application/json", icon=":material/download:",
                           on_click="ignore", disabled=not data["plans"],
                           help=t("hb_download_help"))
        with st.popover(t("hb_restore"), icon=":material/upload:"):
            st.file_uploader(t("hb_restore_upload"), type="json", key="hb_restore_file",
                             on_change=restore)


def page():
    st.session_state.setdefault("habits", coach.new_progress())
    st.session_state.setdefault("habit_chat", [])
    books_index = resources.load_books(c.version())
    if books_index is None:
        st.info(t("hb_no_books"), icon=":material/menu_book:")
        return
    books = books_index.books

    st.caption(t("hb_caption", books=len(books_index.names("book")),
                 articles=len(books_index.names("article"))))
    all_sources(books_index)
    toolbar()
    pending_plans()
    active_plans()

    question = (st.chat_input(t("hb_placeholder"), key="hb_input", submit_mode="disable")
                or st.session_state.pop("habit_pending", None))
    if not st.session_state.habit_chat and not question:
        welcome()
        st.caption(t("hb_tab_note"))
    show_chat(books, books_index.catalogue)
    if question:
        answer(question, books_index)
