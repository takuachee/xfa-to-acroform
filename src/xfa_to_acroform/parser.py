"""Parse XFA template XML into a :class:`~xfa_to_acroform.models.FormSchema`.

XFA coordinate system
---------------------
* Origin: top-left corner of the page/subform.
* y increases *downward*.
* Units can be ``in``, ``mm``, ``cm``, ``pt``, ``px``, or bare numbers
  (treated as points by the XFA spec default).

PDF coordinate system
---------------------
* Origin: bottom-left corner of the page.
* y increases *upward*.

The conversion applied here is::

    pdf_y = page_height - xfa_y - field_height
"""

import logging
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple

from .models import FormField, FormSchema, PageInfo

logger = logging.getLogger(__name__)

# ── Default page size (US Letter, in points) ─────────────────────────────────
_LETTER_W: float = 8.5 * 72   # 612 pt
_LETTER_H: float = 11.0 * 72  # 792 pt

# ── Well-known paper stock sizes (width, height in points) ───────────────────
_STOCK: Dict[str, Tuple[float, float]] = {
    "letter":  (_LETTER_W, _LETTER_H),
    "legal":   (8.5 * 72, 14.0 * 72),
    "A4":      (210 * 72 / 25.4, 297 * 72 / 25.4),
    "A5":      (148 * 72 / 25.4, 210 * 72 / 25.4),
    "B5":      (176 * 72 / 25.4, 250 * 72 / 25.4),
    "executive": (7.25 * 72, 10.5 * 72),
}


# ═══════════════════════════════════════════════════════════════════════════════
# Public API
# ═══════════════════════════════════════════════════════════════════════════════


def parse_xfa_template(template_xml: bytes, title: str = "") -> FormSchema:
    """Convert XFA template XML bytes into a :class:`FormSchema`.

    The function handles both bare ``<template>`` roots and the case where
    the bytes represent a full XDP document (``<xdp:xdp>`` wrapper).

    Args:
        template_xml: Raw XML bytes — either the *template* packet or a full
            XDP document.
        title:        Optional form title to embed in the schema.

    Returns:
        Fully-populated :class:`FormSchema`.

    Raises:
        ValueError: If the XML cannot be parsed or no ``<template>`` element
            is found.
    """
    try:
        root = ET.fromstring(template_xml)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XFA XML: {exc}") from exc

    local = _lname(root.tag)
    if local == "xdp":
        template_el = _child(root, "template")
        if template_el is None:
            raise ValueError("No <template> element inside XDP document.")
        root = template_el
    elif local != "template":
        raise ValueError(f"Unexpected root element <{local}>; expected <template>.")

    schema = FormSchema(title=title)

    # The root <template> contains one top-level <subform> (the "form root").
    form_root = _child(root, "subform")
    if form_root is None:
        return schema  # empty form

    # ── Step 1: discover pages ──────────────────────────────────────────────
    page_sizes = _extract_page_sizes(form_root)
    if not page_sizes:
        page_sizes = [(_LETTER_W, _LETTER_H)]

    for pw, ph in page_sizes:
        schema.pages.append(PageInfo(width=pw, height=ph))

    # ── Step 2: walk subforms and collect fields ────────────────────────────
    _walk_subform(form_root, schema, offset_x=0.0, offset_y=0.0, page_idx=0)

    return schema


# ═══════════════════════════════════════════════════════════════════════════════
# Page-size extraction
# ═══════════════════════════════════════════════════════════════════════════════


def _extract_page_sizes(form_root: ET.Element) -> List[Tuple[float, float]]:
    page_set = _child(form_root, "pageSet")
    if page_set is None:
        # Try inheriting dimensions from the root subform itself.
        w = _pts(form_root.get("w", ""))
        h = _pts(form_root.get("h", ""))
        if w and h:
            return [(w, h)]
        return []

    sizes: List[Tuple[float, float]] = []
    for page_area in _children(page_set, "pageArea"):
        w, h = _page_area_size(page_area)
        sizes.append((w, h))

    return sizes


