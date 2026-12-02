"""Select excerpts from business sections of SEC filings."""

import re
from dataclasses import dataclass, replace
from operator import itemgetter
from textwrap import wrap

from lxml import etree, html

from data.edgar import PROSPECTUS_FORMS


HEADING_ELEMENTS = {"h1", "h2", "h3", "h4", "h5", "h6"}
BOLD_ELEMENTS = HEADING_ELEMENTS | {"b", "strong"}
BLOCK_ELEMENTS = HEADING_ELEMENTS | {
    "article", "br", "div", "li", "p", "pre", "section", "td", "th", "tr",
}
HIDDEN_ELEMENTS = (
    "//head | //script | //style | //noscript | //*[@hidden or name()='ix:header' or name()='ix:hidden' "
    "or contains(translate(@style, ' ', ''), 'display:none')]"
)
SECTION_HEADINGS = {
    "10-K": (r"^item\s+1\b[.\s:\-–—]*business\b", r"^item\s+(?:1[abc]|2)\b"),
    "20-F": (r"^item\s+4\b[.\s:\-–—]*information\s+on\s+the\s+company\b", r"^item\s+(?:4a|5)\b"),
    **dict.fromkeys(PROSPECTUS_FORMS, (
        r"^(?:(?:our|description of)[^\S\n]+)?business(?:[^\S\n]+\d+)?$",
        r"^(?:management|our management|executive compensation)(?:[^\S\n]+\d+)?$",
    )),
}
BOLD_STYLE = re.compile(r"(?:^|;)\s*font-weight\s*:\s*(?:bold|[6-9]00)\b", re.IGNORECASE)
ABSOLUTE_STYLE = re.compile(r"(?:^|;)\s*position\s*:\s*absolute\s*(?:;|$)", re.IGNORECASE)
TOP_STYLE = re.compile(r"(?:^|;)\s*top\s*:\s*(\d+(?:\.\d+)?)pt\b", re.IGNORECASE)
LEFT_STYLE = re.compile(r"(?:^|;)\s*left\s*:\s*(\d+(?:\.\d+)?)pt\b", re.IGNORECASE)
LINE_HEIGHT_STYLE = re.compile(r"(?:^|;)\s*line-height\s*:\s*(\d+(?:\.\d+)?)pt\b", re.IGNORECASE)
NAVIGATION = re.compile(r"^(?:\d+|(?:back to )?table of contents)$", re.IGNORECASE)
OFFER_LANGUAGE = re.compile(
    r"\b(?:we|our company)\s+(?:also\s+)?(?:offer|sell|license|manufacture|provide|produce)\w*\b"
    r"|\bour\s+(?:[\w-]+\s+){0,3}(?:offerings|products|services|platforms)\b",
    re.IGNORECASE,
)
OFFER_HEADING = re.compile(
    r"\b(?:products?|services?|offerings?|portfolio|platforms?|solutions?|applications?|markets?|technology)\b",
    re.IGNORECASE,
)
FAMILY_HEADING = re.compile(
    r"\b(?:models?|products?)\s+(?:famil(?:y|ies)|classes|lines?|portfolio|range)\b",
    re.IGNORECASE,
)
PORTFOLIO_HEADING = re.compile(
    r"\b(?:(?:our|main|core|key)\s+(?:models|products|offerings)|"
    r"products and services|(?:direct|first[- ]party) applications)\b",
    re.IGNORECASE,
)
BUSINESS_LINE_OVERVIEW = re.compile(
    r"(?:(?:our|principal|reportable|operating)\s+)?(?:markets|businesses|business segments|segments|lines of business)",
    re.IGNORECASE,
)
COMPANY_OVERVIEW = re.compile(
    r"(?:our company|our business|business|company overview|business overview|overview|information on the company)",
    re.IGNORECASE,
)
OTHER_HEADING = re.compile(
    r"\b(?:competition|competitors|competitive|employees|human capital|intellectual property|"
    r"regulation|government|sustainability|risks?|properties|growth strategy|model releases|"
    r"platform features|context management)\b",
    re.IGNORECASE,
)
RELEASE_LANGUAGE = re.compile(r"\b(?:launched|shipped|introduced|available|portfolio|we also offer)\b", re.IGNORECASE)
BRAND_STYLE = re.compile(r"[™®]|\b[A-Z][a-z]+[A-Z][a-zA-Z0-9]+\b")
LIST_MARKER = re.compile(r"^[•●▪◦‣]\s*")
LIST_LABEL = re.compile(r"(?P<label>[A-Z][^!?]{1,79}?)[.:]\s+(?=\S)")
SENTENCE_BOUNDARY = re.compile(
    r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\bInc\.)(?<!\bLtd\.)(?<!\bCorp\.)(?<!\be\.g\.)(?<!\bi\.e\.)"
    r"\s+(?=[A-Z0-9•●▪◦‣])"
)
SENTENCE_END = re.compile(r"[.!?][\"'’”)]*$")
PASSAGE_CHARS = 1250
MAX_PASSAGES = 12
RESERVED_PORTFOLIO_PASSAGES = 6


