# Lecture Notes Assistant (RAG over course slides)

Live site: https://lecture-assistant-madamin.streamlit.app

Preloaded with all 9 lectures of *Design of Generative AI Application Systems* (491 slides):

| | Lecture | | Lecture |
|---|---|---|---|
| L01 | Generative AI Systems: Uses, Prompts, and Limits | L06 | RAG Evaluation: Test Sets and Failure Analysis |
| L02 | LLM Essentials: Tokens, Context, Temperature, Embeddings | L07 | Generative AI in Industry (special lecture) |
| L03 | RAG I: Ingestion, Chunking, and Vector Indexing | L08 | Agentic Workflows: LangGraph and CrewAI |
| L04 | RAG II: Retrieval and Grounded Generation | L09 | Self-improving Agents and Multi-agent RAG |
| L05 | Improving RAG: Rewriting, Filtering, and Relevance | | |

Only the slide PDFs are published; the lab handouts, readings and quiz keys from the course
packages are not.

The interface is in **English, Russian or Korean** (the ENG / RUS / KOR switch at the top of the
sidebar; starter questions, example questions and practice questions follow it), and questions
can be asked in English, Korean or Russian: a question in another language than the
slides is translated for the search (and the translation is shown to the model next to the
original), and the answer comes back in the question's language with key terms from the slides
in parentheses, e.g. галлюцинация (hallucination).

Six tabs:
- **Ask** (English or 한국어): chat with the lecture slides. Citations appear as badges in the
  answer. Each answer shows how it was found (translation, hybrid search, which model answered,
  timings), the cited slides as images, a relevance table of the other slides searched, thumbs
  up/down, and "Ask next" follow-ups: the slides closest in meaning to the ones the answer
  cites (from the embeddings, no extra AI call), named by their titles. The
  sidebar can limit the search to chosen lectures, and "Save chat" downloads the chat as
  Markdown study notes with the slides each answer cites.
- **Summary**: a one-page study summary of a lecture in the interface language (overview, key
  points, key terms), written from that lecture's slides only, with every point citing its
  slides. Uploading PDFs opens this tab and summarizes the first uploaded lecture straight away;
  the slide viewer has a "Summarize this lecture" button too. Each summary says which model
  wrote it, how many slides it read and cites, and flags any citation that doesn't match a
  slide of the lecture (with a "Write it again" button). Download as Markdown, or jump to a
  quiz or questions on that lecture. The 9 course lectures have summaries prepared in advance
  in all three languages, so they open instantly.
- **Practice exam**: exam-style questions (multiple choice and/or short answer) from the slides,
  in English, Korean or the slides' language. Picking an answer shows right away whether it is
  correct, with an explanation and the source slide; short answers reveal a model answer and
  the student grades themselves. A missed question has an "Explain this to me" button that asks
  the assistant about it (searching only that lecture). A live score and progress bar, balloons
  at 80%+, "Retry the ones I missed", "Try again", and a printable study sheet (questions first,
  answer key at the end).
- **Browse lectures**: a card per lecture with its cover slide, a slide viewer whose slider shows
  each slide's title, and shortcuts to ask about a slide, search one lecture, summarize it, or
  get a 5-question quiz on it.
- **Compare models**: one question goes to 2-3 AI models at once (e.g. Gemini vs Qwen on Groq),
  with the same slides, so only the writing differs. Each answer shows its time, how many slides
  it cites and any made-up citations. The names stay hidden until you vote for the better
  answer; votes from everyone add up in a leaderboard, next to the test-set results from
  `compare_models.py`.