def _page_area_size(page_area: ET.Element) -> Tuple[float, float]:
    # Prefer explicit w/h attributes on <pageArea>.
    w = _pts(page_area.get("w", ""))
    h = _pts(page_area.get("h", ""))
    if w and h:
        return w, h

    # Try the <medium> child element.
    medium = _child(page_area, "medium")
    if medium is not None:
        stock = medium.get("stock", "")
        if stock in _STOCK:
            return _STOCK[stock]

        short_val = _pts(medium.get("short", ""))
        long_val = _pts(medium.get("long", ""))
        if short_val and long_val:
            # "short" = narrow side, "long" = long side → portrait order.
            return short_val, long_val

    return _LETTER_W, _LETTER_H


# ═══════════════════════════════════════════════════════════════════════════════
# Recursive subform / field walker
# ═══════════════════════════════════════════════════════════════════════════════


def _walk_subform(
    subform: ET.Element,
    schema: FormSchema,
    offset_x: float,
    offset_y: float,
    page_idx: int,
) -> int:
    """Recursively traverse a <subform> element collecting fields.

    Accumulates the subform's own ``x``/``y`` offsets onto the running
    ``offset_x``/``offset_y`` so that child positions are absolute.

    Returns the (possibly incremented) page index after processing this
    subform's children.
    """
    my_x = _pts(subform.get("x", "0")) or 0.0
    my_y = _pts(subform.get("y", "0")) or 0.0
    abs_x = offset_x + my_x
    abs_y = offset_y + my_y

    current_page_idx = page_idx

    for child in subform:
        local = _lname(child.tag)

        if local == "pageSet":
            # Already processed during page-size extraction.
            continue

        elif local == "subform":
            # Check for pagePosition attribute — indicates a new page boundary.
            page_position = child.get("pagePosition", "")
            if page_position in ("new", "any") and current_page_idx > page_idx:
                # This subform starts on a new page relative to the first one.
                current_page_idx += 1
            elif _is_page_level_subform(child, schema):
                # Heuristic: subform dimensions match a known page — treat as
                # a page-level container and bump the page index after the first.
                if current_page_idx > page_idx:
                    current_page_idx += 1

            current_page_idx = _walk_subform(
                child, schema, abs_x, abs_y, current_page_idx
            )

        elif local == "field":
            ff = _parse_field(child, abs_x, abs_y, current_page_idx, schema)
            if ff is not None and 0 <= current_page_idx < len(schema.pages):
                schema.pages[current_page_idx].fields.append(ff)

        elif local == "exclGroup":
            _walk_excl_group(child, schema, abs_x, abs_y, current_page_idx)

        # <draw> elements are static content (text, images); skip.

    return current_page_idx


def _is_page_level_subform(subform: ET.Element, schema: FormSchema) -> bool:
    """Return True when a subform's dimensions approximately match a known page."""
    w_raw = subform.get("w", "")
    h_raw = subform.get("h", "")
    if not w_raw or not h_raw:
        return False
    w = _pts(w_raw)
    h = _pts(h_raw)
    if w is None or h is None:
        return False
    tolerance = 2.0  # points
    for page in schema.pages:
        if abs(w - page.width) <= tolerance and abs(h - page.height) <= tolerance:
            return True
    return False


def _walk_excl_group(
    excl: ET.Element,
    schema: FormSchema,
    offset_x: float,
    offset_y: float,
    page_idx: int,
) -> None:
    """Handle an <exclGroup> — a group of mutually-exclusive radio buttons."""
    group_name = excl.get("name", "radioGroup")
    gx = _pts(excl.get("x", "0")) or 0.0
    gy = _pts(excl.get("y", "0")) or 0.0
    abs_x = offset_x + gx
    abs_y = offset_y + gy

    for child in excl:
        if _lname(child.tag) == "field":
            ff = _parse_field(child, abs_x, abs_y, page_idx, schema)
            if ff is not None and 0 <= page_idx < len(schema.pages):
                ff.field_type = "radio"
                ff.group_name = group_name
                schema.pages[page_idx].fields.append(ff)


# ═══════════════════════════════════════════════════════════════════════════════
# Field parsing
# ═══════════════════════════════════════════════════════════════════════════════


