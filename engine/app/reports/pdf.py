"""Pravljenje PDF izvestaja (reportlab). Poziva se samo iz worker procesa (`worker.py`).

Nasa slova (c, c, s, z, dj sa kvacicama) traze TrueType font: koristi se DejaVu Sans (u Docker image-u paket
`fonts-dejavu-core`), a putanja moze da se zada i preko REPORT_FONT / REPORT_FONT_BOLD. Bez fonta se koristi
ugradjeni Helvetica, a slova kojih u njemu nema (c, c, dj) se zamenjuju slovima bez kvacica.
"""
from __future__ import annotations

import io
import os
from datetime import datetime, timezone
from typing import List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python < 3.9
    ZoneInfo = None  # type: ignore

DISPLAY_TIMEZONE = "Europe/Belgrade"

_FONT_CANDIDATES: Sequence[Tuple[str, str]] = (
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/DejaVuSans.ttf", "C:/Windows/Fonts/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
)
_FALLBACK = {"č": "c", "ć": "c", "đ": "dj", "Č": "C", "Ć": "C", "Đ": "Dj"}

NOT_AVAILABLE = "Jos nije dostupno"

_fonts: Optional[Tuple[str, str]] = None


def _register_fonts() -> Tuple[str, str]:
    """Registruje TrueType font (jednom po procesu) i vraca (obican, podebljan); bez fonta Helvetica."""
    global _fonts
    if _fonts is not None:
        return _fonts
    candidates: List[Tuple[str, str]] = []
    if os.environ.get("REPORT_FONT"):
        candidates.append((os.environ["REPORT_FONT"], os.environ.get("REPORT_FONT_BOLD") or os.environ["REPORT_FONT"]))
    candidates.extend(_FONT_CANDIDATES)
    for regular, bold in candidates:
        if os.path.isfile(regular) and os.path.isfile(bold):
            try:
                pdfmetrics.registerFont(TTFont("ReportSans", regular))
                pdfmetrics.registerFont(TTFont("ReportSans-Bold", bold))
            except Exception:  # noqa: BLE001 - ostecen ili nepodrzan fajl: probaj sledeci
                continue
            _fonts = ("ReportSans", "ReportSans-Bold")
            return _fonts
    _fonts = ("Helvetica", "Helvetica-Bold")
    return _fonts


def _text(value: object) -> str:
    """Tekst za Paragraph: escape-ovan (ime korisnika ne sme da se tumaci kao oznaka) i, bez TrueType fonta,
    bez slova kojih nema u Helvetica fontu."""
    text = escape("" if value is None else str(value))
    if _register_fonts()[0] == "Helvetica":
        text = "".join(_FALLBACK.get(ch, ch) for ch in text)
        text = text.encode("cp1252", errors="replace").decode("cp1252")
    return text


