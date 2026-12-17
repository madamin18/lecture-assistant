"""Download the Habits tab's sources: public-domain books and open-access research articles.

Only texts that may be republished are used, since the site is public and the index holds their
full text:
  books     Project Gutenberg, public domain in the US (data/books/, catalogue in books.json)
  articles  peer-reviewed, open access under CC BY or CC0, from PubMed Central (data/articles/,
            catalogue in articles.json). Each article's license is read from its own XML;
            anything else (e.g. "free to read" but copyrighted) is skipped.
Modern books and blog posts (Atomic Habits, The Power of Habit, ...) are copyrighted, so they are
not included, even where copies are online.

Run:  python get_sources.py      (skips files already downloaded), then  python books.py
"""
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import config

AGENT = {"User-Agent": "lecture-assistant-sources/1.0"}

# Gutenberg ebook number -> (file name "Title - Author", author shown in the sources list)
BOOKS = {
    16287: ("Talks to Teachers on Psychology - William James", "William James (1899)"),
    20203: ("Autobiography of Benjamin Franklin - Benjamin Franklin", "Benjamin Franklin (1791)"),
    2274: ("How to Live on 24 Hours a Day - Arnold Bennett", "Arnold Bennett (1908)"),
    4507: ("As a Man Thinketh - James Allen", "James Allen (1903)"),
    935: ("Self Help - Samuel Smiles", "Samuel Smiles (1859)"),
    2680: ("Meditations - Marcus Aurelius", "Marcus Aurelius, tr. George Long"),
    10661: ("Discourses and Enchiridion - Epictetus", "Epictetus, tr. George Long"),
    64576: ("Minor Dialogues - Seneca", "Seneca, tr. Aubrey Stewart (1889)"),
    12811: ("The Human Machine - Arnold Bennett", "Arnold Bennett (1908)"),
    23347: ("Mental Efficiency - Arnold Bennett", "Arnold Bennett (1911)"),
    3640: ("Literary Taste - Arnold Bennett", "Arnold Bennett (1909)"),
    2541: ("Character - Samuel Smiles", "Samuel Smiles (1871)"),
    21291: ("Pushing to the Front - Orison Swett Marden", "Orison Swett Marden (1894)"),
    2944: ("Essays First Series - Ralph Waldo Emerson", "Ralph Waldo Emerson (1841)"),
    43855: ("The Way to Wealth - Benjamin Franklin", "Benjamin Franklin (1758)"),
    7952: ("The Pleasures of Life - John Lubbock", "John Lubbock (1887)"),
    68817: ("Happiness - Carl Hilty", "Carl Hilty, tr. F. G. Peabody (1903)"),
    32151: ("The Intellectual Life - Philip Gilbert Hamerton", "Philip Gilbert Hamerton (1873)"),
    37423: ("How We Think - John Dewey", "John Dewey (1910)"),
    16317: ("The Art of Public Speaking - Esenwein and Carnegie",
            "J. Berg Esenwein and Dale Carnegie (1915)"),
}

# PubMed Central ids of open-access articles (CC BY / CC0), by topic.
ARTICLES = [
    # how habits form
    "PMC11641623",  # Singh et al. 2024, Time to form a habit (systematic review, meta-analysis)
    "PMC4216661",   # Gardner, Sheals, Wardle 2014, Putting habit into practice
    "PMC6302524",   # Judah, Gardner, Kenward 2018, Perceived reward and habit formation
    "PMC10498635",  # Ma et al. 2023, Habit formation interventions (meta-analysis)
    "PMC8566331",   # Melnikoff, Bargh, Wood 2021, On the nature and scope of habits
    # planning: implementation intentions, mental contrasting (Gollwitzer, Oettingen)
    "PMC4500900",   # Wieber, Thürmer, Gollwitzer 2015, Implementation intentions
    "PMC8149892",   # Wang et al. 2021, Mental contrasting with implementation intentions (meta)
    "PMC3759023",   # Oettingen, Schwörer 2013, Mental contrasting as a tool for behavior change
    # studying
    "PMC4786565",   # Karpicke, Blunt, Smith 2016, Retrieval-based learning
    "PMC8793259",   # Donker et al. 2022, Retrieval practice and spaced learning
    "PMC7064953",   # Versteeg et al. 2020, Spaced learning (scoping review)
    "PMC9432722",   # Albulescu et al. 2022, Micro-breaks for well-being and performance (meta)
    # procrastination
    "PMC10009202",  # Amarnath et al. 2023, Internet-based intervention for procrastination
    "PMC10496391",  # Mutter et al. 2023, StudiCare procrastination trial
    # self-control and grit (Duckworth)
    "PMC3910317",   # Eskreis-Winkler, Duckworth et al. 2014, The grit effect
    "PMC3581033",   # Duckworth, Kim, Tsukayama 2012, Life stress impairs self-control
    # sleep, phones, stress, exercise
    "PMC5468315",   # Phillips et al. 2017, Irregular sleep and academic performance
    "PMC10900033",  # Suardiaz-Muro et al. 2023, Sleep quality and academic performance
    "PMC8394437",   # Rathakrishnan et al. 2021, Smartphone addiction, sleep, grades
    "PMC7852130",   # Sousa et al. 2021, Brief mindfulness training and student stress
    "PMC7830011",   # Wunsch et al. 2021, Physical activity, stress and academic performance
]