def _parse_field(
    el: ET.Element,
    offset_x: float,
    offset_y: float,
    page_idx: int,
    schema: FormSchema,
) -> Optional[FormField]:
    name = el.get("name", "") or f"field_{id(el)}"

    raw_x = _pts(el.get("x", "0"))
    raw_y = _pts(el.get("y", "0"))

    if raw_x is None:
        logger.warning(
            "Field %r has unparseable x coordinate %r; defaulting to 0",
            name, el.get("x"),
        )
        raw_x = 0.0
    if raw_y is None:
        logger.warning(
            "Field %r has unparseable y coordinate %r; defaulting to 0",
            name, el.get("y"),
        )
        raw_y = 0.0

    xfa_x = raw_x + offset_x
    xfa_y = raw_y + offset_y
    width  = _pts(el.get("w", "")) or 72.0
    height = _pts(el.get("h", "")) or 18.0

    # ── Coordinate conversion ───────────────────────────────────────────────
    if 0 <= page_idx < len(schema.pages):
        page_h = schema.pages[page_idx].height
        pdf_y = page_h - xfa_y - height
    else:
        logger.warning(
            "Field %r references page %d but only %d page(s) exist; "
            "placing on page 0",
            name, page_idx, len(schema.pages),
        )
        pdf_y = 0.0
    pdf_x = xfa_x

    # ── UI type ─────────────────────────────────────────────────────────────
    ui_el = _child(el, "ui")
    field_type, extra = _parse_ui(ui_el, name)

    # ── Caption / label ─────────────────────────────────────────────────────
    label = _extract_caption(el)

    # ── Default value ───────────────────────────────────────────────────────
    default_value = _extract_default_value(el)

    # ── Options (choice fields) ─────────────────────────────────────────────
    options, option_values = _extract_items(el)

    # ── Flags ───────────────────────────────────────────────────────────────
    required = False
    validate_el = _child(el, "validate")
    if validate_el is not None:
        null_test = validate_el.get("nullTest", "disabled")
        required = null_test in ("error", "warning")

    readonly = el.get("access", "") == "readOnly"

    # ── Tooltip ─────────────────────────────────────────────────────────────
    tooltip = ""
    assist_el = _child(el, "assist")
    if assist_el is not None:
        tip_el = _child(assist_el, "toolTip")
        if tip_el is not None and tip_el.text:
            tooltip = tip_el.text.strip()

    # ── Radio export value ───────────────────────────────────────────────────
    radio_value = _extract_radio_value(el, name)

    return FormField(
        name=name,
        field_type=field_type,
        x=pdf_x,
        y=pdf_y,
        width=width,
        height=height,
        page=page_idx,
        label=label,
        default_value=default_value,
        options=options,
        option_values=option_values,
        required=required,
        readonly=readonly,
        multiline=extra.get("multiline", False),
        max_length=extra.get("max_length"),
        tooltip=tooltip,
        radio_value=radio_value,
    )


def _parse_ui(ui_el: Optional[ET.Element], field_name: str = "") -> Tuple[str, dict]:
    """Map the <ui> child element to an AcroForm field type string."""
    if ui_el is None:
        return "text", {}

    extra: dict = {}

    for child in ui_el:
        local = _lname(child.tag)

        if local == "textEdit":
            extra["multiline"] = child.get("multiLine", "0") == "1"
            comb = _child(child, "comb")
            if comb is not None:
                nc = comb.get("numberOfCells", "")
                if nc.isdigit():
                    extra["max_length"] = int(nc)
            return "text", extra

        elif local == "checkButton":
            return "checkbox", extra

        elif local == "choiceList":
            open_attr = child.get("open", "userControl")
            # 'always' means listbox; everything else is a combobox/dropdown.
            ftype = "select" if open_attr == "always" else "combobox"
            return ftype, extra

        elif local == "dateTimeEdit":
            return "date", extra

        elif local == "numericEdit":
            return "numeric", extra

        elif local == "passwordEdit":
            return "password", extra

        elif local == "signature":
            return "signature", extra

        elif local == "button":
            return "button", extra

    # Unknown / unrecognised UI — fall back to text and log a warning.
    known_locals = [_lname(c.tag) for c in ui_el]
    if known_locals:
        logger.warning(
            "Field %r has unrecognised <ui> child element(s) %r; "
            "falling back to text field",
            field_name, known_locals,
        )
    return "text", extra


