"""get_sources.py: only freely licensed articles are kept, and their text is cleaned up
(no citation markers, tables or methods sections). No internet needed."""
import xml.etree.ElementTree as ET

import get_sources as gs

ARTICLE = """<body>
<sec><title>1. Introduction</title><p>Habits form through repetition <xref ref-type="bibr">12</xref>.
Repeating a behaviour in a stable context (<xref>3</xref>; <xref>4</xref>) helps.</p></sec>
<sec><title>2. Methods</title><p>We recruited ninety-six students from a large university.</p>
 <sec><title>2.1. Participants</title><p>Participants were aged eighteen to thirty years old.</p></sec></sec>
<sec><title>3. Results</title><p>Automaticity rose over sixty-six days on average.</p>
<table-wrap><table><tr><td>secret table text</td></tr></table></table-wrap></sec>
<sec><title>Funding</title><p>This work was funded by a grant from a council.</p></sec>
</body>"""


def test_only_results_and_discussion_style_sections_are_kept():
    found = list(gs.sections(ET.fromstring(ARTICLE)))
    assert [title for title, _ in found] == ["1. Introduction", "3. Results"]
    intro, results = found[0][1][0], found[1][1][0]
    assert intro == ("Habits form through repetition. Repeating a behaviour in a stable "
                     "context helps.")
    assert "secret" not in results


def test_license_check():
    ok = ['<license xlink:href="https://creativecommons.org/licenses/by/4.0/">',
          "This is an open access article under the CC BY license", "CC0 1.0"]
    not_ok = ['<license xlink:href="https://creativecommons.org/licenses/by-nc/4.0/">',
              "distributed under CC BY-NC", "© British Journal of General Practice 2012"]
    assert all(gs.OPEN_LICENSE.search(text) for text in ok)
    assert not any(gs.OPEN_LICENSE.search(text) for text in not_ok)


def test_citation_names():
    assert gs.cite_name([("Duckworth", "A")], "2012") == "Duckworth 2012"
    assert gs.cite_name([("Oettingen", "G"), ("Schwörer", "B")], "2013") == \
        "Oettingen and Schwörer 2013"
    assert gs.cite_name([("Singh", "B"), ("Murphy", "A"), ("Maher", "C")], "2024") == \
        "Singh et al. 2024"