- **Habits**: a habit coach. Tell it what you keep putting off; it searches 20 public-domain
  classics (William James on the laws of habit, Franklin, Bennett, Smiles, Seneca, Epictetus,
  Marcus Aurelius, Emerson, Dewey's *How We Think*, Hilty, Hamerton, Esenwein and Carnegie's
  *The Art of Public Speaking*, ...) and 21 peer-reviewed open-access research articles (habit
  formation, implementation intentions and mental contrasting from Gollwitzer and Oettingen,
  grit and self-control from Duckworth, retrieval practice from Karpicke, spaced learning,
  micro-breaks, procrastination, sleep, phone use, mindfulness, exercise). It pairs a book's
  advice with the research behind it, cites both as badges ([Self Help, Chapter IX],
  [Singh et al. 2024, Discussion]), and suggests one small habit with a cue, a time and days.
  "Sources" lists every book and article with its link and license. When you
  agree it saves a plan as *pending*: only your **Approve** button activates it, and then offers
  a weekly calendar reminder (.ics, in your browser's time zone). Check in each day (done /
  skipped + why), see adherence, streak and the last 14 days, and ask for a **Weekly review**.
  The coach is an AI model with tools (`search_books`, `propose_plan`, `log_checkin`,
  `get_progress`, `list_plans`) using the same models and fallback as the rest of the site.
  Plans and check-ins stay in your browser tab (the site is shared and its disk is wiped on
  restart): **Save progress** downloads them as a file, **Restore progress** loads it back.

**Mini games** ("Bored? Play a game" at the bottom of the sidebar) for a short break, both
original and built from the course's vocabulary:
- **Citation Runner**: an endless runner. A robot jumps over software bugs and traffic cones,
  stays on the ground under the "hallucination" ghosts, and collects gold stars for +25. The start
  screen shows what each character means; the speed starts calm (230 px/s) and rises slowly to
  540 px/s, after players found the first version (320 -> 760 px/s, numbered error blocks and
  green badges) too fast and hard to read.
- **Term Match**: a memory game. Flip cards to match 8 course terms (hallucination, recall@k,
  chunk overlap, agent loop, ...) with their meaning, in the interface language.

Each is a small Streamlit custom component (`st.components.v2`, HTML + canvas/JavaScript, no
iframe and nothing loaded from outside), coloured with the theme's CSS variables so it fits light
and dark mode, playable with the keyboard or by tapping on a phone. When a round ends it reports
the score, and the site shows your best and the best on the server. Why not embed existing games:
itch.io, the main source of free web games, offers embedding for your own games, its moderators
ask people not to embed other people's, and public source code is not permission to republish a
game; original games also avoid ads and trackers on a class site.

The sidebar's **AI model** picker chooses who writes answers and practice questions: "Auto"
(recommended) or any model your API keys can use (the list is fetched from each provider).

Styling lives in `.streamlit/config.toml` (light and dark theme, fonts, radii); no custom CSS.

## Setup
```bash
pip install -r requirements.txt
cp .env.example .env          # then put your API key(s) in .env
```
One key is enough. More providers give you more models to compare and more free requests per
day, since each provider (and each model) has its own daily quota:

| Provider | Key in `.env` | Free tier (Nov 2026) | Get a key |
|---|---|---|---|
| Google Gemini (main) | `GEMINI_API_KEY` | 500 requests/day per flash-lite model | https://aistudio.google.com/apikey |
| Groq | `GROQ_API_KEY` | 1,000 requests/day per model: `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` (Llama may need a paid plan) | https://console.groq.com/keys |
| OpenRouter | `OPENROUTER_API_KEY` | 50 requests/day in total on `:free` models (Gemma 4, Nemotron, ...) | https://openrouter.ai/keys |

Any other OpenAI-compatible service can be added to `PROVIDERS` in `config.py`.
`python check_models.py` lists the models each key can use and tests the ones Auto uses.
Put the lecture PDFs in `data/slides/`, named like `L03_RAG_I_Ingestion_and_Indexing.pdf`.
The `L03` part becomes the start of the citation tag (`[L03 slide 14]`) and the rest becomes the
lecture title shown in the app.

