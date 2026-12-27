"""The documentation index should link every module deep dive."""

import re
from pathlib import Path


def test_module_index_covers_every_module_page() -> None:
    docs = Path(__file__).resolve().parents[2] / "docs"
    readme = (docs / "README.md").read_text(encoding="utf-8")
    _, heading, rest = readme.partition("Module-specific deep dives")
    assert heading, "Module-specific deep dives section is missing"
    section = rest.split("\n\n", 1)[0]
    linked = set(re.findall(r"\]\(modules/([^/)]+\.md)\)", section))
    pages = {page.name for page in (docs / "modules").glob("*.md")}
    assert linked == pages, f"Missing: {pages - linked}; stale: {linked - pages}"
