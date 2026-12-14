"""SOW QA: the Statement of Work PDF, in the format of SonaMation's standard SOW.

Measured from the reference document: Source Serif 4 Semibold headings, IBM
Plex Sans body text (both bundled under the SIL Open Font License, see
``fonts/``), warm off-white pages, a teal accent, small letter-spaced labels
("01", "WORKSTREAM 1"), a dark scope box on the cover, beige FEE boxes, teal
pills ("6 meetings", "Optional"), dark numbered badges, hairline rules and
tables with uppercase grey headers. No running header or footer, as in the
reference; a DRAFT tag marks every page until the SOW is ready to send.

Order: cover, executive summary with the Scope Overview, Scope at a Glance,
one section per workstream, the implementation plan, responsibilities,
assumptions and exclusions, pricing and commercial terms, the appendices
(requirements traceability, glossary) and the signatures. Empty fields print
nothing. Every number and sentence comes from sow_qa.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from archscope_domain import sow_qa as sq
from archscope_domain.sow_clauses import included_clauses

FONTS = Path(__file__).with_name("fonts")

BG = (251, 250, 246)
INK = (22, 32, 42)
BODY = (45, 53, 63)
MUTED = (108, 116, 125)
LABEL = (92, 100, 110)
TEAL = (21, 106, 96)
TEAL_SOFT = (128, 196, 186)
TEAL_TINT = (221, 238, 235)
STEEL = (44, 110, 160)
BEIGE = (240, 237, 230)
RULE = (221, 218, 210)
WHITE = (255, 255, 255)
AMBER = (252, 242, 222)
AMBER_TEXT = (143, 88, 18)
GREY_BAR = (143, 150, 158)

SERIF = "SourceSerif"
SANS = "Plex"
SANS_MEDIUM = "PlexMedium"
BODY_SIZE = 10.8
LH = 6.35  # body line height, mm
TABLE_SIZE = 9.5
TLH = 5.1  # table line height, mm
ROW_PAD = 3.6  # table cell padding above and below, mm


def _date(value: str) -> str:
    """'2026-10-13' as 'October 13, 2026' (other text unchanged)."""
    try:
        d = dt.date.fromisoformat(value[:10])
    except ValueError:
        return value
    return f"{d:%B} {d.day}, {d.year}"


class SowPDF(FPDF):
    def __init__(self, sow: dict[str, Any]):
        super().__init__(orientation="P", unit="mm", format="Letter")
        self.add_font(SERIF, "", str(FONTS / "SourceSerif4-Regular.ttf"))
        self.add_font(SERIF, "B", str(FONTS / "SourceSerif4-Semibold.ttf"))
        self.add_font(SANS, "", str(FONTS / "IBMPlexSans-Regular.ttf"))
        self.add_font(SANS, "B", str(FONTS / "IBMPlexSans-SemiBold.ttf"))
        self.add_font(SANS, "I", str(FONTS / "IBMPlexSans-Italic.ttf"))
        self.add_font(SANS_MEDIUM, "", str(FONTS / "IBMPlexSans-Medium.ttf"))
        self.sow = sow
        self.client = sq.text((sow.get("client") or {}).get("company")) or "the client"
        self.seller = sq.text((sow.get("seller") or {}).get("company")) or "SonaMation"
        self.draft = not sq.is_ready(sow)
        self.section_no = 0
        self.set_margins(19, 18, 19)
        self.set_auto_page_break(auto=True, margin=16)
        self.set_title(self.t(f"{sow.get('title', '')} - {sow.get('document_label', '')}"))
        self.set_author(self.seller)

    # ---- basics ----

    def t(self, value: Any) -> str:
        return sq.fill(self.sow, sq.text(value))

    @property
    def cw(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def multi_cell(self, w: float, h: float | None = None, text: str = "", *, align: str = "L", **kwargs: Any) -> Any:  # type: ignore[override]
        # Left-aligned, like the reference SOW (fpdf2 justifies by default).
        return super().multi_cell(w, h, text, align=align, **kwargs)

    def header(self) -> None:
        self.set_fill_color(*BG)
        self.rect(0, 0, self.w, self.h, style="F")
        if self.draft:
            self.set_xy(self.w - self.r_margin - 16, 7)
            self.pill("DRAFT", fill=AMBER, color=AMBER_TEXT, size=6.5)
        self.set_xy(self.l_margin, self.t_margin)

    def ensure(self, height: float) -> None:
        if self.get_y() + height > self.page_break_trigger:
            self.add_page()

    def font(self, family: str = SANS, style: str = "", size: float = BODY_SIZE, color: tuple[int, int, int] = BODY) -> None:
        self.set_font(family, style, size)
        self.set_text_color(*color)

    def measure(self, width: float, value: str, line_height: float = LH) -> float:
        if not value:
            return 0.0
        lines = self.multi_cell(width, line_height, value, dry_run=True, output="LINES")
        return len(lines) * line_height

    def eyebrow(
        self, value: str, *, color: tuple[int, int, int] = TEAL, size: float = 7.6, spacing: float = 0.9, width: float = 0
    ) -> None:
        self.font(SANS, "B", size, color)
        self.set_char_spacing(spacing)
        self.cell(width, 4, self.t(value).upper())
        self.set_char_spacing(0)

    def pill(
        self,
        value: str,
        *,
        fill: tuple[int, int, int] = TEAL_TINT,
        color: tuple[int, int, int] = TEAL,
        size: float = 7.2,
        outline: bool = False,
        height: float = 5.0,
    ) -> float:
        """A small rounded tag at the current position; returns its width."""
        self.font(SANS, "B", size, color)
        label = self.t(value)
        w = self.get_string_width(label) + 6
        x, y = self.get_x(), self.get_y()
        if outline:
            self.set_draw_color(*color)
            self.set_line_width(0.3)
            self.rect(x, y, w, height, style="D", round_corners=True, corner_radius=height / 2)
        else:
            self.set_fill_color(*fill)
            self.rect(x, y, w, height, style="F", round_corners=True, corner_radius=height / 2)
        self.set_xy(x, y + (height - 4) / 2)
        self.cell(w, 4, label, align="C")
        self.set_xy(x + w, y)
        return w

    def badge(self, x: float, y: float, value: str, *, dark: bool = False, size: float = 4.6) -> None:
        self.set_fill_color(*(INK if dark else TEAL_TINT))
        self.rect(x, y, size, size, style="F", round_corners=True, corner_radius=1)
        self.font(SANS, "B", 7.2, WHITE if dark else TEAL)
        self.set_xy(x, y + (size - 4) / 2)
        self.cell(size, 4, self.t(value), align="C")

    def rule(self, *, dark: bool = False) -> None:
        self.set_draw_color(*(INK if dark else RULE))
        self.set_line_width(0.4 if dark else 0.2)
        y = self.get_y()
        self.line(self.l_margin, y, self.w - self.r_margin, y)

    # ---- text blocks ----

    def section(self, title: str, eyebrow: str = "") -> None:
        """A numbered section: dark rule, then "01" with the serif title (an eyebrow line above it for workstreams)."""
        self.section_no += 1
        number = f"{self.section_no:02d}"
        self.ensure(75 if eyebrow else 45)  # a workstream keeps its title with its FEE box
        if self.get_y() > self.t_margin + 1:
            self.ln(9)
        self.rule(dark=True)
        self.start_section(self.t(f"{number} {title}"), level=0)
        title_x = self.l_margin + 11.2
        if eyebrow:
            self.set_xy(self.l_margin, self.get_y() + 6)
            self.eyebrow(number, size=8.2, spacing=0.4, width=11.2)
            self.eyebrow(eyebrow, size=8.2, spacing=1.0)
            self.set_xy(title_x, self.get_y() + 5.5)
            self.font(SERIF, "B", 22, INK)
            self.multi_cell(112, 9.6, self.t(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        else:
            top = self.get_y() + 8
            self.set_xy(self.l_margin, top + 3.4)
            self.eyebrow(number, size=8.2, spacing=0.4, width=11.2)
            self.set_xy(title_x, top)
            self.font(SERIF, "B", 25, INK)
            self.multi_cell(self.cw - 11.2, 10.6, self.t(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(4)

    def h3(self, title: str, pill: str = "", *, keep: float = 22) -> None:
        self.ensure(keep)
        self.ln(4.5)
        self.font(SERIF, "B", 14.5, INK)
        label = self.t(title)
        y = self.get_y()
        width = self.get_string_width(label)
        self.cell(width + 3, 7, label)
        if pill:
            self.set_xy(self.l_margin + width + 3, y + 1)
            self.pill(pill)
        self.set_xy(self.l_margin, y + 9.5)

    def para(self, value: Any, *, size: float = BODY_SIZE, color: tuple[int, int, int] = BODY, line_height: float = LH) -> None:
        body = sq.text(value)
        if not body:
            return
        for block in [b.strip() for b in body.replace("\r", "").split("\n\n") if b.strip()]:
            items = [ln.strip()[2:] for ln in block.splitlines() if ln.strip().startswith(("- ", "* "))]
            if items and len(items) == len(block.splitlines()):
                self.bullets(items)
                continue
            self.font(SANS, "", size, color)
            self.multi_cell(0, line_height, self.t(" ".join(block.split("\n"))), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.ln(3.2)

    def bullets(self, items: list[str], *, size: float = BODY_SIZE) -> None:
        for item in [i for i in items if sq.text(i)]:
            self.font(SANS, "", size, BODY)
            value = self.t(item)
            height = self.measure(self.cw - 5.2, value)
            self.ensure(height + 1.5)
            y = self.get_y()
            self.set_fill_color(*TEAL)
            self.ellipse(self.l_margin + 0.9, y + 2.3, 1.45, 1.45, style="F")
            self.set_xy(self.l_margin + 5.2, y)
            self.multi_cell(self.cw - 5.2, LH, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.ln(2.3)
        self.ln(1.2)

    def boxed(
        self,
        label: str,
        body: str,
        *,
        fill: tuple[int, int, int] = BEIGE,
        label_color: tuple[int, int, int] = TEAL,
        text_color: tuple[int, int, int] = BODY,
        width: float | None = None,
        x: float | None = None,
        y: float | None = None,
        min_height: float = 0,
    ) -> float:
        """A rounded box with an uppercase label and a paragraph; returns its height."""
        width = width or self.cw
        x = self.l_margin if x is None else x
        self.font(SANS, "", BODY_SIZE, text_color)
        value = self.t(body)
        label_lines = self.multi_cell(width - 10.4, 4.6, self.t(label).upper(), dry_run=True, output="LINES") if label else []
        height = max(min_height, 5.4 + len(label_lines) * 4.6 + 1.6 + self.measure(width - 10.4, value) + 5)
        if y is None:
            self.ensure(height + 2)
            y = self.get_y()
        self.set_fill_color(*fill)
        self.rect(x, y, width, height, style="F", round_corners=True, corner_radius=2.2)
        self.set_xy(x + 5.2, y + 5.4)
        self.font(SANS, "B", 7.6, label_color)
        self.set_char_spacing(0.9)
        self.multi_cell(width - 10.4, 4.6, self.t(label).upper(), new_x=XPos.LEFT, new_y=YPos.NEXT)
        self.set_char_spacing(0)
        self.set_xy(x + 5.2, self.get_y() + 1.6)
        self.font(SANS, "", BODY_SIZE, text_color)
        self.multi_cell(width - 10.4, LH, value, new_x=XPos.LEFT, new_y=YPos.NEXT)
        self.set_xy(self.l_margin, y + height + 3.5)
        return height

    # ---- tables ----

    def grid(
        self,
        columns: list[tuple[str, float, str]],
        rows: list[list[str]],
        *,
        size: float = TABLE_SIZE,
        dark_last: bool = False,
        dark_badges: bool = False,
    ) -> None:
        """Columns are (header, width share, style). Styles: "num" (a badge only), "numname" (a badge,
        then the text in bold), "bold", "text", "muted" and "right" (bold, right-aligned).
        Rows whose first cell starts with "~" print every column muted (optional or excluded lines)."""
        rows = [r for r in rows if any(sq.text(c) for c in r)]
        if not rows:
            return
        total = sum(c[1] for c in columns)
        widths = [self.cw * c[1] / total for c in columns]
        badge_w = 6.6

        def head() -> None:
            self.font(SANS, "B", 7.3, LABEL)
            self.set_char_spacing(0.7)
            x = self.l_margin
            y = self.get_y()
            heights = []
            for (label, _, _), w in zip(columns, widths, strict=True):
                lines = self.multi_cell(w - 3, 3.8, label.upper(), dry_run=True, output="LINES") if label else []
                heights.append(len(lines) * 3.8)
            top = y + max(heights) - 3.8 if heights else y
            for (label, _, style), w, h in zip(columns, widths, heights, strict=True):
                self.set_xy(x, top - h + 3.8)
                if label:
                    self.multi_cell(
                        w - 3, 3.8, label.upper(), align="R" if style == "right" else "L", new_x=XPos.LEFT, new_y=YPos.NEXT
                    )
                x += w
            self.set_char_spacing(0)
            self.set_y(top + 3.8 + 2.4)
            self.rule(dark=True)

        self.ensure(26)
        head()
        for i, raw in enumerate(rows):
            muted_row = sq.text(raw[0]).startswith("~")
            texts = [self.t(c).lstrip("~") if j == 0 else self.t(c) for j, c in enumerate(raw)]
            heights = []
            for (_, _, style), w, value in zip(columns, widths, texts, strict=True):
                if style == "num":
                    heights.append(4.6)
                    continue
                inner = w - 3 - (badge_w if style == "numname" else 0)
                weight = "B" if style in ("bold", "right", "numname") and not muted_row else ""
                self.font(SANS, weight, size)
                shown = value.partition("\t")[2] if style == "numname" else value
                heights.append(self.measure(inner, shown, TLH))
            row_h = max(heights) + 2 * ROW_PAD
            if self.get_y() + row_h > self.page_break_trigger:
                self.add_page()
                head()
            y = self.get_y() + ROW_PAD
            x = self.l_margin
            dark = dark_badges or (dark_last and i == len(rows) - 1)
            for (_, _, style), w, value in zip(columns, widths, texts, strict=True):
                if style in ("num", "numname"):
                    if value and style == "num":
                        self.badge(x, y + 0.1, value, dark=dark)
                    elif style == "numname":
                        number, _, name = value.partition("\t")
                        self.badge(x, y + 0.1, number, dark=dark)
                        self.font(SANS, "B", size, INK)
                        self.set_xy(x + badge_w, y)
                        self.multi_cell(w - 3 - badge_w, TLH, name, new_x=XPos.LEFT, new_y=YPos.NEXT)
                else:
                    strong = style in ("bold", "right") and not muted_row
                    color = MUTED if muted_row or style == "muted" else INK if strong else BODY
                    self.font(SANS, "B" if strong else "", size, color)
                    self.set_xy(x, y)
                    self.multi_cell(w - 3, TLH, value, align="R" if style == "right" else "L", new_x=XPos.LEFT, new_y=YPos.NEXT)
                x += w
            self.set_y(y - ROW_PAD + row_h)
            self.rule()
        self.ln(5)


# ---- sections ----------------------------------------------------------------------------------


def _cover(pdf: SowPDF) -> None:
    s = pdf.sow
    pdf.add_page()
    pdf.set_xy(pdf.l_margin, 19.5)
    pdf.eyebrow(pdf.seller, color=INK, size=8.6, spacing=2.6)
    pdf.set_y(28)
    pdf.rule()
    pdf.set_y(64)
    width = pdf.cw * 0.86
    pdf.font(SERIF, "B", 34, INK)
    pdf.multi_cell(width, 14.2, pdf.t(s.get("title")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    if sq.text(s.get("title_accent")):
        pdf.font(SERIF, "B", 34, TEAL)
        pdf.multi_cell(width, 14.2, pdf.t(s.get("title_accent")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)
    pdf.font(SERIF, "", 21, LABEL)
    pdf.cell(0, 10, pdf.t(s.get("document_label") or "Statement of Work"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_y(max(pdf.get_y() + 9, 150))
    pdf.rule(dark=True)
    y = pdf.get_y() + 6.5
    columns = [("Prepared for", pdf.client), ("Prepared by", pdf.seller), ("Date", _date(sq.text(s.get("prepared_date"))))]
    col = pdf.cw / 3
    bottom = y
    for i, (label, value) in enumerate(columns):
        pdf.set_xy(pdf.l_margin + i * col, y)
        pdf.eyebrow(label, color=LABEL, size=7.2, spacing=0.8)
        pdf.set_xy(pdf.l_margin + i * col, y + 5.6)
        pdf.font(SANS_MEDIUM, "", 10.5, INK)
        pdf.multi_cell(col - 4, 5.2, pdf.t(value), new_x=XPos.LEFT, new_y=YPos.NEXT)
        bottom = max(bottom, pdf.get_y())
    pdf.set_y(bottom + 6)
    pdf.rule()
    summary = sq.scope_summary(s)
    if summary:
        pdf.font(SANS, "", 10.5, WHITE)
        value = pdf.t(summary)
        height = pdf.measure(pdf.cw - 10.4, value, 6.4) + 11
        top = pdf.h - 19 - height
        pdf.set_fill_color(*INK)
        pdf.rect(pdf.l_margin, top, pdf.cw, height, style="F", round_corners=True, corner_radius=2.2)
        pdf.set_xy(pdf.l_margin + 5.2, top + 5.5)
        pdf.font(SANS, "", 10.5, (226, 232, 238))
        pdf.multi_cell(pdf.cw - 10.4, 6.4, value)


def _executive_summary(pdf: SowPDF) -> None:
    s = pdf.sow
    pdf.add_page()
    ws = sq.workstreams(s)
    if not (sq.text(s.get("executive_summary")) or ws):
        return  # nothing to say: no empty heading
    pdf.section("Executive Summary")
    pdf.para(s.get("executive_summary"))
    if ws:
        pdf.h3("Scope Overview")
        pdf.grid(
            [("No.", 0.62, "num"), ("Primary outcome", 4.3, "bold"), ("Key quantities", 4.3, "text")],
            [[str(w["number"]), sq.text(w.get("outcome")) or sq.text(w.get("name")), sq.key_quantities(s, w)] for w in ws],
            dark_badges=True,
        )


def _scope_at_a_glance(pdf: SowPDF) -> None:
    groups = sq.scope_by_status(pdf.sow)
    if not any(groups.values()):
        return
    pdf.section("Scope at a Glance")
    pdf.para(
        "Every item in this SOW sits in exactly one of the groups below. Items carry an ID (S-1, S-2…) so a question or change "
        "request can refer to them directly."
    )
    hints = {
        sq.SCOPE_IN: "Included, up to the stated limit.",
        sq.SCOPE_OUT: "Not included; available only through a change order.",
        sq.SCOPE_OPTIONAL: "Priced separately; can be added.",
        sq.SCOPE_CLIENT: "Provided by the client.",
    }
    for status in sq.SCOPE_STATUSES:
        items = groups[status]
        if not items:
            continue
        pdf.h3(status, f"{len(items)} item{'s' if len(items) != 1 else ''}", keep=48)
        pdf.font(SANS, "", 9, MUTED)
        pdf.cell(0, 4.5, hints[status], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(2)
        pdf.grid(
            [("ID", 0.75, "bold"), ("Item", 5.0, "text"), ("Limit", 2.2, "muted"), ("Workstream", 1.7, "muted")],
            [
                [
                    sq.text(r.get("id")),
                    sq.text(r.get("item")),
                    sq.text(r.get("quantity")),
                    sq.text(r.get("workstream")) or "General",
                ]
                for r in items
            ],
            size=8.8,
        )


def _meeting_plan(pdf: SowPDF, plan: dict[str, Any]) -> None:
    sessions = [x for x in plan.get("sessions") or [] if sq.text(x.get("session"))]
    if not sessions:
        return
    kind = plan.get("kind") or sq.PLAN_STRATEGY
    pdf.h3(sq.text(plan.get("title")) or "Meetings", f"{len(sessions)} meeting{'s' if len(sessions) != 1 else ''}", keep=40)
    numbered = [(str(i + 1), x) for i, x in enumerate(sessions)]
    if kind == sq.PLAN_DECISIONS:
        pdf.grid(
            [("Meeting", 1.0, "num"), ("Implementation topics", 2.9, "bold"), ("Required decisions and outputs", 5.4, "text")],
            [
                [n, sq.text(x.get("session")), " ".join(p for p in (sq.text(x.get("topics")), sq.text(x.get("outputs"))) if p)]
                for n, x in numbered
            ],
        )
    elif kind == sq.PLAN_TRAINING:
        pdf.grid(
            [
                ("Session", 2.25, "numname"),
                ("Duration", 1.45, "muted"),
                ("Audience and training topics", 3.0, "text"),
                ("Expected outcome", 2.8, "muted"),
            ],
            [
                [
                    f"{n}\t{sq.text(x.get('session'))}",
                    sq.text(x.get("duration")),
                    (f"{sq.text(x.get('audience'))}: " if sq.text(x.get("audience")) else "") + sq.text(x.get("topics")),
                    sq.text(x.get("outputs")),
                ]
                for n, x in numbered
            ],
        )
    else:
        pdf.grid(
            [
                ("Session", 2.25, "numname"),
                ("Duration", 1.2, "muted"),
                ("Implementation topics", 3.15, "text"),
                ("Outputs", 2.9, "muted"),
            ],
            [
                [
                    f"{n}\t{sq.text(x.get('session'))}",
                    sq.text(x.get("duration")),
                    sq.text(x.get("topics")),
                    sq.text(x.get("outputs")),
                ]
                for n, x in numbered
            ],
        )


def _option_box(pdf: SowPDF, option: dict[str, Any]) -> None:
    """The heading with an "Optional" tag, then a dashed box with the price and what it includes."""
    s = pdf.sow
    currency = sq.text(s.get("currency")) or "USD"
    bundle = bool((s.get("bundle") or {}).get("applies"))
    price, bundled = sq.num(option.get("price")), sq.num(option.get("bundled_price"))
    name = sq.text(option.get("name"))
    pricing = (
        f"The {sq.in_sentence(name if name.lower().startswith('optional') else 'optional ' + name)} has a standard value of {sq.money(price, currency)}"
        if price and name
        else ""
    )
    if pricing and bundle and 0 < bundled < price:
        pricing += f" and is discounted to {sq.money(bundled, currency)} {sq.text((s.get('bundle') or {}).get('label'))}".rstrip()
    body = " ".join(p for p in (f"{pricing}." if pricing else "", sq.text(option.get("description"))) if p)
    items = sq.lines(option.get("items"))
    if items and body:
        body += " It includes:"
    pdf.h3(name if name.lower().startswith("optional") else f"Optional {name}", "Optional", keep=50)
    inner = pdf.cw - 10.4
    pdf.font(SANS, "", BODY_SIZE)
    height = 5.2 + pdf.measure(inner, pdf.t(body)) + 3.2 + sum(pdf.measure(inner - 5.2, pdf.t(i)) + 1.6 for i in items) + 4
    top = pdf.get_y()
    if top + height <= pdf.page_break_trigger:
        pdf.set_draw_color(*GREY_BAR)
        pdf.set_line_width(0.25)
        pdf.set_dash_pattern(dash=0.9, gap=0.7)
        pdf.rect(pdf.l_margin, top, pdf.cw, height, style="D", round_corners=True, corner_radius=2.2)
        pdf.set_dash_pattern()
    pdf.set_xy(pdf.l_margin + 5.2, top + 5.2)
    left, right = pdf.l_margin, pdf.r_margin
    pdf.set_left_margin(left + 5.2)
    pdf.set_right_margin(right + 5.2)
    pdf.para(body)
    pdf.bullets(items)
    pdf.set_left_margin(left)
    pdf.set_right_margin(right)
    pdf.set_y(max(pdf.get_y(), top + height) + 6)


def _schedule_style(cadence: str) -> tuple[tuple[int, int, int], tuple[int, int, int], bool]:
    """Pill colours as in the reference: minutes teal, hours blue, nightly dark, on demand outlined."""
    c = cadence.lower()
    if "demand" in c:
        return WHITE, INK, True
    if "night" in c or "daily" in c or "week" in c:
        return INK, WHITE, False
    if "hour" in c:
        return STEEL, WHITE, False
    return TEAL, WHITE, False


def _integration(pdf: SowPDF, integration: dict[str, Any]) -> None:
    areas = [a for a in integration.get("sync_areas") or [] if sq.text(a.get("name"))]
    if areas:
        pdf.h3("Included Scope")
    for n, area in enumerate(areas, 1):
        pdf.ensure(30)
        y = pdf.get_y() + 1
        pdf.badge(pdf.l_margin, y + 0.4, str(n), dark=True)
        pdf.set_xy(pdf.l_margin + 6.6, y)
        pdf.font(SANS, "B", 10.5, INK)
        pdf.cell(0, 5.4, pdf.t(area.get("name")))
        pdf.set_y(y + 8.5)
        pdf.para(area.get("description"))
        objects = [o for o in area.get("objects") or [] if sq.text(o.get("object"))]
        for i in range(0, len(objects), 2):
            pair = objects[i : i + 2]
            box_w = (pdf.cw - 3.6) / 2
            pdf.font(SANS, "", 10.2)
            height = max(
                9.5 + sum(pdf.measure(box_w - 14, pdf.t(f), 5.6) + 1.6 for f in sq.lines(o.get("fields"))) + 3.5 for o in pair
            )
            pdf.ensure(height + 4)
            top = pdf.get_y()
            for j, obj in enumerate(pair):
                x = pdf.l_margin + j * (box_w + 3.6)
                pdf.set_fill_color(*WHITE)
                pdf.set_draw_color(*RULE)
                pdf.set_line_width(0.25)
                pdf.rect(x, top, box_w, height, style="DF", round_corners=True, corner_radius=2.2)
                pdf.set_xy(x + 4.6, top + 4.4)
                pdf.eyebrow(obj.get("object"), size=7.6, spacing=0.9)
                fy = top + 10.4
                for field in sq.lines(obj.get("fields")):
                    pdf.set_fill_color(*TEAL)
                    pdf.ellipse(x + 5, fy + 2.1, 1.4, 1.4, style="F")
                    pdf.set_xy(x + 9.6, fy)
                    pdf.font(SANS, "", 10.2, BODY)
                    pdf.multi_cell(box_w - 14, 5.6, pdf.t(field), new_x=XPos.LEFT, new_y=YPos.NEXT)
                    fy = pdf.get_y() + 1.6
            pdf.set_y(top + height + 3.6)
        pdf.ln(2)
    schedule = [r for r in integration.get("schedule") or [] if sq.text(r.get("cadence")) or sq.text(r.get("what"))]
    if schedule:
        pdf.h3("Synchronization Schedule and Change Handling")
        pill_w = 37.0
        pdf.rule()
        for r in schedule:
            cadence = sq.text(r.get("cadence"))
            fill, color, outline = _schedule_style(cadence)
            pdf.font(SANS, "", BODY_SIZE)
            value = pdf.t(r.get("what"))
            text_h = pdf.measure(pdf.cw - pill_w - 4.6, value)
            pdf.font(SANS, "B", 7.8)
            pdf.set_char_spacing(0.8)
            label_lines = pdf.multi_cell(pill_w - 4, 3.9, cadence.upper(), dry_run=True, output="LINES")
            pdf.set_char_spacing(0)
            pill_h = max(6.8, len(label_lines) * 3.9 + 2.9)
            row_h = max(text_h, pill_h) + 7
            pdf.ensure(row_h)
            y = pdf.get_y() + 3.4
            if outline:
                pdf.set_draw_color(*color)
                pdf.set_line_width(0.3)
                pdf.rect(pdf.l_margin, y, pill_w, pill_h, style="D", round_corners=True, corner_radius=1.4)
            else:
                pdf.set_fill_color(*fill)
                pdf.rect(pdf.l_margin, y, pill_w, pill_h, style="F", round_corners=True, corner_radius=1.4)
            pdf.set_xy(pdf.l_margin + 2, y + (pill_h - len(label_lines) * 3.9) / 2)
            pdf.font(SANS, "B", 7.8, color)
            pdf.set_char_spacing(0.8)
            pdf.multi_cell(pill_w - 4, 3.9, cadence.upper(), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
            pdf.set_char_spacing(0)
            pdf.set_xy(pdf.l_margin + pill_w + 4.6, y - 0.4)
            pdf.font(SANS, "", BODY_SIZE, BODY)
            pdf.multi_cell(pdf.cw - pill_w - 4.6, LH, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_y(y - 3.4 + row_h)
            pdf.rule()
        pdf.ln(4)
        pdf.para(integration.get("schedule_notes"))
    if sq.text(integration.get("matching")):
        pdf.h3("Record Matching")
        pdf.para(integration.get("matching"))
    truth = [r for r in integration.get("source_of_truth") or [] if sq.text(r.get("system")) or sq.text(r.get("owns"))]
    if truth:
        pdf.h3("Source of Truth")
        per_row = min(3, len(truth))
        for i in range(0, len(truth), per_row):
            chunk = truth[i : i + per_row]
            box_w = (pdf.cw - 3.6 * (per_row - 1)) / per_row
            pdf.font(SANS, "", BODY_SIZE)
            height = max(pdf.measure(box_w - 9.2, pdf.t(r.get("owns"))) for r in chunk) + 15
            pdf.ensure(height + 4)
            top = pdf.get_y()
            for j, r in enumerate(chunk):
                x = pdf.l_margin + j * (box_w + 3.6)
                pdf.set_fill_color(*WHITE)
                pdf.set_draw_color(*RULE)
                pdf.set_line_width(0.25)
                pdf.rect(x, top, box_w, height, style="DF", round_corners=True, corner_radius=2.2)
                pdf.set_xy(x + 4.6, top + 4.6)
                pdf.eyebrow(r.get("system"), size=7.6, spacing=0.9)
                pdf.set_xy(x + 4.6, top + 10.2)
                pdf.font(SANS, "", BODY_SIZE, BODY)
                pdf.multi_cell(box_w - 9.2, LH, pdf.t(r.get("owns")), new_x=XPos.LEFT, new_y=YPos.NEXT)
            pdf.set_y(top + height + 4)
    risks = sq.lines(integration.get("risks"))
    if risks:
        pdf.h3("Risks and Dependencies")
        pdf.bullets(risks)


def _workstream(pdf: SowPDF, w: dict[str, Any]) -> None:
    s = pdf.sow
    pdf.section(sq.text(w.get("name")) or f"Workstream {w['number']}", eyebrow=f"Workstream {w['number']}")
    fee = sq.workstream_fee_text(s, w)
    intro = sq.text(w.get("intro"))
    if fee:
        pdf.boxed("Fee", f"{fee} {pdf.t(intro)}".strip() if intro else fee)
    elif intro:
        pdf.para(intro)
    scope = [r for r in w.get("scope") or [] if sq.text(r.get("item"))]

    def items(status: str) -> list[str]:
        out = []
        for r in scope:
            if (sq.text(r.get("status")) or sq.SCOPE_IN) != status:
                continue
            value = sq.text(r.get("item")).rstrip(".")
            quantity = sq.text(r.get("quantity"))
            out.append(f"{value} ({quantity})." if quantity and quantity.lower() not in value.lower() else f"{value}.")
        return out

    included = items(sq.SCOPE_IN)
    integration = w.get("integration") if w.get("kind") == sq.KIND_INTEGRATION else None
    if included:
        pdf.h3("Objectives and Included Scope" if not integration else "Included Deliverables")
        pdf.bullets(included)
    for plan in w.get("meeting_plans") or []:
        _meeting_plan(pdf, plan)
    dq = [r for r in w.get("data_quality") or [] if sq.text(r.get("issue"))]
    if dq:
        pdf.h3("Data Quality Treatment", keep=40)
        pdf.grid(
            [("Observed issue", 2.55, "bold"), ("Included treatment", 3.5, "text"), ("Risk or client decision", 3.4, "muted")],
            [[r.get("issue"), r.get("treatment"), r.get("decision")] for r in dq],
        )
    if integration:
        _integration(pdf, integration)
    for block in w.get("blocks") or []:
        if not sq.text(block.get("title")) and not sq.lines(block.get("items")):
            continue
        pdf.h3(sq.text(block.get("title")) or "Details")
        pdf.para(block.get("intro"))
        pdf.bullets(sq.lines(block.get("items")))
    client_items = items(sq.SCOPE_CLIENT)
    if client_items:
        pdf.h3(f"{pdf.client} Provides")
        pdf.bullets(client_items)
    optional_items = items(sq.SCOPE_OPTIONAL)
    if optional_items:
        pdf.h3("Available as Add-ons")
        pdf.bullets(optional_items)
    for option in w.get("options") or []:
        if sq.text(option.get("name")):
            _option_box(pdf, option)
    excluded = items(sq.SCOPE_OUT)
    if excluded:
        pdf.h3("Out of Scope")
        pdf.para("Unless separately agreed in writing, this scope does not include:")
        pdf.bullets(excluded)
        if integration:
            pdf.para(
                "Any material change to the fields, objects, mappings, business rules or synchronization behavior described above may "
                "require a change in scope, timeline and fees.",
                size=9.2,
                color=MUTED,
                line_height=5.4,
            )


def _gantt(pdf: SowPDF, chart: dict[str, Any], *, legend: bool = True) -> None:
    bars = chart["bars"]
    if not bars:
        return
    weeks = max(1, round(chart["total_weeks"]))
    label_w = 56.0
    pad = 4.6
    pdf.font(SANS_MEDIUM, "", 9.4)
    row_heights = [max(9.4, pdf.measure(label_w - 3, pdf.t(b["phase"]), 4.5) + 4) for b in bars]
    height = 13.5 + sum(row_heights) + 4
    pdf.ensure(min(height + 12, 215))
    top = pdf.get_y() + 1
    pdf.set_fill_color(*WHITE)
    pdf.set_draw_color(*RULE)
    pdf.set_line_width(0.25)
    pdf.rect(pdf.l_margin, top, pdf.cw, height, style="DF", round_corners=True, corner_radius=2.2)
    grid_x = pdf.l_margin + pad + label_w
    grid_w = pdf.cw - 2 * pad - label_w
    col = grid_w / weeks
    pdf.set_xy(pdf.l_margin + pad, top + 5)
    pdf.eyebrow("Activity", color=LABEL, size=7.3, spacing=0.7)
    pdf.font(SANS, "B", 7.6, LABEL)
    for wk in range(weeks):
        if weeks > 26 and (wk + 1) % 2:
            continue
        pdf.set_xy(grid_x + wk * col, top + 5)
        pdf.cell(col, 4, str(wk + 1), align="C")
    y = top + 11
    pdf.set_draw_color(*INK)
    pdf.set_line_width(0.35)
    pdf.line(pdf.l_margin + pad, y, pdf.l_margin + pdf.cw - pad, y)
    colors = {"SonaMation": INK, "Client": TEAL, "Joint": STEEL}
    for i, (bar, row_h) in enumerate(zip(bars, row_heights, strict=True)):
        pdf.font(SANS_MEDIUM, "", 9.4, INK)
        label_h = pdf.measure(label_w - 3, pdf.t(bar["phase"]), 4.5)
        pdf.set_xy(pdf.l_margin + pad, y + (row_h - label_h) / 2)
        pdf.multi_cell(label_w - 3, 4.5, pdf.t(bar["phase"]), new_x=XPos.LEFT, new_y=YPos.NEXT)
        x = grid_x + (bar["start"] - 1) * col + 0.4
        w = max(1.5, bar["weeks"] * col - 0.8)
        by = y + row_h / 2 - 1.8
        if bar["buffer"]:
            pdf.set_fill_color(*GREY_BAR)
            pdf.rect(x, by, w, 3.6, style="F", round_corners=True, corner_radius=1.0)
        elif bar["optional"]:
            pdf.set_fill_color(*TEAL_SOFT)
            pdf.rect(x, by, w, 3.6, style="F", round_corners=True, corner_radius=1.0)
            with pdf.rect_clip(x, by, w, 3.6):
                pdf.set_draw_color(*TEAL)
                pdf.set_line_width(0.9)
                k = x - 4
                while k < x + w:
                    pdf.line(k, by + 3.6, k + 3.6, by)
                    k += 2.3
        else:
            pdf.set_fill_color(*colors.get(bar["owner"], INK))
            pdf.rect(x, by, w, 3.6, style="F", round_corners=True, corner_radius=1.0)
        y += row_h
        if i < len(bars) - 1:
            pdf.set_draw_color(*RULE)
            pdf.set_line_width(0.2)
            pdf.line(pdf.l_margin + pad, y, pdf.l_margin + pdf.cw - pad, y)
    # Who does the work, below the chart.
    pdf.set_y(top + height + 2.4)
    if not legend:
        pdf.set_y(pdf.get_y() + 3)
        return
    lx = pdf.l_margin
    for label, fill in (("SonaMation", INK), ("Client", TEAL), ("Joint", STEEL), ("Optional", TEAL_SOFT), ("Buffer", GREY_BAR)):
        pdf.set_fill_color(*fill)
        pdf.rect(lx, pdf.get_y() + 1, 5, 2.4, style="F", round_corners=True, corner_radius=0.8)
        pdf.set_xy(lx + 6.4, pdf.get_y())
        pdf.font(SANS, "", 7.8, MUTED)
        pdf.cell(20, 4.4, label)
        lx += 7 + pdf.get_string_width(label) + 6
    pdf.set_y(pdf.get_y() + 7)


def _plan(pdf: SowPDF) -> None:
    s = pdf.sow
    chart = sq.timeline_chart(s)
    milestones = [m for m in s.get("milestones") or [] if sq.text(m.get("name"))]
    if not chart["bars"] and not milestones:
        return
    pdf.ensure(min(75 + len(chart["bars"]) * 8.2, 220))  # keep the heading, introduction and chart together
    pdf.section("Implementation Plan and Timeline")
    pdf.para(s.get("timeline_intro"))
    _gantt(pdf, chart)
    if milestones:
        pdf.h3("Key Milestones", keep=34)
        pdf.grid(
            [("Milestone", 2.85, "numname"), ("Acceptance evidence", 6.6, "text")],
            [[f"{i + 1}\t{sq.text(m.get('name'))}", sq.text(m.get("evidence"))] for i, m in enumerate(milestones)],
            dark_last=True,
        )


def _responsibilities(pdf: SowPDF) -> None:
    s = pdf.sow
    seller = sq.lines(s.get("seller_responsibilities"))
    client = sq.lines(s.get("client_responsibilities"))
    team = [r for r in s.get("team") or [] if sq.text(r.get("role")) or sq.text(r.get("name"))]
    if not (seller or client or team):
        return
    pdf.section("Responsibilities")
    if seller:
        pdf.h3(f"{pdf.seller} Responsibilities")
        pdf.bullets(seller)
    if client:
        pdf.h3(f"{pdf.client[:1].upper()}{pdf.client[1:]} Responsibilities")
        pdf.bullets(client)
    if team and (s.get("sections") or {}).get("team", True):
        pdf.h3("Project Team")
        pdf.grid(
            [("Role", 2.4, "bold"), ("Name", 2.2, "text"), ("Side", 1.4, "muted"), ("Responsibilities", 4.2, "text")],
            [[r.get("role"), r.get("name"), r.get("side"), r.get("responsibilities")] for r in team],
        )


def _assumptions(pdf: SowPDF) -> None:
    s = pdf.sow
    assumptions = sq.lines(s.get("assumptions"))
    exclusions = [sq.text(r.get("item")) for r in s.get("exclusions") or [] if sq.text(r.get("item"))]
    risks = [r for r in s.get("risks") or [] if sq.text(r.get("risk"))]
    if not (assumptions or exclusions or risks):
        return
    pdf.section("Assumptions and Exclusions")
    if assumptions:
        pdf.h3("Assumptions")
        pdf.bullets(assumptions)
    if exclusions:
        pdf.h3("General Exclusions")
        pdf.bullets(exclusions)
    if risks and (s.get("sections") or {}).get("risks", True):
        pdf.h3("Risk Register")
        pdf.grid(
            [("Risk", 3.6, "bold"), ("Mitigation", 4.2, "text"), ("Owner", 1.6, "muted")],
            [[r.get("risk"), r.get("mitigation"), r.get("owner")] for r in risks],
        )


def _payment_text(s: dict[str, Any]) -> str:
    payment = s.get("payment") or {}
    parts = []
    installments = [i for i in payment.get("installments") or [] if sq.text(i.get("trigger"))]
    if installments:
        parts.append("; ".join(f"{sq.num(i.get('percent')):g}% {sq.text(i.get('trigger'))}" for i in installments) + ".")
    invoicing = sq.text(payment.get("invoicing"))
    if invoicing:
        parts.append(f"Invoices are raised {invoicing[0].lower() + invoicing[1:]}.")
    if sq.text(payment.get("due_terms")):
        parts.append(f"Payment terms: {sq.text(payment.get('due_terms'))}.")
    if sq.text(payment.get("notes")):
        parts.append(sq.text(payment.get("notes")))
    return (
        " ".join(parts)
        or "The deposit, milestone invoices and payment terms must be inserted in the final order form or this SOW before signature."
    )


def _pricing(pdf: SowPDF) -> None:
    s = pdf.sow
    p = sq.pricing(s)
    pdf.section("Pricing and Commercial Terms")
    rows: list[tuple[str, str, str, str, bool]] = []
    for g in p["workstreams"]:
        for i, line in enumerate(g["lines"]):
            quiet = line["optional"] or line["type"] in (sq.FEE_USAGE, sq.FEE_NOT_INCLUDED)
            rows.append((f"Workstream {g['number']}" if i == 0 else "", line["item"], line["basis"], line["amount_text"], quiet))
    if rows:
        _pricing_table(pdf, rows)
    boxes = sq.investment_text(s)
    if p["core_total"] or p["recurring"]:
        bundled = bool((s.get("bundle") or {}).get("applies")) and p["bundle_saving"] > 0
        width = (pdf.cw - 3.6) / 2 if boxes["with_optional"] else pdf.cw
        pdf.ensure(42)
        top = pdf.get_y()
        core_label = "Core bundled investment" if bundled else "Core investment"
        pdf.font(SANS, "", BODY_SIZE)
        tall = max(
            pdf.measure(width - 10.4, pdf.t(boxes["core"])),
            pdf.measure(width - 10.4, pdf.t(boxes["with_optional"])) if boxes["with_optional"] else 0,
        )
        min_h = tall + 21
        h1 = pdf.boxed(
            core_label,
            boxes["core"],
            fill=INK,
            label_color=TEAL_SOFT,
            text_color=(226, 232, 238),
            width=width,
            y=top,
            min_height=min_h,
        )
        if boxes["with_optional"]:
            pdf.boxed(
                f"{core_label} with optional upgrades",
                boxes["with_optional"],
                fill=BEIGE,
                width=width,
                x=pdf.l_margin + width + 3.6,
                y=top,
                min_height=h1,
            )
        pdf.set_y(top + h1 + 3.6)
    pdf.boxed("Payment schedule", _payment_text(s), fill=AMBER, label_color=AMBER_TEXT)
    if sq.text(s.get("change_control")):
        pdf.h3("Change Control")
        pdf.para(s.get("change_control"))
    if sq.text(s.get("acceptance")):
        pdf.h3("Acceptance")
        pdf.para(s.get("acceptance"))
    clauses = included_clauses(s)
    if clauses:
        pdf.h3("Terms and Conditions")
        for clause in clauses:
            pdf.ensure(18)
            pdf.font(SANS, "B", 9.6, INK)
            pdf.cell(0, 5.4, pdf.t(clause["Title"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.para(clause["Body"], size=9.2, line_height=5.3)
    if sq.text(s.get("confidentiality")):
        pdf.h3("Confidentiality")
        pdf.para(s.get("confidentiality"), size=9.2, line_height=5.3)


def _pricing_table(pdf: SowPDF, rows: list[tuple[str, str, str, str, bool]]) -> None:
    """Item / Fee basis / Amount; each workstream's label sits above its first item, and optional,
    usage-based and excluded lines print in grey."""
    widths = [pdf.cw * 0.3, pdf.cw * 0.5, pdf.cw * 0.2]
    xs = [pdf.l_margin, pdf.l_margin + widths[0], pdf.l_margin + widths[0] + widths[1]]

    def head() -> None:
        pdf.font(SANS, "B", 7.3, LABEL)
        pdf.set_char_spacing(0.7)
        y = pdf.get_y()
        for label, w, x, align in (
            ("ITEM", widths[0], xs[0], "L"),
            ("FEE BASIS", widths[1], xs[1], "L"),
            ("AMOUNT", widths[2], xs[2], "R"),
        ):
            pdf.set_xy(x, y)
            pdf.cell(w - (0 if align == "R" else 3), 4, label, align=align)
        pdf.set_char_spacing(0)
        pdf.set_y(y + 6.2)
        pdf.rule(dark=True)

    pdf.ensure(24)
    head()
    for eyebrow, item, basis, amount, quiet in rows:
        style = "" if quiet else "B"
        pdf.font(SANS, style, TABLE_SIZE)
        h_item = pdf.measure(widths[0] - 4, pdf.t(item), TLH) + (4.6 if eyebrow else 0)
        pdf.font(SANS, "", TABLE_SIZE)
        h_basis = pdf.measure(widths[1] - 5, pdf.t(basis), TLH)
        pdf.font(SANS, style, TABLE_SIZE)
        h_amount = pdf.measure(widths[2], pdf.t(amount), TLH)
        row_h = max(h_item, h_basis, h_amount) + 2 * ROW_PAD
        if pdf.get_y() + row_h > pdf.page_break_trigger:
            pdf.add_page()
            head()
        y = pdf.get_y() + ROW_PAD
        pdf.set_xy(xs[0], y)
        item_y = y
        if eyebrow:
            pdf.eyebrow(eyebrow, size=7.4, spacing=0.8)
            item_y = y + 4.6
        pdf.set_xy(xs[0], item_y)
        pdf.font(SANS, style, TABLE_SIZE, MUTED if quiet else INK)
        pdf.multi_cell(widths[0] - 4, TLH, pdf.t(item), new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_xy(xs[1], y)
        pdf.font(SANS, "", TABLE_SIZE, MUTED if quiet else BODY)
        pdf.multi_cell(widths[1] - 5, TLH, pdf.t(basis), new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_xy(xs[2], y)
        pdf.font(SANS, style, TABLE_SIZE, MUTED if quiet else INK)
        pdf.multi_cell(widths[2], TLH, pdf.t(amount), align="R", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_y(y - ROW_PAD + row_h)
        pdf.rule()
    pdf.ln(4)


def _appendices(pdf: SowPDF) -> None:
    s = pdf.sow
    sections = s.get("sections") or {}
    coverage = sq.requirement_coverage(s)
    if coverage and sections.get("traceability", True):
        pdf.section("Appendix: Requirements Traceability")
        pdf.para("Each requirement gathered during discovery and the scope items that address it.")
        pdf.grid(
            [
                ("ID", 0.8, "bold"),
                ("Requirement", 4.6, "text"),
                ("Priority", 1.4, "muted"),
                ("Scope items", 1.5, "text"),
                ("Coverage", 1.7, "bold"),
            ],
            [[r["id"], r["requirement"], r["priority"], r["scope_items"] or "-", r["coverage"]] for r in coverage],
            size=8.8,
        )
    glossary = [g for g in s.get("glossary") or [] if sq.text(g.get("term"))]
    if glossary and sections.get("glossary", True):
        pdf.section("Appendix: Glossary")
        pdf.grid(
            [("Term", 2.4, "bold"), ("Definition", 7, "text")], [[g.get("term"), g.get("definition")] for g in glossary], size=8.8
        )


def _signatures(pdf: SowPDF) -> None:
    s = pdf.sow
    if (s.get("sections") or {}).get("signatures") is False:
        return
    height = 64.0
    pdf.ensure(height + 6)
    pdf.ln(3)
    top = pdf.get_y()
    width = (pdf.cw - 5.4) / 2
    for i, party in enumerate((pdf.client, pdf.seller)):
        x = pdf.l_margin + i * (width + 5.4)
        pdf.set_fill_color(*WHITE)
        pdf.set_draw_color(*RULE)
        pdf.set_line_width(0.25)
        pdf.rect(x, top, width, height, style="DF", round_corners=True, corner_radius=2.2)
        pdf.set_xy(x + 6, top + 6.5)
        pdf.font(SANS, "B", 7.8, INK)
        pdf.set_char_spacing(1.0)
        pdf.multi_cell(width - 12, 4.4, pdf.t(f"{party} authorized representative").upper(), new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_char_spacing(0)
        for j, label in enumerate(("Name and title", "Signature", "Date")):
            ly = top + 25 + j * 15.5
            pdf.set_draw_color(*INK)
            pdf.set_line_width(0.25)
            pdf.line(x + 6, ly, x + width - 6, ly)
            pdf.set_xy(x + 6, ly + 1.4)
            pdf.font(SANS, "", 8.4, MUTED)
            pdf.cell(width - 12, 4, label)
    pdf.set_y(top + height + 4)


def sow_to_pdf(sow: dict[str, Any]) -> bytes:
    s = sq.numbered(sow)
    pdf = SowPDF(s)
    _cover(pdf)
    _executive_summary(pdf)
    if (s.get("sections") or {}).get("scope_at_a_glance", True):
        _scope_at_a_glance(pdf)
    for w in sq.workstreams(s):
        _workstream(pdf, w)
    _plan(pdf)
    _responsibilities(pdf)
    _assumptions(pdf)
    _pricing(pdf)
    _appendices(pdf)
    _signatures(pdf)
    return bytes(pdf.output())
