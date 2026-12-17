"""Sources for the Habits tab (books and research articles): read them, index them, search them.

Books live in data/books/ (config.BOOKS_DIR), research articles in data/articles/
(config.ARTICLES_DIR, Markdown with one heading per section); get_sources.py downloads both and
writes their catalogues (books.json, articles.json: author, journal, link, license).
  *.txt from Project Gutenberg   the license header/footer is dropped; chapters become the
                                 "where" in citations (these books have no page numbers)
  *.txt / *.md notes             split at Markdown headings
  My Clippings.txt               Kindle highlights (book + page or location kept)
  *.pdf                          one passage set per page, cited by page number
Name files "Title - Author.txt": the part before " - " is the book's name in citations
(for articles "Singh et al. 2024 - Title.md", so they are cited as [Singh et al. 2024, Discussion]).

Run:  python books.py            build index/books/ (after adding or changing books)
      python books.py --eval     retrieval hit rate + refusal accuracy on eval/books_test_set.jsonl
"""
import argparse
import json
import re
from pathlib import Path

import numpy as np

import config
from rag import BM25, rrf_ranks, tokenize

GUTENBERG_START = re.compile(r"^\*\*\*\s*START OF (THE|THIS) PROJECT GUTENBERG.*$", re.I | re.M)
GUTENBERG_END = re.compile(r"^\*\*\*\s*END OF (THE|THIS) PROJECT GUTENBERG.*$", re.I | re.M)
ROMAN = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
KINDLE_SEPARATOR = "=========="


def book_name(path: Path) -> str:
    return path.stem.split(" - ")[0].strip()


def chapter_title(line: str) -> str:
    """'CHAPTER IX.' -> 'Chapter IX', 'VIII. THE LAWS OF HABIT' -> 'VIII. The Laws Of Habit'."""
    words = re.sub(r"\s+", " ", line.strip()).rstrip(".:").split(" ")
    out = [w if ROMAN.match(w.rstrip(".")) and w.rstrip(".") else w.capitalize() for w in words]
    return " ".join(out)[:60]


def _is_heading(line: str, prev_blank: bool) -> bool:
    s = line.strip()
    if not s or len(s) > 70 or not prev_blank:
        return False
    if re.match(r"^(CHAPTER|BOOK|PART|LECTURE|SECTION)\b", s, re.I) and len(s.split()) <= 10:
        return True
    letters = [ch for ch in s if ch.isalpha()]
    return len(letters) >= 3 and all(ch.isupper() for ch in letters) and len(s.split()) <= 10


def read_gutenberg(path: Path, text: str) -> list:
    start, end = GUTENBERG_START.search(text), GUTENBERG_END.search(text)
    body = text[start.end() if start else 0:end.start() if end else len(text)]
    book = book_name(path)
    records, where, buf, prev_blank = [], "Front matter", [], True
    for line in body.splitlines():
        if _is_heading(line, prev_blank):
            words = " ".join(buf).split()
            if len(words) >= 80:  # a real section, not a table of contents line
                records.append({"book": book, "where": where, "text": " ".join(words)})
                buf = []
            where = chapter_title(line)
        else:
            buf.append(line)
        prev_blank = not line.strip()
    words = " ".join(buf).split()
    if words:
        records.append({"book": book, "where": where, "text": " ".join(words)})
    return records


def section_name(title: str) -> str:
    """'4.1. Discussion' -> 'Discussion' (numbering adds nothing to a citation)."""
    return re.sub(r"^(\d+\.)*\d*\.?\s+", "", title.strip())[:60] or title.strip()[:60]


def read_notes(path: Path) -> list:
    text = path.read_text(encoding="utf-8-sig", errors="ignore").strip()
    if not text:
        return []
    if GUTENBERG_START.search(text):
        return read_gutenberg(path, text)
    book = book_name(path)
    records, where, buf = [], "Notes", []
    for line in text.splitlines():
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:
            if " ".join(buf).strip():
                records.append({"book": book, "where": where, "text": "\n".join(buf).strip()})
            where, buf = section_name(m.group(1)), []
        else:
            buf.append(line)
    if " ".join(buf).strip():
        records.append({"book": book, "where": where, "text": "\n".join(buf).strip()})
    return records


def read_kindle(path: Path) -> list:
    raw = path.read_text(encoding="utf-8-sig", errors="ignore")
    records = []
    for entry in raw.split(KINDLE_SEPARATOR):
        lines = [ln.strip() for ln in entry.strip().splitlines()]
        if len(lines) < 3 or "Bookmark" in lines[1]:
            continue
        body = " ".join(lines[2:]).strip()
        if not body:
            continue
        page = re.search(r"page\s+(\d+)", lines[1], re.I)
        loc = re.search(r"Location\s+([\d-]+)", lines[1], re.I)
        where = f"p. {page.group(1)}" if page else (f"loc. {loc.group(1)}" if loc else "highlight")
        records.append({"book": re.sub(r"\s*\([^)]*\)\s*$", "", lines[0]).strip(),
                        "where": where, "text": body})
    return records