## Run
```bash
python ingest.py                     # build the index (re-run whenever slides change)
python get_sources.py                # download the Habits tab's books and articles
python books.py                      # build their index (Habits tab)
python books.py --eval               # its hit rate and refusal accuracy (eval/books_test_set.jsonl)
python rag.py "What is RAG?"         # quick test in the terminal
python -m streamlit run app.py       # website at http://localhost:8501
python warm_cache.py                 # prepare instant answers and lecture summaries for the demo
python check_models.py               # which models each API key can use
python compare_models.py --auto      # score every Auto model on the test set
```
`warm_cache.py` stores answers for the starter questions and the demo path in
`index/answer_cache.json`; the site shows them instantly (and they still work if the AI service
is busy). They are ignored automatically once the index is rebuilt; re-run the script then. The
site also remembers every chat's first question while it runs, so repeated questions are
instant too. Follow-up questions are always answered fresh. It also writes a summary of every
demo lecture in English, Russian and Korean to `index/summaries.json` (27 requests; anything
already saved is skipped, `--summaries` does only this part).

## How it works
1. **Ingest** (`ingest.py`): one chunk per slide; slides with under 80 characters (titles,
   diagrams) are merged into the next slide. Chunks are embedded with
   `intfloat/multilingual-e5-small` (free, runs locally, English + Korean). Each slide's title is
   read from the PDF as the largest text near the top (found for all 491 slides); the website
   uses it for follow-up suggestions, the slide viewer and the saved notes.
2. **Slide numbers**: citations use the number printed in each slide's footer, because exported
   decks often skip hidden slides (in L01, PDF page 56 is printed as slide 59). The right-most
   number in the bottom 15% of the page is used, and only if it is found on at least 70% of the
   pages and always increases; otherwise citations fall back to PDF pages (`[L01 p.56]`).
   A missing number is filled in only when its neighbours leave one possibility (an unnumbered
   title page before slide 2 is slide 1). A number right after "Lesson"/"Week" inside the footer
   text is skipped, so "Lesson 7 / Testing" on an unnumbered slide isn't read as slide 7, while
   L07's footer "Lesson 07 | Industry special lecture 12" still gives slide 12. Slide images are captioned with both numbers, e.g.
   "Generative AI Systems · slide 59 (PDF page 56)".
3. **Search** (`rag.py`): hybrid search. Meaning-based search (embeddings) and keyword search
   (BM25) are combined with reciprocal rank fusion. Keyword search finds slides that share a rare
   exact word with the question, e.g. "submit" -> the *Submit evidence* slide, which
   meaning-based search ranked 10th. A question that names a lecture ("the Lesson 1 lab",
   "lecture 3", "L05", "3강", "3차시") searches only that lecture; several lectures have a lab,
   so "What must students submit for the lab?" is otherwise ambiguous.
4. **Korean questions about English slides** (or the reverse): the question is first translated
   into the slides' language with one short LLM call, and both versions are searched.
   Without this, half of the Korean test questions found none of the right slides and short ones
   such as "환각이란 무엇인가요?" scored below the refusal threshold. Answers come back in the
   question's language with key terms from the slides in parentheses, e.g. 환각(hallucination).
5. **Refusal**: if no slide is similar enough (`MIN_SCORE`), the app replies "This isn't covered
   in the lecture slides I have." (or 강의 슬라이드에서 다루지 않는 내용입니다.) without calling
   the LLM. Otherwise the prompt also tells the model to refuse when the excerpts don't contain
   the answer.
6. **Answer**: the top 8 slides (`TOP_K`) go to the LLM with rules to cite every sentence. The answer is
   streamed (text appears as it's written). The last two exchanges are included, so follow-ups
   such as "can you give an example of that?" work.
7. **Practice questions**: slides are sampled evenly across the lecture (or the slides closest to
   the chosen topic), the LLM writes questions as JSON, and every question is checked: it must
   cite a slide it was given, multiple choice needs 4 distinct options with one correct answer,
   and options are shuffled so the right answer isn't always B or C.

## Models and reliability
- **Auto** tries, in order: Groq's `openai/gpt-oss-120b` when a Groq key is set
  (`PREFERRED_MODELS`: it scored as well as Gemini on the test set and answers in about 1 s),
  `gemini-3.5-flash-lite` (1-3 s), `gemini-3-flash-preview`, `gemini-3.1-flash-lite`,
  `gemini-3.5-flash`, then the other providers' models: Groq's `qwen/qwen3.8-27b`, then
  OpenRouter's `google/gemma-4-31b-it:free` (`auto` in `config.PROVIDERS`, or
  `GROQ_MODELS=...` in `.env`). gpt-oss-120b's free tier allows about 200,000 tokens (~80
  answers) a day; when Groq says "Please try again in 25m10s", Auto skips it for that long and
  Gemini answers. In testing (Nov 2026)
  `gemini-3.5-flash` was often overloaded (timeouts, 503) and `gemini-flash-latest` /
  `3.7-flash` / `3.8-flash` timed out.