@dataclass(frozen=True)
class FilingPassage:
    id: str
    section: str
    text: str
    sentences: tuple[str | None, ...]
    listed_products: tuple[str, ...]
    business_line: bool = False

    @property
    def product_priority(self) -> int:
        return max(_product_priority(self.section), int(self.business_line))

    @property
    def is_overview(self) -> bool:
        return bool(COMPANY_OVERVIEW.fullmatch(self.section) or BUSINESS_LINE_OVERVIEW.fullmatch(self.section))


@dataclass(frozen=True)
class TextBlock:
    text: str
    heading: bool
    list_item: bool = False


@dataclass(frozen=True)
class PositionedLine:
    page: etree._Element
    top: float
    left: float
    height: float

    def follows(self, previous: "PositionedLine") -> bool:
        return (
            self.page is previous.page
            and 0 < self.top - previous.top <= 1.8 * max(self.height, previous.height)
            and abs(self.left - previous.left) <= 24
        )


def _positioned_line(element: etree._Element) -> PositionedLine | None:
    style = element.get("style", "")
    font = element.find("font")
    page = element.getparent()
    if font is None or page is None or not ABSOLUTE_STYLE.search(style):
        return None
    top = TOP_STYLE.search(style)
    left = LEFT_STYLE.search(font.get("style", ""))
    height = LINE_HEIGHT_STYLE.search(style)
    if top and left and height:
        return PositionedLine(page, float(top[1]), float(left[1]), float(height[1]))
    return None


def _visible_blocks(document: bytes) -> list[TextBlock]:
    try:
        document.decode("utf-8")
        encoding = "utf-8"
    except UnicodeDecodeError:
        encoding = None
    tree = html.fromstring(document, parser=html.HTMLParser(encoding=encoding, no_network=True))
    for element in tree.xpath(HIDDEN_ELEMENTS):
        if element.getparent() is not None:
            element.drop_tree()

    blocks: list[TextBlock] = []
    parts: list[str] = []
    has_plain_text = False
    bold_depth = 0
    list_depth = 0
    line = None
    previous_line = None

    def flush() -> None:
        nonlocal has_plain_text, previous_line
        text = " ".join("".join(parts).split())
        if text:
            heading = (
                not has_plain_text
                and list_depth == 0
                and len(text) <= 180
                and len(text.split()) <= 16
                and not text.endswith((".", "?", "!"))
            )
            list_item = list_depth > 0 or bool(LIST_MARKER.match(text))
            # Some filings render each visual row in its own absolutely positioned div.
            if (
                line is not None and previous_line is not None and line.follows(previous_line)
                and not (heading or list_item or blocks[-1].heading)
                and not (NAVIGATION.fullmatch(text) or NAVIGATION.fullmatch(blocks[-1].text))
            ):
                previous = blocks[-1]
                separator = "" if previous.text.endswith("-") and text[0].islower() else " "
                blocks[-1] = TextBlock(previous.text + separator + text, False, previous.list_item)
            else:
                blocks.append(TextBlock(text, heading, list_item))
            previous_line = line
        parts.clear()
        has_plain_text = False

    for event, element in etree.iterwalk(tree, events=("start", "end")):
        if element.tag in BLOCK_ELEMENTS:
            flush()
        bold = isinstance(element.tag, str) and (
            element.tag in BOLD_ELEMENTS or BOLD_STYLE.search(element.get("style", ""))
        )
        if event == "start":
            if element.tag == "div":
                line = _positioned_line(element)
            bold_depth += bool(bold)
            list_depth += element.tag == "li"
            text = element.text if isinstance(element.tag, str) else None
        else:
            if element.tag == "div":
                line = None
            bold_depth -= bool(bold)
            list_depth -= element.tag == "li"
            text = element.tail
        if text:
            parts.append(text)
            has_plain_text |= bold_depth == 0 and bool(text.strip())
    flush()
    return blocks


def _business_blocks(blocks: list[TextBlock], form: str) -> list[TextBlock]:
    start_pattern, end_pattern = (re.compile(value, re.IGNORECASE | re.MULTILINE) for value in SECTION_HEADINGS[form])
    text = "\n".join(block.text for block in blocks)
    starts = list(start_pattern.finditer(text))
    spans = []
    for index, start in enumerate(starts):
        next_start = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        end = end_pattern.search(text, start.end(), next_start)
        spans.append((start.end(), end.start() if end else next_start))
    if not spans:
        return []
    # A table of contents may repeat the business heading and point to the real section.
    start, end = max(spans, key=lambda span: span[1] - span[0])
    selected = []
    offset = 0
    for block in blocks:
        block_end = offset + len(block.text)
        if offset < end and block_end > start:
            body = block.text[max(0, start - offset):end - offset].strip()
            if body and not NAVIGATION.fullmatch(body):
                selected.append(TextBlock(body, block.heading and body == block.text, block.list_item))
        if block_end >= end:
            break
        offset = block_end + 1
    return selected


