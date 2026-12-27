"""Reusable Google Slides template & deck builder driven by declarative JSON specs.

Visual and typographic defaults:
- 16:9 widescreen (720 x 405 pt), Arial typography, white canvas (#FFFFFF) on content slides
  and dark gray (#595959) on section dividers.
- Full-width top header bar (45.1 pt) with left-top-aligned 28pt white title and optional
  top-right badge image (`assets/badge.png`, configurable via `meta.badge_image`).
- Native single-textbox Google Slides bullet lists (`create-bullets` with tab-based nesting):
  level 0 = 18pt, level 1 = 16pt, level 2 = 14pt, justified paragraph alignment,
  line spacing 115 (1.15) on content lists and 93 (0.93) on section dividers.
- Centered tables with 14pt cell typography and proportional column widths.
- Supported slide types: cover, summary, section_divider, bullets, question, concept_map,
  comparison_cards, two_column, table, case_study, the_end.

Usage:
    python slide_builder.py decks/exemplo_aula01.json
    python slide_builder.py decks/exemplo_aula01.json --emit-plan out_plan
    python slide_builder.py decks/exemplo_aula01.json --create --export-pdf aula01.pdf
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SLIDE_W = 720.0
SLIDE_H = 405.0
HEADER_H = 45.1
HEADER_FONT_PT = 28
SLIDE_NUMBER_Y = 372.0
BODY_LINE_SPACING = 115
DIVIDER_LINE_SPACING = 93
SPACER_FONT_PT = 9
BADGE_SIZE = 45.1
BADGE_X = SLIDE_W - BADGE_SIZE  # 674.9

PALETTE = {
    "sumario": "#0B5394",
    "cover_subtitle": "#76A5AF",
    "divider_bg": "#595959",
    "body_text": "#595959",
    "dark_text": "#333333",
    "muted_text": "#666666",
    "cyan": "#00B8FF",
    "gold": "#F1C232",
    "gold_dark": "#B45F06",
    "green": "#33CC66",
    "green_dark": "#278A47",
    "orange": "#E67E22",
    "red": "#CC0000",
    "purple": "#8E44AD",
    "blue": "#0B5394",
    "light_bg": "#F4F7FA",
    "code_bg": "#F1F3F5",
    "card_border": "#D9E2EC",
    "black": "#000000",
    "white": "#FFFFFF",
}

DEFAULT_ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def resolve_color(color_key: str | None) -> str | None:
    """Resolve palette alias or raw hex color."""
    if not color_key:
        return None
    if color_key.startswith("#"):
        return color_key
    return PALETTE.get(color_key, color_key)


def utf16_len(text: str) -> int:
    """Return length in UTF-16 code units as required by Google Slides API text indices."""
    return len(text.encode("utf-16-le")) // 2


@dataclass
class TextStyleSpan:
    start: int
    end: int
    color: str | None = None
    bold: bool | None = None
    italic: bool | None = None
    strikethrough: bool | None = None
    font_size: int | None = None
    font_family: str | None = None


@dataclass
class RichTextContent:
    text: str
    spans: list[TextStyleSpan] = field(default_factory=list)
    bullet_ranges: list[tuple[int, int]] = field(default_factory=list)


class RichTextBuilder:
    """Build inline-styled text while tracking UTF-16 spans (excluding leading list tabs)."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self._visible_parts: list[str] = []
        self._cursor: int = 0
        self._raw_cursor: int = 0
        self.spans: list[TextStyleSpan] = []

    def append_raw_prefix(self, tab_prefix: str) -> None:
        """Append leading tabs consumed later by create-bullets without advancing post-bullet cursor."""
        if tab_prefix:
            self._parts.append(tab_prefix)
            self._raw_cursor += utf16_len(tab_prefix)

    def append(
        self,
        text: str,
        *,
        color: str | None = None,
        bold: bool | None = None,
        italic: bool | None = None,
        strikethrough: bool | None = None,
        font_size: int | None = None,
        font_family: str | None = None,
    ) -> None:
        if not text:
            return
        start = self._cursor
        length = utf16_len(text)
        end = start + length
        self._parts.append(text)
        self._visible_parts.append(text)
        self._cursor = end
        self._raw_cursor += length
        resolved = resolve_color(color)
        if any(v is not None for v in (resolved, bold, italic, strikethrough, font_size, font_family)):
            self.spans.append(
                TextStyleSpan(
                    start=start,
                    end=end,
                    color=resolved,
                    bold=bold,
                    italic=italic,
                    strikethrough=strikethrough,
                    font_size=font_size,
                    font_family=font_family,
                )
            )

    def current_cursor(self) -> int:
        return self._cursor

    def current_raw_cursor(self) -> int:
        return self._raw_cursor

    def add_span(self, span: TextStyleSpan) -> None:
        self.spans.append(span)

    def build(self, *, allow_trailing_implicit_nl: bool = False) -> RichTextContent:
        trimmed = "".join(self._parts).rstrip("\n")
        visible_trimmed = "".join(self._visible_parts).rstrip("\n")
        max_len = utf16_len(visible_trimmed) + (1 if allow_trailing_implicit_nl else 0)
        clamped: list[TextStyleSpan] = []
        for sp in self.spans:
            s = min(sp.start, max_len)
            e = min(sp.end, max_len)
            if s < e:
                clamped.append(
                    TextStyleSpan(
                        start=s,
                        end=e,
                        color=sp.color,
                        bold=sp.bold,
                        italic=sp.italic,
                        strikethrough=sp.strikethrough,
                        font_size=sp.font_size,
                        font_family=sp.font_family,
                    )
                )
        return RichTextContent(text=trimmed, spans=clamped)