def read_pdf(path: Path) -> list:
    from ingest import open_pdf
    doc = open_pdf(path.as_posix())
    return [{"book": book_name(path), "where": f"p. {i}", "text": page.get_text().strip()}
            for i, page in enumerate(doc, start=1) if page.get_text().strip()]


def load_catalogue(dirs=(config.BOOKS_DIR, config.ARTICLES_DIR)) -> dict:
    """{source name: details} from books.json / articles.json (kind, author or journal, url,
    license). Sources without an entry count as books."""
    out = {}
    for d in dirs:
        for f in sorted(Path(d).glob("*.json")):
            out.update(json.loads(f.read_text(encoding="utf-8")))
    return out


def load_books(dirs=(config.BOOKS_DIR, config.ARTICLES_DIR)) -> list:
    records = []
    paths = sorted(p for d in dirs for p in Path(d).rglob("*"))
    for path in paths:
        if not path.is_file():
            continue
        name = path.name.lower()
        try:
            if name == "my clippings.txt":
                records += read_kindle(path)
            elif name.endswith(".pdf"):
                records += read_pdf(path)
            elif name.endswith((".txt", ".md")):
                records += read_notes(path)
        except Exception as e:  # noqa: BLE001  (one bad file shouldn't stop the others)
            print(f"[warn] skipped {path.name}: {e}")
    return records


def split_passages(record: dict, size: int = config.BOOK_CHUNK_WORDS,
                   overlap: int = config.BOOK_CHUNK_OVERLAP) -> list:
    words = record["text"].split()
    if len(words) <= size:
        return [record]
    out, step = [], max(1, size - overlap)
    for start in range(0, len(words), step):
        piece = words[start:start + size]
        if len(piece) < 30 and out:  # a tiny tail is already in the previous passage
            break
        out.append({**record, "text": " ".join(piece)})
    return out


def cite_tag(chunk: dict) -> str:
    """How the coach cites a passage: 'Self Help, Chapter IX'."""
    return f"{chunk['book']}, {chunk['where']}"


def embed(chunks: list, model) -> np.ndarray:
    # e5 prefix; an article's title tells the model what a section is about
    texts = [f"passage: {c.get('title') or c['book']}. {c['where']}. {c['text']}" for c in chunks]
    if not texts:
        return np.zeros((0, model.get_sentence_embedding_dimension()), dtype="float32")
    return model.encode(texts, normalize_embeddings=True, batch_size=32).astype("float32")


def build_index(records: list, model, catalogue: dict | None = None):
    catalogue = catalogue or {}
    chunks = []
    for rec in records:
        chunks += split_passages(rec)
    for c in chunks:
        c["cite"] = cite_tag(c)
        c["kind"] = catalogue.get(c["book"], {}).get("kind", "book")
        if c["kind"] == "article":
            c["title"] = catalogue[c["book"]]["title"]
    return chunks, embed(chunks, model)