ARTICLES_DIR = "data/articles"
SKIP_SECTIONS = re.compile(
    r"^(supplementary|funding|conflicts? of interest|competing interests|author contributions?|"
    r"data availability|acknowledg|ethics|abbreviations|publisher.s note|consent|"
    r"availability of data|declarations?|footnotes?|references)", re.IGNORECASE)
# Methods sections (search strategy, eligibility, statistics, ...) hold no advice and would
# crowd the search, so only the abstract, introduction, results and discussion are kept.
METHODS = re.compile(
    r"^(methods?|materials|methodology|registration|protocol|search strategy|information sources|"
    r"eligibility|inclusion|exclusion|screening|data extraction|data collection|risk of|"
    r"quality assessment|data synthesis|data analysis|statistical|analys[ie]s|participants|"
    r"sample|measures|measurement|instruments?|procedures?|study design|design|study selection|"
    r"setting|recruitment|randomi[sz]ation|blinding|power|questionnaires?|outcomes? measures|"
    r"covariates|apparatus|stimuli|materials and methods)", re.IGNORECASE)
OPEN_LICENSE = re.compile(r"creativecommons\.org/(licenses/by/|publicdomain/zero)|\bcc[ -]?by\b(?![ -]?n)"
                          r"|\bcc0\b", re.IGNORECASE)


def fetch(url: str) -> bytes:
    for attempt in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=AGENT),
                                          timeout=60).read()
        except OSError as e:
            print(f"  retry ({e})")
            time.sleep(3 * (attempt + 1))
    raise SystemExit(f"Couldn't download {url}")


# ---------- books ----------
def get_books():
    out = Path(config.BOOKS_DIR)
    out.mkdir(parents=True, exist_ok=True)
    catalogue = {}
    for number, (name, author) in BOOKS.items():
        path = out / f"{name}.txt"
        if not path.exists():
            print(f"book: {name}")
            path.write_bytes(fetch(f"https://www.gutenberg.org/ebooks/{number}.txt.utf-8"))
            time.sleep(1)  # be polite to Gutenberg
        catalogue[name.split(" - ")[0]] = {
            "kind": "book", "author": author, "license": "Public domain (Project Gutenberg)",
            "url": f"https://www.gutenberg.org/ebooks/{number}"}
    (out / "books.json").write_text(json.dumps(catalogue, ensure_ascii=False, indent=1),
                                    encoding="utf-8")


# ---------- articles ----------
def text_of(el) -> str:
    """An element's text without citation markers ([12]), tables, figures or formulas."""
    if el is None:
        return ""
    parts = [el.text or ""]
    for child in el:
        tag = child.tag.split("}")[-1]
        if tag in ("xref", "table-wrap", "fig", "disp-formula", "inline-formula",
                   "supplementary-material", "table"):
            pass  # dropped (a citation marker, or something that isn't prose)
        else:
            parts.append(text_of(child))
        parts.append(child.tail or "")
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def clean(text: str) -> str:
    """Remove what's left of dropped citation markers: "( ; )", "[, ]", double spaces."""
    text = re.sub(r"\s*[\[(][\s,;–-]*[\])]", "", text)
    return re.sub(r"\s+([.,;:])", r"\1", text)