def build_native_bullet_list(
    items: list[dict[str, Any]],
    *,
    section_color: str,
    default_l0_pt: int = 18,
    default_l1_pt: int = 16,
    default_l2_pt: int = 14,
    default_color: str = PALETTE["body_text"],
    space_between_topics: bool = False,
    spacer_font_pt: int = SPACER_FONT_PT,
) -> RichTextContent:
    """Compile hierarchical bullet items into ONE textbox with tab-based nesting for create-bullets.

    When space_between_topics is True, inserts an unbulleted spacer newline between any paragraph
    and a following level-0 topic (skipped before subtopics, and added after the last subtopic
    when another level-0 topic follows).
    """
    size_by_level = {0: default_l0_pt, 1: default_l1_pt, 2: default_l2_pt}
    b = RichTextBuilder()
    bullet_ranges: list[tuple[int, int]] = []
    group_raw_start: int | None = None
    group_raw_end: int | None = None
    total_items = len(items)

    for idx, item in enumerate(items):
        level = max(0, min(2, int(item.get("level", 0))))
        font_pt = int(item.get("font_size", size_by_level.get(level, default_l1_pt)))
        base_color = resolve_color(item.get("color")) or default_color
        if item.get("color") == "section":
            base_color = resolve_color(section_color) or default_color

        if group_raw_start is None:
            group_raw_start = b.current_raw_cursor()

        b.append_raw_prefix("\t" * level)
        para_start = b.current_cursor()
        base_bold = bool(item.get("bold")) if item.get("bold") is not None else None

        runs = item.get("runs")
        if runs is None:
            runs = [
                {
                    "text": item.get("text", ""),
                    "bold": item.get("bold"),
                    "italic": item.get("italic"),
                    "color": item.get("text_color"),
                }
            ]

        # Emit full-paragraph base span BEFORE inline run overrides so bulletStyle.fontSize
        # and bulletStyle.foregroundColor apply uniformly to the paragraph's native bullet glyph
        # (even when inline runs have mixed colors/weights).
        para_base_span = TextStyleSpan(
            start=para_start,
            end=para_start,
            color=base_color,
            bold=base_bold,
            font_size=font_pt,
        )
        b.add_span(para_base_span)

        for run in runs:
            if isinstance(run, str):
                b.append(run)
            else:
                r_color = resolve_color(run.get("color")) or base_color
                if run.get("color") == "section":
                    r_color = resolve_color(section_color) or base_color
                r_bold = run.get("bold")
                r_italic = run.get("italic")
                r_strike = run.get("strikethrough")
                r_fs = run.get("font_size", font_pt)
                r_ff = run.get("font_family")
                needs_override = (
                    r_color != base_color
                    or r_bold != base_bold
                    or r_italic is not None
                    or r_strike is not None
                    or r_fs != font_pt
                    or r_ff is not None
                )
                b.append(
                    run.get("text", ""),
                    color=r_color if needs_override else None,
                    bold=r_bold if needs_override else None,
                    italic=r_italic,
                    strikethrough=r_strike,
                    font_size=r_fs if needs_override else None,
                    font_family=r_ff,
                )
        group_raw_end = b.current_raw_cursor()
        b.append("\n")
        para_base_span.end = b.current_cursor()

        has_next = idx + 1 < total_items
        next_level = max(0, min(2, int(items[idx + 1].get("level", 0)))) if has_next else None
        if space_between_topics and has_next and next_level == 0:
            if group_raw_start is not None and group_raw_end is not None and group_raw_end > group_raw_start:
                bullet_ranges.append((group_raw_start, group_raw_end))
            group_raw_start = None
            group_raw_end = None
            b.append("\n", font_size=spacer_font_pt)

    if group_raw_start is not None and group_raw_end is not None and group_raw_end > group_raw_start:
        bullet_ranges.append((group_raw_start, group_raw_end))

    rt = b.build(allow_trailing_implicit_nl=True)
    rt.bullet_ranges = bullet_ranges
    return rt


@dataclass
class PendingTextboxOps:
    slide_key: str
    x: float
    y: float
    text_prefix: str
    create_bullets: bool = False
    bullet_ranges: list[tuple[int, int]] = field(default_factory=list)
    spans: list[TextStyleSpan] = field(default_factory=list)


@dataclass
class PendingImage:
    slide_key: str
    file_path: str
    x: float
    y: float
    width: float
    height: float