- Models are written `provider:model` (`groq:qwen/qwen3.8-27b`); a bare name is a Gemini model.
  A model picked in the sidebar is tried first, then Auto; the answer's "How I found this" shows
  which model answered and why any before it didn't. The Compare tab never falls back: it shows
  "No answer: rate limit…" instead, so you know which model wrote what.
- A rejected key (401/403) skips that provider for 10 minutes without stopping the others; a
  model that doesn't exist (404, e.g. a retired free model) is skipped for an hour; a request too
  large for one model's free tier (413) just moves on to the next model.
- Some open models (Qwen) write their reasoning in `<think>...</think>` before the answer; it is
  removed, also while streaming.
- **Free-tier quotas are per model and per day** (500 requests for the flash-lite models, 20 for
  `gemini-3.5-flash`; they reset at midnight Pacific time, 17:00 KST). A full graded evaluation
  run uses about 140 requests, so three runs in one day used up `gemini-3.1-flash-lite`. Listing
  several models multiplies the daily budget, and a model whose daily quota is used up is skipped
  for an hour (the app reads the `retryDelay` in the error) instead of being retried.
- A model that times out (`LLM_TIMEOUT` = 20 s) or is overloaded (503) is skipped for
  `COOLDOWN_SECONDS` = 120 s; a per-minute rate limit (429) for 15 s. If every model fails
  quickly, the app waits 2 s and tries once more before saying the service is busy.
- A model that returns an empty reply (e.g. blocked by a safety filter) is treated like a failure,
  so the next model answers instead of the student getting a blank answer.
- The app reloads its modules (`rag.py`, `config.py`, `ingest.py`, `ui/`), the demo index and
  the saved answers when they change, so a deploy that only touches those files takes effect
  without rebooting the server.
- All visitors share one search object, so it keeps no per-question state: each search fills in
  its own `info` dict (translation, lectures searched, model), and two people asking at once
  can't see each other's "How I found this" steps.
- `python check_models.py` shows which models currently answer with your keys.