class BookSearch:
    """Hybrid search (meaning + keywords, like the slides) over the books and articles.
    Shared by every visitor, so it keeps no per-question state.
    catalogue: {source name: details}, see load_catalogue()."""

    def __init__(self, chunks: list, emb: np.ndarray, embedder, catalogue: dict | None = None):
        self.chunks, self.emb, self.model = chunks, emb, embedder
        self.catalogue = catalogue or {}
        self.bm25 = BM25([tokenize(f"{c.get('title') or c['book']} {c['where']} {c['text']}")
                          for c in chunks])
        self.is_article = np.array([c.get("kind") == "article" for c in chunks], dtype=bool)

    @classmethod
    def load(cls, embedder, index_dir: str = config.BOOK_INDEX_DIR):
        d = Path(index_dir)
        chunks = json.loads((d / "chunks.json").read_text(encoding="utf-8"))
        sources = d / "sources.json"
        catalogue = json.loads(sources.read_text(encoding="utf-8")) if sources.exists() else {}
        return cls(chunks, np.load(d / "embeddings.npy"), embedder, catalogue)

    def names(self, kind: str | None = None) -> list:
        """Source names in index order, all or only "book" / "article"."""
        return list(dict.fromkeys(c["book"] for c in self.chunks
                                  if kind is None or c.get("kind", "book") == kind))

    @property
    def books(self) -> list:
        return self.names()

    def search(self, query: str, k: int = config.BOOK_TOP_K,
               k_articles: int = config.ARTICLE_TOP_K) -> dict:
        """{"results": the k best book passages, then the k_articles best article passages
        (searched separately, so the books' far longer text can't crowd the research out; at most
        BOOK_MAX_PER_SOURCE from one source, so one long book can't fill the list), each
        with its cosine "score"; "best": best cosine score; "confident": best >= BOOK_MIN_SCORE}."""
        if not self.chunks:
            return {"results": [], "best": 0.0, "confident": False}
        q = self.model.encode([f"query: {query}"], normalize_embeddings=True)[0]
        dense = self.emb @ q
        kw = self.bm25.scores(tokenize(query))
        top = []
        for mask, n in ((~self.is_article, k), (self.is_article, k_articles)):
            rows = np.flatnonzero(mask)
            if len(rows) and n:
                fused = rrf_ranks(dense[rows]) + rrf_ranks(kw[rows], only_positive=True)
                per_source: dict = {}
                for i in np.argsort(-fused)[:50]:
                    book = self.chunks[rows[i]]["book"]
                    if per_source.get(book, 0) < config.BOOK_MAX_PER_SOURCE:
                        per_source[book] = per_source.get(book, 0) + 1
                        top.append(int(rows[i]))
                        if sum(per_source.values()) == n:
                            break
        best = float(dense.max())
        return {"results": [{**self.chunks[i], "score": round(float(dense[i]), 3)} for i in top],
                "best": round(best, 3), "confident": best >= config.BOOK_MIN_SCORE}


# ---------- evaluation ----------
def evaluate(search: BookSearch, tests: list, threshold: float) -> dict:
    hits = answerable = correct = 0
    rows = []
    for test in tests:
        out = search.search(test["question"])
        refuse, should = out["best"] < threshold, test.get("should_refuse", False)
        correct += refuse == should
        hit = None
        if not should:
            answerable += 1
            expected = test["book"] if isinstance(test["book"], list) else [test["book"]]
            hit = any(r["book"].lower() in {b.lower() for b in expected} for r in out["results"])
            hits += hit
        rows.append((test["question"][:60], out["best"], refuse, should, hit))
    return {"hit_rate": hits / answerable if answerable else None,
            "refusal_accuracy": correct / len(tests) if tests else None, "rows": rows}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--eval", action="store_true", help="evaluate the index instead of building it")
    ap.add_argument("--tests", default="eval/books_test_set.jsonl")
    args = ap.parse_args()

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(config.EMBED_MODEL)

    if args.eval:
        search = BookSearch.load(model)
        lines = Path(args.tests).read_text(encoding="utf-8").splitlines()
        tests = [json.loads(ln) for ln in lines if ln.strip() and not ln.startswith("//")]
        res = evaluate(search, tests, config.BOOK_MIN_SCORE)
        print(f"{'question':62} {'best':>6} {'refuse':>7} {'should':>7} {'hit':>5}")
        for q, best, refuse, should, hit in res["rows"]:
            print(f"{q:62} {best:6.3f} {refuse!s:>7} {should!s:>7} {hit!s:>5}")
        print(f"\nHit rate@{config.BOOK_TOP_K}: {res['hit_rate']:.2f} | refusal accuracy: "
              f"{res['refusal_accuracy']:.2f} (BOOK_MIN_SCORE {config.BOOK_MIN_SCORE})")
        print("Refusal accuracy by threshold: " + ", ".join(
            f"{th:.2f}: {evaluate(search, tests, th)['refusal_accuracy']:.2f}"
            for th in np.arange(0.74, 0.88, 0.01)))
        return

    records = load_books()
    if not records:
        raise SystemExit(f"No books found in {config.BOOKS_DIR}/ (run get_sources.py)")
    catalogue = load_catalogue()
    chunks, emb = build_index(records, model, catalogue)
    out = Path(config.BOOK_INDEX_DIR)
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "embeddings.npy", emb)
    (out / "chunks.json").write_text(json.dumps(chunks, ensure_ascii=False, separators=(",", ":")),
                                     encoding="utf-8")
    used = {c["book"] for c in chunks}
    (out / "sources.json").write_text(json.dumps(
        {name: info for name, info in catalogue.items() if name in used},
        ensure_ascii=False, indent=1), encoding="utf-8")
    for book in dict.fromkeys(c["book"] for c in chunks):
        print(f"{book}: {sum(c['book'] == book for c in chunks)} passages")
    print(f"Saved {len(chunks)} passages to {out}/")


if __name__ == "__main__":
    main()