class DeckCompiler:
    """Compile a JSON deck specification into gslides batch ops and image placements."""

    def __init__(self, spec: dict[str, Any], assets_dir: Path = DEFAULT_ASSETS_DIR) -> None:
        self.spec = spec
        self.assets_dir = assets_dir
        self.meta = spec.get("meta", {})
        self.ops: list[dict[str, Any]] = []
        self.pending_textboxes: list[PendingTextboxOps] = []
        self.pending_images: list[PendingImage] = []
        self.slide_keys: list[str] = []
        self._slide_counter = 0

    def _next_slide_key(self) -> str:
        self._slide_counter += 1
        key = f"S{self._slide_counter:02d}"
        self.slide_keys.append(key)
        return key

    def _add_textbox(
        self,
        slide_key: str,
        *,
        text: str,
        x: float,
        y: float,
        width: float,
        height: float,
        font_size: int = 18,
        font_family: str = "Arial",
        color: str = "body_text",
        bold: bool = False,
        italic: bool = False,
        alignment: str = "left",
        content_alignment: str = "TOP",
        background_color: str | None = None,
        alpha: float | None = None,
        line_spacing: int | None = 115,
        create_bullets: bool = False,
        bullet_ranges: list[tuple[int, int]] | None = None,
        spans: list[TextStyleSpan] | None = None,
    ) -> None:
        rx = round(x, 2)
        ry = round(y, 2)
        op: dict[str, Any] = {
            "op": "add-textbox",
            "slide": slide_key,
            "text": text,
            "x": rx,
            "y": ry,
            "width": round(width, 2),
            "height": round(height, 2),
            "font_family": font_family,
            "font_size": font_size,
            "color": resolve_color(color),
            "alignment": alignment,
            "content_alignment": content_alignment,
        }
        if bold:
            op["bold"] = True
        if italic:
            op["italic"] = True
        if background_color:
            op["background_color"] = resolve_color(background_color)
        if alpha is not None:
            op["alpha"] = alpha
        if line_spacing is not None:
            op["line_spacing"] = line_spacing
        self.ops.append(op)

        if create_bullets or spans:
            prefix = text.lstrip("\t")[:24]
            self.pending_textboxes.append(
                PendingTextboxOps(
                    slide_key=slide_key,
                    x=rx,
                    y=ry,
                    text_prefix=prefix,
                    create_bullets=create_bullets,
                    bullet_ranges=bullet_ranges or [],
                    spans=spans or [],
                )
            )

    def _add_header_and_badge(
        self,
        slide_key: str,
        title: str,
        bar_color: str,
        *,
        centered: bool = False,
        slide_number: int | None = None,
    ) -> None:
        # Single full-width header textbox matching instructor's TITLE placeholder:
        # 28pt white font, top-aligned (TOP) and flush to page top/left edge.
        self._add_textbox(
            slide_key,
            text=title,
            x=0.0,
            y=0.0,
            width=SLIDE_W,
            height=HEADER_H,
            font_size=HEADER_FONT_PT,
            color="white",
            bold=False,
            background_color=bar_color,
            alignment="center" if centered else "left",
            content_alignment="TOP",
            line_spacing=100,
        )
        badge_name = self.meta.get("badge_image", "badge.png")
        if badge_name:
            badge_path = self.assets_dir / badge_name
            if badge_path.exists():
                self.pending_images.append(
                    PendingImage(
                        slide_key=slide_key,
                        file_path=str(badge_path),
                        x=BADGE_X,
                        y=0.0,
                        width=BADGE_SIZE,
                        height=BADGE_SIZE,
                    )
                )
        if slide_number is not None:
            self._add_textbox(
                slide_key,
                text=str(slide_number),
                x=667.1,
                y=SLIDE_NUMBER_Y,
                width=43.2,
                height=26.0,
                font_size=10,
                color="body_text",
                alignment="right",
                content_alignment="MIDDLE",
                line_spacing=100,
            )

    def _attach_custom_images(self, slide_key: str, slide: dict[str, Any]) -> None:
        """Register optional content images (local path or URL) declared on a slide."""
        for img in slide.get("images", []):
            if img.get("url"):
                self.ops.append(
                    {
                        "op": "add-image",
                        "slide": slide_key,
                        "url": img["url"],
                        "x": float(img["x"]),
                        "y": float(img["y"]),
                        "width": float(img["width"]),
                        "height": float(img["height"]),
                    }
                )
            elif img.get("file"):
                p = Path(img["file"])
                if not p.is_absolute():
                    p = self.assets_dir / p
                self.pending_images.append(
                    PendingImage(
                        slide_key=slide_key,
                        file_path=str(p),
                        x=float(img["x"]),
                        y=float(img["y"]),
                        width=float(img["width"]),
                        height=float(img["height"]),
                    )
                )

    def _compile_cover(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})

        course_title = slide.get("course_title") or self.meta.get("course_title", "Nome da Disciplina:")
        lesson_title = slide.get("lesson_title") or self.meta.get("lesson_title", "")
        instructor = slide.get("instructor") or self.meta.get("instructor", "Docente: Seu Nome")

        b = RichTextBuilder()
        b.append(f"{course_title}\n", color="black", bold=True, font_size=36)
        b.append(lesson_title, color="cover_subtitle", bold=True, font_size=36)
        rt = b.build()

        self._add_textbox(
            key,
            text=rt.text,
            x=40.0,
            y=128.0,
            width=640.0,
            height=106.0,
            font_size=36,
            color="black",
            bold=True,
            alignment="center",
            content_alignment="MIDDLE",
            line_spacing=115,
            spans=rt.spans,
        )

        tag = slide.get("subtitle_tag")
        if tag:
            self._add_textbox(
                key,
                text=tag,
                x=60.0,
                y=236.0,
                width=600.0,
                height=26.0,
                font_size=13,
                color="muted_text",
                alignment="center",
                content_alignment="TOP",
            )

        self._add_textbox(
            key,
            text=instructor,
            x=18.0,
            y=370.0,
            width=360.0,
            height=28.0,
            font_size=14,
            color="black",
            alignment="left",
            content_alignment="MIDDLE",
            line_spacing=100,
        )
        cover_logo = slide.get("cover_logo") or self.meta.get("cover_logo", "cover_logo.png")
        if cover_logo:
            cover_path = self.assets_dir / cover_logo
            if cover_path.exists():
                self.pending_images.append(
                    PendingImage(
                        slide_key=key,
                        file_path=str(cover_path),
                        x=530.2,
                        y=276.7,
                        width=189.8,
                        height=128.2,
                    )
                )
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_summary(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})
        self._add_header_and_badge(key, slide.get("title", "Sumário"), "sumario", centered=True, slide_number=None)

        items = [{"level": 0, "text": item, "font_size": 18} for item in slide.get("items", [])]
        rt = build_native_bullet_list(items, section_color="sumario", default_l0_pt=18)
        self._add_textbox(
            key,
            text=rt.text,
            x=24.5,
            y=61.4,
            width=670.9,
            height=326.6,
            font_size=18,
            color="body_text",
            alignment="left",
            content_alignment="MIDDLE",
            line_spacing=BODY_LINE_SPACING,
            create_bullets=True,
            spans=rt.spans,
        )
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_section_divider(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["divider_bg"]})

        topics = slide.get("topics", [])
        active_idx = int(slide.get("active_index", 0))
        active_color = slide.get("color", "cyan")

        # Compact single-textbox native bullet list (no blank spacer lines, 0.93 spacing)
        items = [
            {
                "level": 0,
                "text": topic,
                "font_size": 25,
                "bold": True,
                "color": active_color if idx == active_idx else "white",
            }
            for idx, topic in enumerate(topics)
        ]
        rt = build_native_bullet_list(items, section_color=active_color, default_l0_pt=25, default_color=PALETTE["white"])
        self._add_textbox(
            key,
            text=rt.text,
            x=16.0,
            y=59.4,
            width=670.9,
            height=293.4,
            font_size=25,
            color="white",
            bold=True,
            alignment="left",
            content_alignment="MIDDLE",
            line_spacing=DIVIDER_LINE_SPACING,
            create_bullets=True,
            spans=rt.spans,
        )
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_bullets(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})

        sec_color = slide.get("color", "cyan")
        self._add_header_and_badge(key, slide["title"], sec_color, centered=False, slide_number=slide_num)

        has_footer = bool(slide.get("footer_tip"))
        body_h = 258.0 if has_footer else 296.0
        bullets_list = slide.get("bullets", [])
        if bullets_list:
            rt = build_native_bullet_list(
                bullets_list,
                section_color=sec_color,
                default_l0_pt=18,
                default_l1_pt=16,
                default_l2_pt=14,
                space_between_topics=bool(slide.get("space_between_topics", True)),
            )
            self._add_textbox(
                key,
                text=rt.text,
                x=24.5,
                y=64.0,
                width=670.9,
                height=body_h,
                font_size=18,
                color="body_text",
                alignment="justify",
                content_alignment="MIDDLE" if slide.get("valign", "MIDDLE") == "MIDDLE" else "TOP",
                line_spacing=BODY_LINE_SPACING,
                create_bullets=True,
                bullet_ranges=rt.bullet_ranges,
                spans=rt.spans,
            )
        if has_footer:
            self._add_textbox(
                key,
                text=" ",
                x=24.5,
                y=334.0,
                width=632.0,
                height=42.0,
                font_size=12,
                background_color="light_bg",
                line_spacing=None,
            )
            self._add_textbox(
                key,
                text=slide["footer_tip"],
                x=34.5,
                y=336.0,
                width=612.0,
                height=38.0,
                font_size=13,
                color="dark_text",
                italic=True,
                alignment="justify",
                content_alignment="MIDDLE",
                line_spacing=BODY_LINE_SPACING,
            )
        self._attach_custom_images(key, slide)
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_question(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})
        sec_color = slide.get("color", "cyan")
        self._add_header_and_badge(key, slide.get("title", "Reflexão"), sec_color, centered=False, slide_number=slide_num)

        q_color = slide.get("question_color", sec_color)
        if q_color == "gold":
            q_color = "gold_dark"
        self._add_textbox(
            key,
            text=slide["question"],
            x=48.0,
            y=105.0,
            width=624.0,
            height=130.0,
            font_size=28,
            color=q_color,
            bold=True,
            alignment="center",
            content_alignment="MIDDLE",
            line_spacing=BODY_LINE_SPACING,
        )
        if slide.get("subtext"):
            self._add_textbox(
                key,
                text=slide["subtext"],
                x=64.0,
                y=245.0,
                width=592.0,
                height=85.0,
                font_size=17,
                color="body_text",
                alignment="center",
                content_alignment="TOP",
                line_spacing=BODY_LINE_SPACING,
            )
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_concept_map(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})
        sec_color = slide.get("color", "cyan")
        self._add_header_and_badge(key, slide["title"], sec_color, centered=False, slide_number=slide_num)

        root = slide["root"]
        root_b = RichTextBuilder()
        root_b.append(f"{root['title']}\n", color="white", bold=True, font_size=16)
        root_b.append(root["subtitle"], color="white", bold=False, font_size=12)
        root_rt = root_b.build()
        self._add_textbox(
            key,
            text=root_rt.text,
            x=115.0,
            y=58.0,
            width=490.0,
            height=54.0,
            font_size=16,
            color="white",
            background_color="sumario",
            alignment="center",
            content_alignment="MIDDLE",
            line_spacing=120,
            spans=root_rt.spans,
        )

        for arrow_x in (188.0, 532.0):
            self.ops.append(
                {
                    "op": "add-line",
                    "slide": key,
                    "line_category": "STRAIGHT",
                    "x": arrow_x,
                    "y": 112.0,
                    "width": 0.0,
                    "height": 22.0,
                    "end_arrow": "FILL_ARROW",
                    "line_weight": 2.0,
                    "color": PALETTE["sumario"],
                }
            )

        branches = slide["branches"]
        card_w = 320.0
        card_xs = [28.0, 372.0]
        for idx, br in enumerate(branches[:2]):
            cx = card_xs[idx]
            accent = br.get("color", "cyan")
            hdr_text_color = "dark_text" if accent == "gold" else "white"
            self._add_textbox(
                key,
                text=br["title"],
                x=cx,
                y=136.0,
                width=card_w,
                height=34.0,
                font_size=15,
                color=hdr_text_color,
                bold=True,
                background_color=accent,
                alignment="center",
                content_alignment="MIDDLE",
                line_spacing=105,
            )
            self._add_textbox(
                key,
                text=" ",
                x=cx,
                y=170.0,
                width=card_w,
                height=120.0,
                font_size=12,
                background_color="light_bg",
                line_spacing=None,
            )
            b = RichTextBuilder()
            b.append(f"{br['tagline']}\n", color="dark_text", bold=True, italic=True, font_size=14)
            b.append("\n", font_size=6)
            for p_idx, line in enumerate(br.get("points", [])):
                b.append(f"◆  {line}", color="body_text", font_size=13)
                if p_idx < len(br.get("points", [])) - 1:
                    b.append("\n", font_size=13)
            rt = b.build()
            self._add_textbox(
                key,
                text=rt.text,
                x=cx + 8.0,
                y=176.0,
                width=card_w - 16.0,
                height=108.0,
                font_size=13,
                color="body_text",
                alignment="left",
                content_alignment=str(br.get("valign", slide.get("valign", "MIDDLE"))),
                line_spacing=BODY_LINE_SPACING,
                spans=rt.spans,
            )

        base = slide.get("foundation")
        if base:
            for arrow_x in (188.0, 532.0):
                self.ops.append(
                    {
                        "op": "add-line",
                        "slide": key,
                        "line_category": "STRAIGHT",
                        "x": arrow_x,
                        "y": 292.0,
                        "width": 0.0,
                        "height": 20.0,
                        "start_arrow": "FILL_ARROW",
                        "line_weight": 2.0,
                        "color": PALETTE["green_dark"],
                    }
                )
            base_bg = base.get("color", "green_dark")
            if base_bg == "green":
                base_bg = "green_dark"
            self._add_textbox(
                key,
                text=f"{base['title']}  —  {base['detail']}",
                x=28.0,
                y=314.0,
                width=664.0,
                height=44.0,
                font_size=14,
                color="white",
                bold=True,
                background_color=base_bg,
                alignment="center",
                content_alignment="MIDDLE",
                line_spacing=115,
            )

        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_comparison_cards(self, slide: dict[str, Any], slide_num: int) -> None:
        """Render 2 side-by-side themed cards with native bullet lists."""
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})
        sec_color = slide.get("color", "cyan")
        self._add_header_and_badge(key, slide["title"], sec_color, centered=False, slide_number=slide_num)

        cards = slide["cards"][:2]
        card_w = 322.0
        xs = [26.0, 372.0]
        for idx, card in enumerate(cards):
            cx = xs[idx]
            c_col = card.get("color", sec_color)
            hdr_txt = "dark_text" if c_col == "gold" else "white"
            self._add_textbox(
                key,
                text=card["title"],
                x=cx,
                y=64.0,
                width=card_w,
                height=38.0,
                font_size=16,
                color=hdr_txt,
                bold=True,
                background_color=c_col,
                alignment="center",
                content_alignment="MIDDLE",
            )
            self._add_textbox(
                key,
                text=" ",
                x=cx,
                y=102.0,
                width=card_w,
                height=252.0,
                font_size=12,
                background_color="light_bg",
                line_spacing=None,
            )
            rt = build_native_bullet_list(
                card.get("bullets", []),
                section_color=c_col,
                default_l0_pt=16,
                default_l1_pt=14,
                space_between_topics=bool(card.get("space_between_topics", slide.get("space_between_topics", False))),
            )
            self._add_textbox(
                key,
                text=rt.text,
                x=cx + 8.0,
                y=112.0,
                width=card_w - 16.0,
                height=232.0,
                font_size=16,
                color="body_text",
                alignment="justify",
                content_alignment=str(card.get("valign", slide.get("valign", "MIDDLE"))),
                line_spacing=BODY_LINE_SPACING,
                create_bullets=True,
                bullet_ranges=rt.bullet_ranges,
                spans=rt.spans,
            )
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_two_column(self, slide: dict[str, Any], slide_num: int) -> None:
        """Render a 2-column content slide (bullets/code on left, diagram/code/bullets on right)."""
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})
        sec_color = slide.get("color", "cyan")
        self._add_header_and_badge(key, slide["title"], sec_color, centered=False, slide_number=slide_num)

        split_ratio = float(slide.get("left_ratio", 0.52))
        gap = 20.0
        left_w = (668.0 - gap) * split_ratio
        right_w = 668.0 - gap - left_w
        left_x = 26.0
        right_x = left_x + left_w + gap

        for col, cx, cw in ((slide["left"], left_x, left_w), (slide["right"], right_x, right_w)):
            ctype = col.get("kind", "bullets")
            if ctype == "bullets":
                col_l0 = int(col.get("font_size", 18))
                col_l1 = max(14, col_l0 - 2)
                rt = build_native_bullet_list(
                    col.get("bullets", []),
                    section_color=sec_color,
                    default_l0_pt=col_l0,
                    default_l1_pt=col_l1,
                    space_between_topics=bool(
                        col.get("space_between_topics", slide.get("space_between_topics", True))
                    ),
                )
                self._add_textbox(
                    key,
                    text=rt.text,
                    x=cx,
                    y=66.0,
                    width=cw,
                    height=286.0,
                    font_size=col_l0,
                    color="body_text",
                    alignment="justify",
                    content_alignment=str(col.get("valign", slide.get("valign", "MIDDLE"))),
                    line_spacing=BODY_LINE_SPACING,
                    create_bullets=True,
                    bullet_ranges=rt.bullet_ranges,
                    spans=rt.spans,
                )
            elif ctype == "code":
                self._add_textbox(
                    key,
                    text=" ",
                    x=cx,
                    y=66.0,
                    width=cw,
                    height=286.0,
                    font_size=12,
                    background_color="code_bg",
                    line_spacing=None,
                )
                self._add_textbox(
                    key,
                    text=col["code"],
                    x=cx + 10.0,
                    y=74.0,
                    width=cw - 20.0,
                    height=270.0,
                    font_size=int(col.get("font_size", 13)),
                    font_family="Courier New",
                    color="dark_text",
                    alignment="left",
                    content_alignment=str(col.get("valign", slide.get("valign", "MIDDLE"))),
                    line_spacing=120,
                )
            elif ctype == "image":
                self._attach_custom_images(
                    key,
                    {
                        "images": [
                            {
                                "file": col.get("file"),
                                "url": col.get("url"),
                                "x": cx,
                                "y": float(col.get("y", 72.0)),
                                "width": float(col.get("width", cw)),
                                "height": float(col.get("height", 260.0)),
                            }
                        ]
                    },
                )
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_table(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})
        sec_color = slide.get("color", "gold")
        self._add_header_and_badge(key, slide["title"], sec_color, centered=False, slide_number=slide_num)

        headers = slide["headers"]
        rows = slide["rows"]
        total_rows = 1 + len(rows)
        cols = len(headers)
        tbl_id = f"TBL_{key}"

        intro = slide.get("intro")
        content_top = 64.0
        content_height = SLIDE_NUMBER_Y - content_top
        intro_height = 28.0
        intro_space = intro_height + 6.0 if intro else 0.0
        default_table_height = 272.0 if intro else 300.0
        table_height = min(float(slide.get("table_height", default_table_height)), content_height - intro_space)
        block_y = content_top + (content_height - intro_space - table_height) / 2
        table_width = 670.9
        table_x = round((SLIDE_W - table_width) / 2, 2)
        if intro:
            self._add_textbox(
                key,
                text=intro,
                x=table_x,
                y=block_y,
                width=table_width,
                height=intro_height,
                font_size=14,
                color="body_text",
                alignment="justify",
                content_alignment="MIDDLE",
            )

        self.ops.append(
            {
                "op": "add-table",
                "slide": key,
                "rows": total_rows,
                "cols": cols,
                "id": tbl_id,
                "x": table_x,
                "y": block_y + intro_space,
                "width": table_width,
                "height": table_height,
            }
        )

        col_widths = slide.get("col_widths")
        if col_widths and len(col_widths) == cols:
            total_w = sum(col_widths)
            scale = table_width / total_w
            for c_idx, cw in enumerate(col_widths):
                self.ops.append(
                    {
                        "op": "updateTableColumnProperties",
                        "updateTableColumnProperties": {
                            "objectId": tbl_id,
                            "columnIndices": [c_idx],
                            "tableColumnProperties": {
                                "columnWidth": {"magnitude": round(cw * scale, 2), "unit": "PT"}
                            },
                            "fields": "columnWidth",
                        },
                    }
                )

        hdr_bg = resolve_color(slide.get("header_bg", "sumario"))
        hdr_fs = int(slide.get("header_font_size", 14))
        for c_idx, h_text in enumerate(headers):
            self.ops.append(
                {
                    "op": "set-table-cell",
                    "table": tbl_id,
                    "row": 0,
                    "col": c_idx,
                    "text": h_text,
                    "color": PALETTE["white"],
                    "bold": True,
                    "font_size": hdr_fs,
                    "font_family": "Arial",
                    "background_color": hdr_bg,
                }
            )

        body_fs = int(slide.get("body_font_size", 14))
        for r_idx, row_vals in enumerate(rows, start=1):
            row_bg = PALETTE["white"] if r_idx % 2 == 1 else PALETTE["light_bg"]
            for c_idx, cell_val in enumerate(row_vals):
                self.ops.append(
                    {
                        "op": "set-table-cell",
                        "table": tbl_id,
                        "row": r_idx,
                        "col": c_idx,
                        "text": cell_val,
                        "color": PALETTE["dark_text"],
                        "bold": (c_idx == 0 and bool(slide.get("bold_first_col", True))),
                        "font_size": body_fs,
                        "font_family": "Arial",
                        "background_color": row_bg,
                    }
                )

        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_case_study(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})
        sec_color = slide.get("color", "orange")
        self._add_header_and_badge(key, slide["title"], sec_color, centered=False, slide_number=slide_num)
        prompts = slide.get("prompts", [])
        panel_height = 146.0 if len(prompts) > 2 else 172.0
        prompts_y = 64.0 + panel_height + 8.0

        self._add_textbox(
            key,
            text=" ",
            x=24.5,
            y=64.0,
            width=670.9,
            height=panel_height,
            font_size=12,
            background_color="light_bg",
            line_spacing=None,
        )
        b = RichTextBuilder()
        b.append(f"{slide.get('scenario_label', 'Cenário Real:')}\n", color=sec_color, bold=True, font_size=15)
        b.append(f"“{slide['narrative']}”", color="dark_text", italic=True, font_size=15)
        rt = b.build()

        self._add_textbox(
            key,
            text=rt.text,
            x=34.5,
            y=70.0,
            width=650.9,
            height=panel_height - 12.0,
            font_size=15,
            color="dark_text",
            alignment="justify",
            content_alignment="MIDDLE",
            line_spacing=BODY_LINE_SPACING,
            spans=rt.spans,
        )

        prompt_rt = build_native_bullet_list(
            prompts,
            section_color=sec_color,
            default_l0_pt=18,
            default_l1_pt=16,
            space_between_topics=bool(slide.get("space_between_topics", True)),
        )
        self._add_textbox(
            key,
            text=prompt_rt.text,
            x=24.5,
            y=prompts_y,
            width=670.9,
            height=364.0 - prompts_y,
            font_size=18,
            color="body_text",
            alignment="justify",
            content_alignment="TOP",
            line_spacing=BODY_LINE_SPACING,
            create_bullets=True,
            bullet_ranges=prompt_rt.bullet_ranges,
            spans=prompt_rt.spans,
        )
        self._attach_custom_images(key, slide)
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def _compile_the_end(self, slide: dict[str, Any], slide_num: int) -> None:
        key = self._next_slide_key()
        self.ops.append({"op": "add-slide", "layout": "BLANK", "id": key})
        self.ops.append({"op": "set-background", "slide": key, "color": PALETTE["white"]})
        self._add_header_and_badge(key, slide.get("title", "The End"), "black", centered=False, slide_number=slide_num)
        end_image = slide.get("image") or self.meta.get("the_end_image", "the_end.jpg")
        end_path = (self.assets_dir / end_image) if end_image else None
        if end_path and end_path.exists():
            self.pending_images.append(
                PendingImage(
                    slide_key=key,
                    file_path=str(end_path),
                    x=224.0,
                    y=65.3,
                    width=272.1,
                    height=313.0,
                )
            )
        else:
            self._add_textbox(
                key,
                text=slide.get("fallback_text", "Obrigado pela atenção!"),
                x=80.0,
                y=155.0,
                width=560.0,
                height=90.0,
                font_size=32,
                color="dark_text",
                bold=True,
                alignment="center",
                content_alignment="MIDDLE",
            )
        if slide.get("notes"):
            self.ops.append({"op": "set-notes", "slide": key, "text": slide["notes"]})

    def compile(self) -> tuple[list[dict[str, Any]], list[PendingTextboxOps], list[PendingImage]]:
        """Compile all slides in spec['slides'] into Pass 1 batch operations."""
        handlers = {
            "cover": self._compile_cover,
            "summary": self._compile_summary,
            "section_divider": self._compile_section_divider,
            "bullets": self._compile_bullets,
            "question": self._compile_question,
            "concept_map": self._compile_concept_map,
            "comparison_cards": self._compile_comparison_cards,
            "two_column": self._compile_two_column,
            "table": self._compile_table,
            "case_study": self._compile_case_study,
            "the_end": self._compile_the_end,
        }
        slides = self.spec.get("slides", [])
        for idx, slide in enumerate(slides, start=1):
            stype = slide["type"]
            if stype not in handlers:
                raise ValueError(f"Unsupported slide type at index {idx}: {stype!r}")
            handlers[stype](slide, idx)
        return self.ops, self.pending_textboxes, self.pending_images