### Which model is better? (`compare_models.py`)
Every model answers the test-set questions from the same slides (searched once), and one fixed
judge grades all of them, so only the model differs. It reports answer correctness, citation
accuracy, made-up citations, false and correct refusals, and speed, writes
`eval/model_comparison.json` (shown in the Compare tab under the visitors' votes) and every
answer to `eval/model_answers.jsonl`. It paces requests and waits out per-minute rate limits;
Groq's free tier allows about 4 answers a minute per model. The judge defaults to the main
model; with `--judge` another model can grade, which avoids a judge favouring its own answers.
`--rescore` recounts citations and refusals from the saved answers (after a test-set fix)
without asking the models again.

Results (Nov 19, 47 questions, 8 slides per answer, judge `groq:openai/gpt-oss-20b`, which is not
one of the models compared):

| | Gemini `3.5-flash-lite` | Groq `gpt-oss-120b` | Groq `qwen3.8-27b` |
|---|---|---|---|
| Answers graded correct (41 answerable) | 97.6% (+2.4% partial) | **100%** | 97.6% |
| Cites a right slide | 100% | 100% | 100% |
| Made-up citations | 0 | 0 | 0 |
| False refusals / off-topic refused | 0% / 100% | 0% / 100% | 0% / 100% |
| Average time per answer | 2.7 s | 1.0 s | **0.5 s** |

The three are within one question of each other: Gemini's partial answer (q41) lists what a
LangGraph reducer does without saying why, and Qwen wrote "150-character memo" where the slide
says 150 words (q24). The real difference is speed: Groq is 3-5x faster. The judge comes from
the same family as `gpt-oss-120b`, so its one-question lead is not conclusive. Checking the
answers by hand also found two measuring problems, now fixed: gpt-oss writes `[ L01 slide 30 ]`
(spaces inside the brackets), which the citation check didn't recognise, and Gemini once wrote
`slide 06`; and q30's relevance judgments were missing L02 slide 22 ("does not verify
correctness"), which all three models cited.

## Tests
```bash
pip install pytest
python -m pytest -q
```
680 tests in `tests/` cover keyword search, lecture mentions (English, Korean, Russian),
language detection, slide titles and footer numbers (on PDFs generated in the test), merging,
the lecture filter, translation of cross-language questions, refusals, model fallback and
cooldowns across providers (including Groq's "try again in ..." limits), choosing a model,
hiding `<think>` reasoning, streaming, citation formats, related-slide suggestions,
practice-question checks, lecture summaries (what is sent, the length limit, which model
writes them), the mini games' files, the saved-answer cache, and the habit coach (its tool
loop and fallback, plan checks, the Approve rule, check-ins and streaks, the progress file,
calendar reminders, book and article search, citations, and the source downloader's
license check and text clean-up); most of them check that every
interface text has a Russian and a Korean version using the same values. They use a fake embedder and a fake AI
client, so they run in under a second with no API key, no internet, no Streamlit and no
PyTorch. GitHub Actions runs them on every push (`.github/workflows/tests.yml`).

## Code layout
| File | What it does |
|---|---|
| `ingest.py` | PDFs -> one chunk per slide (text, title, printed slide number) -> embeddings |
| `rag.py` | search (hybrid + translation), prompts, model calls across providers, practice questions, lecture summaries |
| `config.py` | settings and the provider list |
| `get_sources.py` | downloads the Habits tab's sources: public-domain books (Gutenberg) and CC BY / CC0 articles (PubMed Central), checking each article's license |
| `books.py` | books (`data/books/`) and articles (`data/articles/`) -> passages -> embeddings (`index/books/`), and their search |
| `coach.py` | the habit coach: prompt, tools, tool loop, plans and check-ins, progress file, calendar reminders |
| `answer_cache.py`, `warm_cache.py` | saved answers and lecture summaries for an instant demo |
| `app.py` | the website: page setup, sidebar, tabs |
| `ui/` | one file per tab (`ask.py`, `summary.py`, `practice.py`, `browse.py`, `compare.py`, `habits.py`), the mini games (`games.py`), plus shared helpers (`common.py`), server-wide caches (`resources.py`) and the interface text in English, Russian and Korean (`i18n.py`) |
| `evaluate.py`, `eval_quiz.py`, `compare_models.py` | measurements on `eval/test_set.jsonl` |
| `tests/` | unit tests (no API key needed) |

## How the website handles uploads
- Visitors upload their own lecture PDFs in the sidebar. Files are indexed in memory for that
  browser tab only: no one else can search them and nothing is saved on the server. The site
  then opens the Summary tab and summarizes the first uploaded lecture; summaries of uploads
  are kept in that browser tab only, too.
- With no uploads, the site runs in **demo mode** on the slides in `data/slides/` (index built by
  `ingest.py`): the 9 course lectures, with one-click example questions (including a Korean
  one).
- Limits: 50 MB per file (`.streamlit/config.toml`), 300 pages per visitor
  (`MAX_UPLOAD_PAGES` in `config.py`). Scanned PDFs without a text layer can't be searched.
- Citation tags start with the file name: `L03_RAG_basics.pdf` -> `[L03 slide 14]`; any other
  name is used as is, e.g. `Week 3.pdf` -> `[Week_3 slide 14]`.

## Evaluate
`eval/test_set.jsonl` has 54 questions covering all 9 lectures: 46 answerable (direct,
paraphrased, multi-slide, one "trap"; 30 in English, 11 in Korean, 5 in Russian) and 8 out of
scope (3 English, 3 Korean, 2 Russian). `--lang ru` runs only the questions in one language.
Each answerable question lists every PDF page that answers it ("relevance judgments", as in
Lesson 6). When the other lectures were added, three judgments were widened after reading the
slides that outranked the expected ones (e.g. L04 slide 13: "A similarity score helps rank
candidates. Source text establishes claim support."), q18 (attention) moved from out of scope to
answerable because L02 slide 26 covers it, and the lab-submission questions (q13, q24) now name
Lesson 1 because four lectures have labs. q19 ("What are the Mobility Office's weekend opening
hours?") was out of scope until Nov 19, but Lesson 1 slides 21-23 use exactly this as their
hallucination example ("'open Saturday 09:00-17:00' → Supported ✗ (excerpt silent)"), so the
grounded answer is "the slides don't give the hours; that claim would be unsupported", which is
what the model answered in every run. It is now an answerable "trap" question: correct only if
the answer invents no hours. The tables below are from before this change.
```bash
python evaluate.py --retrieval-only               # search only (API used only to translate)
python evaluate.py --retrieval-only --no-translate --no-hybrid   # older search, no API calls
python evaluate.py --name full_course --judge --delay 4   # full run; the LLM grades answers
```
Options: `--delay N` waits between questions (avoids free-tier 429 errors),
`--min-score 0.8` tries a different refusal threshold, `--no-hybrid` turns keyword search off,
`--no-translate` turns question translation off, `--title-boost` counts slide titles twice in
keyword search. Questions where every model was busy are
reported as `n_busy_skipped` and left out of the percentages, so re-run if that number is high.
Results, with an English/Korean breakdown: `eval/summary_*.json`.

**Whole course** (47 questions, `gemini-3.1-flash-lite`):

| | 5 slides per answer | 8 slides per answer (now the default) |
|---|---|---|
| Questions scored | 47 | 38 (the last 9 hit the daily API quota) |
| Retrieval hit@k | 97.5% | 100% |
| Citation accuracy | 95.0% | 96.9% |
| False refusals (answerable but refused) | 5.0% | 0% |
| Correct refusals (out of scope) | 85.7% (6/7) | 83.3% (5/6) |
| Answers graded correct | 90.0% (+5.0% partial) | 100% |

With 8x more slides, more slides from other lectures compete for the top 5; with 8 slides the
model had enough context for every question it was asked.

**Lecture 1 only** (earlier rounds, before the other lectures were added):

| | baseline | improved_v1 | improved_v2 |
|---|---|---|---|
| Test questions | 20 | 20 | 28 (8 more in Korean) |
| Search | meaning only | + keyword (hybrid) | + translation of Korean questions |
| Model | gemini-flash-latest -> 3.5-flash | 3.1-flash-lite | 3.1-flash-lite |
| Retrieval hit@5 | 93.3% | 100% | 100% |
| Citation accuracy | 93.3% | 100% | 100% |
| Correct refusals (out of scope) | 80.0% | 80.0% | 85.7% (6/7) |
| Answers graded correct | 80.0% | 93.3% | 100% |
| Time per answer | ~4 min (main model hung) | ~1-2 s | ~1-3 s |

Korean questions only (8 answerable, `--retrieval-only`): the right slide was in the top 5 for
50% of them without translation and 100% with it.

Russian questions (added Nov 19 with the Russian interface; `python evaluate.py --lang ru
--judge`): 5 of 5 answered correctly in Russian, citation accuracy 100%, the right slide in the
top 8 every time, and both off-topic questions refused. Testing the Russian interface found one
bug first: "Что студенты должны сдать по лекции 1?" was refused although the right slide was
found, because the model had to connect "сдать" to the slide's "Submit evidence" by itself; a
question in another language than the slides now also shows the model the English translation
used for the search, and it is answered.

The missed refusal in these tables is q19 (Mobility Office weekend hours), the question that
turned out to be mislabeled (see above): the model correctly replied that the slides don't give
the hours. A prompt that forced the exact refusal sentence first did not change q19 and added
off-topic sentences to other refusals ("the slides cover laptop-loan limits" for a question
about the final exam), so it was reverted; with q19 relabeled, all 6 off-topic questions were
refused in that run, with 0% false refusals.

**Tried and rejected: title boost.** Counting each slide's title twice in keyword search
(`--title-boost`) put the right slide in the top 3 more often (36 -> 38 of 40) but dropped one
question out of the top 8 (39 -> 38) and lowered MRR (0.840 -> 0.821), so it is off. q13 ("What
must students submit for the lab?") went from a retrieval miss to a correct answer thanks to
keyword search.

### Practice question quality
`python eval_quiz.py` generates a 5-question quiz for every lecture plus one in Korean (50
questions) and checks each against the slide it cites (results: `eval/quiz_quality.json`,
every question: `eval/quiz_results.jsonl`).

| Check (50 questions, Nov 18) | Result |
|---|---|
| Answerable from the cited slide | 100% |
| Marked answer correct | 100% |
| Multiple choice with exactly one correct option (41 questions) | 100% |
| Clear and well formed | 100% |
| Correct option position after shuffling (A/B/C/D) | 8 / 12 / 10 / 11 |
| Average time per 5-question quiz | 7.8 s |

The checker is the same model family as the generator, so these are estimates; a manual check
of 6 random questions agreed. Most questions test recall of a slide, and some wrong options are
too easy, which the checks above don't measure.

### Summary quality
`python warm_cache.py --summaries` writes a summary of each of the 9 lectures in English,
Russian and Korean (27 summaries, Nov 20) and checks every citation against the slides of that
lecture.

| Check (27 summaries) | Result |
|---|---|
| Citations that don't match a slide of the lecture | 0 (after one rewrite, see below) |
| Different slides cited per summary | 18-49% of the lecture's slides (29% on average) |
| Length | 327-533 words |
| Time to write one | 3.7 s (median) |

Two problems showed up and were fixed: the prompt's example term `환각(hallucination)` made one
Korean summary list "hallucination" as a key term of a lecture that never mentions it (the
example was removed, and key terms must be ones the slides define), and once Gemini Flash-Lite
wrote `[L14 slide 14]` for `[L06 slide 14]` in all 18 citations of a summary. The citation
check caught that; `warm_cache.py` now rewrites such a summary (up to 3 tries) and the website
offers "Write it again". The citation check only proves a cited slide exists in the lecture,
not that it says what the sentence claims; that still needs a reader.

## Deploy
1. Push this folder to GitHub, **including `index/` and `data/slides/`**.
2. On share.streamlit.io: Create app -> pick the repo -> main file `app.py`.
3. In the app's Settings -> Secrets:
   ```toml
   GEMINI_API_KEY = "your-key"
   LLM_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
   LLM_MODEL = "gemini-3.5-flash-lite"
   GROQ_API_KEY = "your-groq-key"          # optional: more models, more free requests
   OPENROUTER_API_KEY = "your-key"         # optional
   ```
   Every push to `main` redeploys the site.

## Habits tab sources
Only texts that may be republished are used, since the site is public and the index holds their
full text. Modern habit books and blog posts (*Atomic Habits*, *The Power of Habit*, ...) are
copyrighted, so they are not included even where copies are online. `get_sources.py` lists:
- **20 books** from Project Gutenberg (public domain in the US); `data/books/books.json` has each
  one's author and link.
- **21 research articles** from PubMed Central, open access under CC BY 3.0/4.0. The script
  reads each article's license from its own XML and skips anything else (e.g. "Making health
  habitual", BJGP 2012, is free to read but copyrighted). Methods sections, tables, figures and
  citation markers are left out; the abstract, introduction, results and discussion are kept.
  `data/articles/articles.json` has each one's authors, title, journal, DOI and license, shown in
  the tab's "Sources" list as CC BY requires.

`python books.py --eval` (31 in-scope and 10 off-topic questions): the right source is among
the passages for 27 of 31 (0.87); each search returns the 4 best book passages and the 3 best
article passages, at most 2 from one source.