def _local(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    if ZoneInfo is not None:
        try:
            return moment.astimezone(ZoneInfo(DISPLAY_TIMEZONE)).strftime("%d.%m.%Y. %H:%M")
        except Exception:  # noqa: BLE001 - nema baze vremenskih zona u sistemu
            pass
    return moment.astimezone(timezone.utc).strftime("%d.%m.%Y. %H:%M UTC")


def _number(value: Optional[int]) -> str:
    return NOT_AVAILABLE if value is None else str(value)


def render_report(data: dict) -> bytes:
    """PDF izvestaj od podataka iz `stats.report_data`."""
    regular, bold = _register_fonts()
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("title", parent=base["Title"], fontName=bold, fontSize=20, leading=24,
                                alignment=0, spaceAfter=4),
        "meta": ParagraphStyle("meta", parent=base["Normal"], fontName=regular, fontSize=9, leading=12,
                               textColor=colors.HexColor("#5b6770")),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName=bold, fontSize=13, leading=16,
                             spaceBefore=14, spaceAfter=6, textColor=colors.HexColor("#0b5c7a")),
        "body": ParagraphStyle("body", parent=base["Normal"], fontName=regular, fontSize=10, leading=13),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontName=regular, fontSize=9.5, leading=12),
        "cell_head": ParagraphStyle("cell_head", parent=base["Normal"], fontName=bold, fontSize=9, leading=11,
                                    textColor=colors.HexColor("#33414a")),
        "cell_num": ParagraphStyle("cell_num", parent=base["Normal"], fontName=regular, fontSize=9.5, leading=12,
                                   alignment=TA_RIGHT),
        "note": ParagraphStyle("note", parent=base["Normal"], fontName=regular, fontSize=9.5, leading=12,
                               textColor=colors.HexColor("#5b6770")),
    }

    def p(value: object, style: str = "cell") -> Paragraph:
        return Paragraph(_text(value), styles[style])

    def table(rows: List[list], widths: List[float], header: bool = True) -> Table:
        t = Table(rows, colWidths=widths, hAlign="LEFT")
        commands = [
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde2")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if header:
            commands.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef3f6")))
        t.setStyle(TableStyle(commands))
        return t

    story: list = [p("Izvestaj platforme za ribolov", "title")]
    meta = "Napravljeno: {}".format(_local(data["generated_at"]))
    if data.get("requested_by"):
        meta += " · Administrator: {}".format(data["requested_by"])
    story.append(p(meta, "meta"))

    # Korisnici i lokacije
    users = data["users"]
    story.append(p("Korisnici i lokacije", "h2"))
    summary = [
        [p("Ribolovci"), p(users["ribolovac"], "cell_num")],
        [p("Autori"), p(users["autor"], "cell_num")],
        [p("Ukupno korisnika (autori i ribolovci)", "cell_head"), p(users["total"], "cell_num")],
        [p("Administratori"), p(users["administrator"], "cell_num")],
        [p("Ukupno lokacija", "cell_head"), p(_number(data.get("locations_total")), "cell_num")],
    ]
    story.append(table(summary, [120 * mm, 54 * mm], header=False))

    # Top 5 autora
    authors = data.get("top_authors")
    story.append(p("Top 5 autora po prosecnoj oceni lokacija", "h2"))
    if authors is None:
        story.append(p("Podaci o ocenama lokacija jos nisu dostupni na platformi.", "note"))
    elif not authors:
        story.append(p("Nijedna lokacija jos nije ocenjena.", "note"))
    else:
        rows = [[p("#", "cell_head"), p("Autor", "cell_head"), p("Imejl", "cell_head"),
                 p("Prosecna ocena", "cell_head"), p("Broj ocena", "cell_head"), p("Lokacija", "cell_head")]]
        for rank, author in enumerate(authors, start=1):
            rows.append([
                p(rank),
                p("{} {}".format(author["first_name"], author["last_name"])),
                p(author.get("email", "")),
                p("{:.2f}".format(author["average_rating"]), "cell_num"),
                p(author.get("rating_count", ""), "cell_num"),
                p(author.get("location_count", ""), "cell_num"),
            ])
        story.append(table(rows, [8 * mm, 45 * mm, 55 * mm, 26 * mm, 20 * mm, 20 * mm]))

    # Ulovi
    story.append(p("Ulovi", "h2"))
    species = data.get("most_caught_species")
    if species is None:
        species_text = NOT_AVAILABLE
    elif not species:
        species_text = "Nema zabelezenih ulova"
    else:
        species_text = "{} ({} ulova)".format(species["species"], species["count"])
    catches = [
        [p("Najcesce ulovljena vrsta ribe"), p(species_text, "cell_num")],
        [p("Ukupan broj zabelezenih ulova", "cell_head"), p(_number(data.get("catches_total")), "cell_num")],
    ]
    story.append(table(catches, [120 * mm, 54 * mm], header=False))

    if any(data.get(key) is None for key in ("locations_total", "top_authors", "most_caught_species",
                                             "catches_total")):
        story.append(Spacer(1, 10 * mm))
        story.append(p("Stavke oznacene sa \"{}\" prikazuju se kada lokacije, ocene i dnevnik ulova postanu "
                       "deo platforme.".format(NOT_AVAILABLE), "note"))

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title="Izvestaj platforme za ribolov", author="Ribolov")
    doc.build(story)
    return buffer.getvalue()