def _extract_caption(el: Optional[ET.Element]) -> str:
    if el is None:
        return ""
    try:
        caption = _child(el, "caption")
        if caption is None:
            return ""
        value = _child(caption, "value")
        if value is None:
            return ""
        for child in value:
            local = _lname(child.tag)
            if local in ("text", "para") and child.text:
                return child.text.strip()
        return ""
    except Exception:
        logger.warning("Exception while extracting caption from element; returning empty string", exc_info=True)
        return ""


def _extract_default_value(el: Optional[ET.Element]) -> str:
    if el is None:
        return ""
    try:
        value_el = _child(el, "value")
        if value_el is None:
            return ""
        for child in value_el:
            local = _lname(child.tag)
            if local in ("text", "integer", "float", "decimal", "date", "time",
                         "dateTime", "boolean", "exData"):
                if child.text:
                    return child.text.strip()
        return ""
    except Exception:
        logger.warning("Exception while extracting default value from element; returning empty string", exc_info=True)
        return ""


def _extract_items(el: Optional[ET.Element]) -> Tuple[List[str], List[str]]:
    """Return (display_labels, export_values) for choice / radio fields."""
    display: List[str] = []
    values: List[str] = []

    if el is None:
        return display, values

    try:
        # <items> may appear directly under <field> or under <ui><choiceList>.
        for items_el in _iter_all(el, "items"):
            save = items_el.get("save", "0")
            texts = [c.text.strip() for c in items_el if c.text]
            if save == "1":
                values = texts
            else:
                display = texts
    except Exception:
        logger.warning("Exception while extracting items from element; returning empty lists", exc_info=True)

    return display, values


def _extract_radio_value(el: ET.Element, fallback: str) -> str:
    """Return the export value for a radio-button field."""
    # The on-value is usually stored in <items save="1">.
    for items_el in _iter_all(el, "items"):
        if items_el.get("save", "0") == "1":
            for child in items_el:
                if child.text:
                    return child.text.strip()
    return fallback


# ═══════════════════════════════════════════════════════════════════════════════
# XML helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _lname(tag: str) -> str:
    """Strip the XML namespace and return only the local name."""
    return tag.split("}")[-1] if "}" in tag else tag


def _child(el: ET.Element, local: str) -> Optional[ET.Element]:
    for c in el:
        if _lname(c.tag) == local:
            return c
    return None


def _children(el: ET.Element, local: str) -> List[ET.Element]:
    return [c for c in el if _lname(c.tag) == local]


def _iter_all(el: ET.Element, local: str) -> List[ET.Element]:
    """Return all descendants (not just children) with the given local name."""
    return [c for c in el.iter() if _lname(c.tag) == local]


# ═══════════════════════════════════════════════════════════════════════════════
# Measurement conversion
# ═══════════════════════════════════════════════════════════════════════════════

_UNIT_TO_PT: Dict[str, float] = {
    "in": 72.0,
    "mm": 72.0 / 25.4,
    "cm": 72.0 / 2.54,
    "pt": 1.0,
    "px": 72.0 / 96.0,  # assumes 96 dpi screen resolution
}


def _pts(value: Optional[str]) -> Optional[float]:
    """Convert an XFA measurement string to PDF points.

    Returns ``None`` when the value is empty, a percentage, or unparseable.
    Returns ``0.0`` for a bare ``"0"`` (no units).
    """
    if not value:
        return None

    s = value.strip()
    if s.endswith("%"):
        return None  # percentage — needs context; caller must handle

    for suffix, factor in _UNIT_TO_PT.items():
        if s.endswith(suffix):
            try:
                return float(s[: -len(suffix)]) * factor
            except ValueError:
                return None

    # Bare number → treat as points (XFA default).
    try:
        return float(s)
    except ValueError:
        return None