def run_cli(args: list[str]) -> str:
    """Execute a gslides CLI command and return stdout; raise on failure."""
    exe = shutil.which(args[0]) or args[0]
    res = subprocess.run([exe, *args[1:]], capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {' '.join(args)}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res.stdout


def extract_element_xy(el: dict[str, Any]) -> tuple[float, float] | None:
    """Extract rounded (x, y) in points from a Slides API pageElement transform."""
    tr = el.get("transform", {})
    if not tr:
        return None
    x = round(float(tr.get("translateX", 0.0)) / 12700.0, 2)
    y = round(float(tr.get("translateY", 0.0)) / 12700.0, 2)
    return (x, y)


def extract_element_text(el: dict[str, Any]) -> str:
    """Concatenate plain text inside a shape element."""
    tes = el.get("shape", {}).get("text", {}).get("textElements", [])
    return "".join(te.get("textRun", {}).get("content", "") for te in tes)


def build_pass2_batch(
    deck_ast: dict[str, Any],
    resolved_ids: dict[str, str],
    pending_textboxes: list[PendingTextboxOps],
) -> list[dict[str, Any]]:
    """Build Pass-2 batch ops: create-bullets first, followed by style-text spans per element."""
    slide_map = {s["objectId"]: s for s in deck_ast.get("slides", [])}
    pass2_ops: list[dict[str, Any]] = []

    for item in pending_textboxes:
        real_slide_id = resolved_ids.get(item.slide_key)
        if not real_slide_id or real_slide_id not in slide_map:
            continue
        slide_obj = slide_map[real_slide_id]
        target_el_id = None
        for el in slide_obj.get("pageElements", []):
            if "shape" not in el:
                continue
            xy = extract_element_xy(el)
            if not xy or abs(xy[0] - item.x) >= 1.5 or abs(xy[1] - item.y) >= 1.5:
                continue
            raw_txt = extract_element_text(el).lstrip("\t")
            if item.text_prefix and not raw_txt.startswith(item.text_prefix):
                continue
            target_el_id = el["objectId"]
            break
        if not target_el_id:
            raise RuntimeError(
                f"Could not locate textbox on {item.slide_key} ({real_slide_id}) at ({item.x}, {item.y}) prefix={item.text_prefix!r}"
            )

        if item.create_bullets:
            if len(item.bullet_ranges) > 1 or (
                len(item.bullet_ranges) == 1 and item.bullet_ranges[0][0] > 0
            ):
                # Apply create-bullets from bottom to top so removing leading '\t's
                # in later blocks never shifts pre-bullet UTF-16 offsets of earlier blocks.
                for r_start, r_end in reversed(item.bullet_ranges):
                    pass2_ops.append(
                        {
                            "op": "create-bullets",
                            "element": target_el_id,
                            "start": r_start,
                            "end": r_end,
                        }
                    )
            else:
                pass2_ops.append({"op": "create-bullets", "element": target_el_id})

        for sp in item.spans:
            op: dict[str, Any] = {
                "op": "style-text",
                "element": target_el_id,
                "start": sp.start,
                "end": sp.end,
            }
            if sp.color:
                op["color"] = sp.color
            if sp.bold is not None:
                op["bold"] = sp.bold
            if sp.italic is not None:
                op["italic"] = sp.italic
            if sp.strikethrough is not None:
                op["strikethrough"] = sp.strikethrough
            if sp.font_size is not None:
                op["font_size"] = sp.font_size
            if sp.font_family:
                op["font_family"] = sp.font_family
            pass2_ops.append(op)
    return pass2_ops


def _parse_created_presentation_id(output: str) -> str:
    """Extract presentationId from gslides mutate create output (JSON or text)."""
    text = output.strip()
    if text.startswith("{"):
        return json.loads(text)["presentationId"]
    match = re.search(r"\(ID:\s*([A-Za-z0-9_-]+)\)", text)
    if match:
        return match.group(1)
    raise RuntimeError(f"Could not parse presentation ID from gslides output: {output!r}")


def create_presentation(
    spec_path: Path,
    *,
    assets_dir: Path,
    export_pdf: Path | None = None,
    out_batch: Path | None = None,
    title_override: str | None = None,
    dry_run: bool = False,
) -> str | None:
    """Compile spec JSON and optionally create and populate a Google Slides presentation."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    compiler = DeckCompiler(spec, assets_dir=assets_dir)
    pass1_ops, pending_textboxes, pending_images = compiler.compile()

    if out_batch:
        out_batch.parent.mkdir(parents=True, exist_ok=True)
        out_batch.write_text(json.dumps(pass1_ops, ensure_ascii=False, indent=2), encoding="utf-8")

    if dry_run:
        print(f"Dry run complete: {len(compiler.slide_keys)} slides, {len(pass1_ops)} Pass-1 ops.")
        return None

    title = title_override or spec.get("meta", {}).get("deck_title", "Apresentacao - Aula 01")
    pres_id = _parse_created_presentation_id(
        run_cli(["gslides", "mutate", "create", "--title", title, "--json"])
    )
    print(f"Created presentation: {pres_id} ({title})")

    initial_ast = json.loads(run_cli(["gslides", "readonly", "read", pres_id, "--json"]))
    initial_slide_ids = [s["objectId"] for s in initial_ast.get("slides", [])]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        p1_file = tmp / "pass1.json"
        p1_file.write_text(json.dumps(pass1_ops, ensure_ascii=False), encoding="utf-8")
        batch_res = json.loads(
            run_cli(["gslides", "mutate", "batch", pres_id, "-f", str(p1_file), "--json"])
        )
        resolved_ids = batch_res["resolved_ids"]
        print(f"Pass 1 complete: {batch_res.get('operations')} ops, {len(batch_res.get('created_slides', []))} slides")

        for old_sid in initial_slide_ids:
            run_cli(["gslides", "mutate", "delete-slide", pres_id, old_sid, "--json"])

        if pending_textboxes:
            deck_ast = json.loads(run_cli(["gslides", "readonly", "read", pres_id, "--json"]))
            pass2_ops = build_pass2_batch(deck_ast, resolved_ids, pending_textboxes)
            if pass2_ops:
                p2_file = tmp / "pass2_styles.json"
                for offset in range(0, len(pass2_ops), 150):
                    chunk = pass2_ops[offset : offset + 150]
                    p2_file.write_text(json.dumps(chunk, ensure_ascii=False), encoding="utf-8")
                    run_cli(["gslides", "mutate", "batch", pres_id, "-f", str(p2_file), "--json"])
                print(f"Pass 2 complete: applied {len(pass2_ops)} bullet/style ops")

        for img in pending_images:
            real_sid = resolved_ids[img.slide_key]
            asset_file = Path(img.file_path)
            if not asset_file.exists():
                raise FileNotFoundError(f"Missing slide asset: {asset_file}")
            run_cli(
                [
                    "gslides",
                    "mutate",
                    "insert-image-from-file",
                    pres_id,
                    "--slide",
                    real_sid,
                    "--file",
                    str(asset_file),
                    "--x",
                    str(img.x),
                    "--y",
                    str(img.y),
                    "--width",
                    str(img.width),
                    "--height",
                    str(img.height),
                    "--json",
                ]
            )
        print(f"Pass 3 complete: inserted {len(pending_images)} images")

    if export_pdf:
        export_pdf.parent.mkdir(parents=True, exist_ok=True)
        run_cli(["gslides", "readonly", "export", pres_id, str(export_pdf), "--format", "pdf"])
        print(f"Exported PDF: {export_pdf}")

    print(f"URL: https://docs.google.com/presentation/d/{pres_id}/edit")
    return pres_id


def emit_plan(
    spec_path: Path,
    plan_dir: Path,
    assets_dir: Path,
) -> None:
    """Emit Pass-1 batch JSON plus manifests for Pass-2 lists/styling and Pass-3 image inserts."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    compiler = DeckCompiler(spec, assets_dir=assets_dir)
    pass1_ops, pending_textboxes, pending_images = compiler.compile()

    plan_dir.mkdir(parents=True, exist_ok=True)
    (plan_dir / "pass1.json").write_text(json.dumps(pass1_ops, ensure_ascii=False, indent=2), encoding="utf-8")
    styles_data = [
        {
            "slide_key": item.slide_key,
            "x": item.x,
            "y": item.y,
            "text_prefix": item.text_prefix,
            "create_bullets": item.create_bullets,
            "bullet_ranges": [list(rng) for rng in item.bullet_ranges],
            "spans": [
                {
                    "start": sp.start,
                    "end": sp.end,
                    "color": sp.color,
                    "bold": sp.bold,
                    "italic": sp.italic,
                    "strikethrough": sp.strikethrough,
                    "font_size": sp.font_size,
                    "font_family": sp.font_family,
                }
                for sp in item.spans
            ],
        }
        for item in pending_textboxes
    ]
    (plan_dir / "pending_styles.json").write_text(
        json.dumps(styles_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    images_data = [
        {
            "slide_key": img.slide_key,
            "file": img.file_path,
            "x": img.x,
            "y": img.y,
            "width": img.width,
            "height": img.height,
        }
        for img in pending_images
    ]
    (plan_dir / "pending_images.json").write_text(
        json.dumps(images_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Plan emitted to {plan_dir}: {len(compiler.slide_keys)} slides, {len(pass1_ops)} pass1 ops, {len(styles_data)} rich/list textboxes, {len(images_data)} images.")


def build_pass2_from_files(
    ast_path: Path,
    batch_res_path: Path,
    pending_styles_path: Path,
    out_pass2_path: Path,
) -> None:
    """Resolve Slides API element IDs from saved AST and emit Pass-2 list/style batch JSON."""
    deck_ast = json.loads(ast_path.read_text(encoding="utf-8-sig"))
    batch_res = json.loads(batch_res_path.read_text(encoding="utf-8-sig"))
    resolved_ids = batch_res["resolved_ids"]
    raw_styles = json.loads(pending_styles_path.read_text(encoding="utf-8"))
    pending_textboxes = [
        PendingTextboxOps(
            slide_key=item["slide_key"],
            x=item["x"],
            y=item["y"],
            text_prefix=item.get("text_prefix", ""),
            create_bullets=bool(item.get("create_bullets", False)),
            bullet_ranges=[(int(r[0]), int(r[1])) for r in item.get("bullet_ranges", [])],
            spans=[TextStyleSpan(**sp) for sp in item.get("spans", [])],
        )
        for item in raw_styles
    ]
    pass2_ops = build_pass2_batch(deck_ast, resolved_ids, pending_textboxes)
    out_pass2_path.write_text(json.dumps(pass2_ops, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Pass 2 written to {out_pass2_path}: {len(pass2_ops)} bullet/style ops.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Google Slides presentations from a declarative JSON deck spec.")
    parser.add_argument("spec", type=Path, nargs="?", help="Path to deck JSON specification.")
    parser.add_argument("--assets-dir", type=Path, default=DEFAULT_ASSETS_DIR, help="Directory with optional PNG/JPG branding and diagram assets.")
    parser.add_argument("--out-batch", type=Path, default=None, help="Optional path to save generated Pass-1 batch JSON.")
    parser.add_argument("--emit-plan", type=Path, default=None, help="Emit pass1.json, pending_styles.json, pending_images.json into dir.")
    parser.add_argument("--export-pdf", type=Path, default=None, help="Optional path to export final PDF for review.")
    parser.add_argument("--title", type=str, default=None, help="Optional title override for the created presentation.")
    parser.add_argument("--create", action="store_true", help="Create the Google Slides presentation via gslides CLI.")
    parser.add_argument("--build-pass2", nargs=4, metavar=("AST_JSON", "BATCH_RES_JSON", "PENDING_STYLES_JSON", "OUT_PASS2_JSON"), help="Compute Pass-2 list/style batch JSON from saved AST.")
    args = parser.parse_args()

    if args.build_pass2:
        build_pass2_from_files(*(Path(p) for p in args.build_pass2))
        return

    if not args.spec:
        parser.error("spec is required unless --build-pass2 is used.")

    if args.emit_plan:
        emit_plan(args.spec, args.emit_plan, assets_dir=args.assets_dir)
        return

    create_presentation(
        args.spec,
        assets_dir=args.assets_dir,
        export_pdf=args.export_pdf,
        out_batch=args.out_batch,
        title_override=args.title,
        dry_run=not args.create,
    )


if __name__ == "__main__":
    main()