def sections(el, depth: int = 0):
    """(title, paragraphs) for each section, in order; nested sections are their own."""
    for sec in el.findall("sec"):
        title = text_of(sec.find("title")) or "Section"
        bare = re.sub(r"^[\dIVX.]+\s*", "", title)  # "2.1. Participants" -> "Participants"
        if SKIP_SECTIONS.match(bare) or METHODS.match(bare):
            continue
        paragraphs = [clean(text_of(p)) for p in sec.findall("p")]
        yield title, [p for p in paragraphs if len(p.split()) > 5]
        yield from sections(sec, depth + 1)


def cite_name(authors: list, year: str) -> str:
    """'Singh et al. 2024', 'Oettingen and Schwörer 2013', 'Duckworth 2012'."""
    surnames = [a[0] for a in authors]
    if len(surnames) == 1:
        return f"{surnames[0]} {year}"
    if len(surnames) == 2:
        return f"{surnames[0]} and {surnames[1]} {year}"
    return f"{surnames[0]} et al. {year}"


def get_article(pmcid: str, out: Path) -> dict | None:
    xml = fetch("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id="
                + pmcid.removeprefix("PMC"))
    time.sleep(0.4)  # NCBI allows 3 requests a second without a key
    root = ET.fromstring(xml)
    art = root.find(".//article")
    if art is None:
        print(f"  {pmcid}: not found")
        return None
    meta = art.find("front/article-meta")
    perms = meta.find("permissions")
    lic = " ".join([ET.tostring(perms, encoding="unicode")] if perms is not None else [])
    if not OPEN_LICENSE.search(lic):
        print(f"  {pmcid}: skipped, not CC BY / CC0 ({text_of(perms)[:80]!r})")
        return None
    body = art.find("body")
    if body is None:
        print(f"  {pmcid}: skipped, no full text")
        return None

    authors = []
    for c in meta.findall("contrib-group/contrib[@contrib-type='author']"):
        surname, given = c.find("name/surname"), c.find("name/given-names")
        if surname is not None:
            authors.append((text_of(surname), text_of(given)))
    year = next((text_of(d.find("year")) for d in meta.findall("pub-date")
                 if d.find("year") is not None), "n.d.")
    title = text_of(meta.find("title-group/article-title"))
    doi = next((text_of(i) for i in meta.findall("article-id") if i.get("pub-id-type") == "doi"),
               "")
    journal = text_of(art.find("front/journal-meta/journal-title-group/journal-title"))
    lic_url = re.search(r"https?://creativecommons\.org/[^\s\"'<>]+", lic)
    name = cite_name(authors, year)

    lines = [f"# Abstract", clean(text_of(meta.find("abstract"))), ""]
    for sec_title, paragraphs in sections(body):
        if paragraphs:
            lines += [f"# {sec_title}", *paragraphs, ""]
    short = re.sub(r"[^\w\s-]", "", title)[:60].strip()
    (out / f"{name} - {short}.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"  {name}: {title[:70]} ({journal}) {sum(len(l.split()) for l in lines)} words")
    return {name: {"kind": "article", "title": title, "journal": journal, "year": year,
                   "authors": ", ".join(f"{s} {g[:1]}" if g else s for s, g in authors[:6])
                   + (" et al." if len(authors) > 6 else ""),
                   "doi": doi, "pmcid": pmcid,
                   "url": f"https://doi.org/{doi}" if doi else
                   f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
                   "license": lic_url.group(0).rstrip(".") if lic_url else "CC BY"}}


def get_articles():
    out = Path(ARTICLES_DIR)
    out.mkdir(parents=True, exist_ok=True)
    catalogue_path = out / "articles.json"
    catalogue = json.loads(catalogue_path.read_text()) if catalogue_path.exists() else {}
    have = {v["pmcid"] for v in catalogue.values()}
    for pmcid in ARTICLES:
        if pmcid in have:
            continue
        print(f"article: {pmcid}")
        catalogue.update(get_article(pmcid, out) or {})
    catalogue_path.write_text(json.dumps(catalogue, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    print(f"{len(catalogue)} articles in {out}/")


if __name__ == "__main__":
    get_books()
    get_articles()