def _product_priority(section: str) -> int:
    if OTHER_HEADING.search(section):
        return 0
    if FAMILY_HEADING.search(section):
        return 2
    return int(bool(PORTFOLIO_HEADING.search(section)))


def _list_label(block: TextBlock) -> tuple[str | None, int]:
    if not block.list_item:
        return None, 0
    marker = LIST_MARKER.match(block.text)
    start = marker.end() if marker else 0
    match = LIST_LABEL.match(block.text, start)
    if match is None:
        return None, 0
    label = match["label"]
    if len(label.split()) > 8 or label.split()[0].casefold() in {"a", "an", "we", "our", "these", "in"}:
        return None, 0
    return label, match.end()


def _passages(blocks: list[TextBlock], section: str) -> list[FilingPassage]:
    passages = []
    parts: list[str] = []
    sentences: list[str | None] = []
    labels: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal size
        if not parts:
            return
        passages.append(FilingPassage(
            f"p{len(passages) + 1}", section, "\n".join(parts), tuple(sentences), tuple(labels),
        ))
        parts.clear()
        sentences.clear()
        labels.clear()
        size = 0

    def append(text: str, complete: bool) -> None:
        nonlocal size
        if size + len(text) + bool(parts) > PASSAGE_CHARS:
            flush()
        size += len(text) + bool(parts)
        parts.append(text)
        sentences.append(text if complete else None)

    for block in blocks:
        if block.heading:
            flush()
            section = block.text
            continue
        label, prefix_end = _list_label(block)
        if label and _product_priority(section):
            flush()
        block_sentences = SENTENCE_BOUNDARY.split(block.text[prefix_end:])
        if prefix_end:
            block_sentences[0] = block.text[:prefix_end] + block_sentences[0]
        for index, sentence in enumerate(block_sentences):
            if len(sentence) > PASSAGE_CHARS:
                for part in wrap(sentence, width=PASSAGE_CHARS, break_on_hyphens=False):
                    append(part, False)
                continue
            complete = bool(SENTENCE_END.search(sentence))
            append(sentence, complete)
            if index == 0 and label and complete:
                labels.append(label)
    flush()
    return passages


def _product_score(passage: FilingPassage) -> int:
    return (
        2 * bool(OFFER_HEADING.search(passage.section))
        + 2 * passage.business_line
        + 3 * bool(OFFER_LANGUAGE.search(passage.text))
        + bool(RELEASE_LANGUAGE.search(passage.text))
        + bool(BRAND_STYLE.search(passage.text))
        - 4 * bool(OTHER_HEADING.search(passage.section))
        - 2 * passage.is_overview
    )


def business_passages(document: bytes, form: str) -> list[FilingPassage]:
    """Return bounded passages while distributing coverage across subsections."""
    if form not in SECTION_HEADINGS:
        return []
    try:
        blocks = _business_blocks(_visible_blocks(document), form)
    except etree.ParserError:
        return []

    section = "Information on the Company" if form == "20-F" else "Business"
    passages = _passages(blocks, section)
    business_line_text = " ".join(
        passage.text for passage in passages if BUSINESS_LINE_OVERVIEW.fullmatch(passage.section)
    )
    if business_line_text:
        business_line_sections = {
            heading for heading in {passage.section for passage in passages}
            if not (COMPANY_OVERVIEW.fullmatch(heading) or BUSINESS_LINE_OVERVIEW.fullmatch(heading))
            and not OTHER_HEADING.search(heading)
            and re.search(rf"(?<!\w){re.escape(heading)}(?!\w)", business_line_text, re.IGNORECASE)
        }
        passages = [
            replace(passage, business_line=True) if passage.section in business_line_sections else passage
            for passage in passages
        ]
    scored = sorted(((_product_score(passage), passage) for passage in passages), key=itemgetter(0), reverse=True)
    groups: dict[str, list[tuple[int, FilingPassage]]] = {}
    for score, passage in scored:
        groups.setdefault(passage.section, []).append((score, passage))

    # Give other subsections a chance without displacing stronger evidence with every new heading.
    weighted = [
        (score - 2 * position, passage)
        for group in groups.values()
        for position, (score, passage) in enumerate(group)
    ]
    ranked = sorted(weighted, key=itemgetter(0), reverse=True)
    # Keep room for explicitly listed products even when other sections have more offer keywords.
    portfolio = [
        (passage.product_priority, bool(passage.listed_products), -position, passage)
        for group in groups.values()
        for position, (_, passage) in enumerate(group)
        if passage.product_priority
    ]
    portfolio.sort(key=itemgetter(0, 1, 2), reverse=True)
    selected = {passage.id for _, _, _, passage in portfolio[:RESERVED_PORTFOLIO_PASSAGES]}
    for _, passage in ranked:
        if len(selected) == MAX_PASSAGES:
            break
        selected.add(passage.id)
    return [passage for _, passage in ranked if passage.id in selected]
