"""Build a standard AcroForm PDF from a :class:`~xfa_to_acroform.models.FormSchema`.

The output PDF contains:
* One blank white page per page in the schema, at the correct dimensions.
* A ``/AcroForm`` entry in the document catalog with all form fields.
* Widget annotations for every field, positioned at the coordinates
  supplied by the parser (PDF points, bottom-left origin).
* Minimal appearance streams (borders + fill) so the form renders without
  needing a full PDF viewer layout engine.
* ``NeedAppearances = true`` so conforming viewers regenerate appearances
  that may be missing or incomplete.

Radio-button groups
-------------------
XFA ``<exclGroup>`` elements produce a parent field dictionary (``/FT /Btn``
with the Radio flag) that parents individual widget annotations, one per
option.  The parent holds the group name in ``/T`` and the selected value in
``/V``; each kid widget holds its export value in ``/AS`` and ``/AP``.
"""

import logging
import math
from typing import Dict, List, Optional, Tuple

import pikepdf

from .models import FormField, FormSchema, PageInfo

logger = logging.getLogger(__name__)

# ── Bezier kappa for circle approximation ────────────────────────────────────
# 4/3 * tan(π/8)  ≈  0.5523
_KAPPA: float = 4.0 / 3.0 * math.tan(math.pi / 8.0)

# ── Minimum field dimension (points) ────────────────────────────────────────
_MIN_DIMENSION: float = 1.0


# ═══════════════════════════════════════════════════════════════════════════════
# Public API
# ═══════════════════════════════════════════════════════════════════════════════


def build_acroform_pdf(
    schema: FormSchema,
    output_path: str,
) -> None:
    """Write a standard AcroForm PDF to *output_path*.

    Args:
        schema:      Parsed form structure produced by the parser.
        output_path: Filesystem path for the output PDF.
    """
    pdf = pikepdf.Pdf.new()

    # Shared font resources (referenced from field /DA strings and page Resources).
    helv_ref = pdf.make_indirect(_std_font(pdf, "Helvetica"))
    zadb_ref = pdf.make_indirect(_std_font(pdf, "ZapfDingbats"))

    # Create pages.
    for page_info in schema.pages:
        _add_page(pdf, page_info, helv_ref, zadb_ref)

    # Collect top-level AcroForm field references.
    acroform_fields: List[pikepdf.Object] = []

    for page_idx, page_info in enumerate(schema.pages):
        if page_idx >= len(pdf.pages):
            break
        page_obj = pdf.pages[page_idx]
        page_fields = _add_fields_to_page(pdf, page_obj, page_info, helv_ref, zadb_ref)
        acroform_fields.extend(page_fields)

    # Attach AcroForm to catalog.
    pdf.Root["/AcroForm"] = pdf.make_indirect(
        pikepdf.Dictionary(
            Fields=pikepdf.Array(acroform_fields),
            DA=pikepdf.String("/Helv 10 Tf 0 g"),
            NeedAppearances=pikepdf.Boolean(True),
            DR=pikepdf.Dictionary(
                Font=pikepdf.Dictionary(
                    Helv=helv_ref,
                    ZaDb=zadb_ref,
                )
            ),
        )
    )

    pdf.save(output_path)


# ═══════════════════════════════════════════════════════════════════════════════
# Page creation
# ═══════════════════════════════════════════════════════════════════════════════


def _add_page(
    pdf: pikepdf.Pdf,
    page_info: PageInfo,
    helv_ref: pikepdf.Object,
    zadb_ref: pikepdf.Object,
) -> None:
    w, h = page_info.width, page_info.height

    # A blank white page with the standard PDF fonts available.
    content_stream = pikepdf.Stream(pdf, b"q Q\n")  # save/restore — empty page

    page_dict = pikepdf.Dictionary(
        Type=pikepdf.Name.Page,
        MediaBox=pikepdf.Array([0, 0, w, h]),
        Contents=pdf.make_indirect(content_stream),
        Resources=pikepdf.Dictionary(
            ProcSet=pikepdf.Array([pikepdf.Name.PDF, pikepdf.Name.Text]),
            Font=pikepdf.Dictionary(Helv=helv_ref, ZaDb=zadb_ref),
        ),
    )
    pdf.pages.append(pikepdf.Page(pdf.make_indirect(page_dict)))


# ═══════════════════════════════════════════════════════════════════════════════
# Field → widget annotation dispatch
# ═══════════════════════════════════════════════════════════════════════════════


def _add_fields_to_page(
    pdf: pikepdf.Pdf,
    page_obj: pikepdf.Object,
    page_info: PageInfo,
    helv_ref: pikepdf.Object,
    zadb_ref: pikepdf.Object,
) -> List[pikepdf.Object]:
    """Create widget annotations for all fields on a page.

    Returns the list of top-level AcroForm field references added.
    """
    annots: List[pikepdf.Object] = []
    top_level_fields: List[pikepdf.Object] = []

    # Group radio fields by group_name so we can emit a single parent dict.
    radio_groups: Dict[str, List[FormField]] = {}

    for ff in page_info.fields:
        # Clamp and validate field geometry against page boundaries.
        ff = _clamp_field(ff, page_info.width, page_info.height)
        if ff is None:
            continue

        if ff.field_type == "radio" and ff.group_name:
            radio_groups.setdefault(ff.group_name, []).append(ff)
        else:
            widget_dict = _build_widget(pdf, ff, helv_ref, zadb_ref)
            if widget_dict is not None:
                ref = pdf.make_indirect(widget_dict)
                annots.append(ref)
                top_level_fields.append(ref)

    # Emit radio groups.
    for group_name, members in radio_groups.items():
        parent_ref, kid_refs = _build_radio_group(pdf, group_name, members, zadb_ref)
        if parent_ref is not None:
            top_level_fields.append(parent_ref)
            annots.extend(kid_refs)

    if annots:
        page_obj["/Annots"] = pikepdf.Array(annots)

    return top_level_fields


def _clamp_field(ff: FormField, page_width: float, page_height: float) -> Optional[FormField]:
    """Return a (possibly adjusted) copy of *ff* with coordinates clamped to page.

    Returns ``None`` if the field has zero or negative dimensions after
    applying the minimum size floor.
    """
    import dataclasses

    x = ff.x
    y = ff.y
    width = ff.width
    height = ff.height
    clamped = False

    # Enforce minimum dimensions.
    if width <= 0:
        logger.warning(
            "Field %r has non-positive width %g; using minimum %g pt",
            ff.name, width, _MIN_DIMENSION,
        )
        width = _MIN_DIMENSION
        clamped = True
    if height <= 0:
        logger.warning(
            "Field %r has non-positive height %g; using minimum %g pt",
            ff.name, height, _MIN_DIMENSION,
        )
        height = _MIN_DIMENSION
        clamped = True

    # Clamp x to [0, page_width - width].
    if x < 0:
        logger.warning(
            "Field %r x=%g is negative; clamping to 0", ff.name, x,
        )
        x = 0.0
        clamped = True
    if x + width > page_width:
        new_width = max(_MIN_DIMENSION, page_width - x)
        if new_width != width:
            logger.warning(
                "Field %r extends beyond right page edge (x=%g, w=%g, page_w=%g); "
                "clamping width to %g",
                ff.name, x, width, page_width, new_width,
            )
            width = new_width
            clamped = True

    # Clamp y to [0, page_height - height].
    if y < 0:
        logger.warning(
            "Field %r y=%g is negative; clamping to 0", ff.name, y,
        )
        y = 0.0
        clamped = True
    if y + height > page_height:
        new_height = max(_MIN_DIMENSION, page_height - y)
        if new_height != height:
            logger.warning(
                "Field %r extends beyond top page edge (y=%g, h=%g, page_h=%g); "
                "clamping height to %g",
                ff.name, y, height, page_height, new_height,
            )
            height = new_height
            clamped = True

    if clamped:
        ff = dataclasses.replace(ff, x=x, y=y, width=width, height=height)

    return ff


def _build_widget(
    pdf: pikepdf.Pdf,
    ff: FormField,
    helv_ref: pikepdf.Object,
    zadb_ref: pikepdf.Object,
) -> Optional[pikepdf.Dictionary]:
    rect = _rect(ff)
    ft = ff.field_type

    if ft in ("text", "numeric", "date", "password"):
        return _text_widget(pdf, ff, rect, helv_ref)
    elif ft == "checkbox":
        return _checkbox_widget(pdf, ff, rect, zadb_ref)
    elif ft in ("combobox", "select"):
        return _choice_widget(pdf, ff, rect, helv_ref)
    elif ft == "button":
        return _button_widget(pdf, ff, rect, helv_ref)
    elif ft == "signature":
        return _signature_widget(pdf, ff, rect)
    else:
        # Unknown — render as text.
        logger.warning(
            "Field %r has unknown field_type %r; rendering as text field",
            ff.name, ft,
        )
        return _text_widget(pdf, ff, rect, helv_ref)


# ═══════════════════════════════════════════════════════════════════════════════
# Text field
# ═══════════════════════════════════════════════════════════════════════════════


def _text_widget(
    pdf: pikepdf.Pdf,
    ff: FormField,
    rect: pikepdf.Array,
    helv_ref: pikepdf.Object,
) -> pikepdf.Dictionary:
    flags = _field_flags(ff)
    if ff.multiline:
        flags |= 1 << 12   # Multiline
    if ff.field_type == "password":
        flags |= 1 << 13   # Password

    d = pikepdf.Dictionary(
        Type=pikepdf.Name.Annot,
        Subtype=pikepdf.Name.Widget,
        FT=pikepdf.Name.Tx,
        Rect=rect,
        T=pikepdf.String(ff.name),
        TU=pikepdf.String(ff.tooltip or ff.label),
        DA=pikepdf.String("/Helv 10 Tf 0 g"),
        Ff=flags,
        F=4,  # Print
    )

    if ff.default_value:
        d["/V"] = pikepdf.String(ff.default_value)
        d["/DV"] = pikepdf.String(ff.default_value)
    if ff.max_length is not None:
        d["/MaxLen"] = ff.max_length

    d["/AP"] = _text_ap(pdf, ff, helv_ref)
    return d


def _text_ap(
    pdf: pikepdf.Pdf,
    ff: FormField,
    helv_ref: pikepdf.Object,
) -> pikepdf.Dictionary:
    w, h = ff.width, ff.height
    cs = _border_fill_cs(w, h)
    # Add value text if present.
    if ff.default_value:
        margin = 2.0
        cs += (
            f"BT\n"
            f"/Helv 10 Tf\n"
            f"0 0 0 rg\n"
            f"{margin:.2f} {(h - 12) / 2:.2f} Td\n"
            f"({_pdf_escape(ff.default_value)}) Tj\n"
            f"ET\n"
        )
    stream = _form_xobject(pdf, cs, w, h, font_key="Helv", font_ref=helv_ref)
    return pikepdf.Dictionary(N=pdf.make_indirect(stream))


# ═══════════════════════════════════════════════════════════════════════════════
# Checkbox
# ═══════════════════════════════════════════════════════════════════════════════


def _checkbox_widget(
    pdf: pikepdf.Pdf,
    ff: FormField,
    rect: pikepdf.Array,
    zadb_ref: pikepdf.Object,
) -> pikepdf.Dictionary:
    is_checked = ff.default_value.lower() in ("1", "true", "yes", "on", "checked")
    v_state = pikepdf.Name("/Yes") if is_checked else pikepdf.Name("/Off")

    d = pikepdf.Dictionary(
        Type=pikepdf.Name.Annot,
        Subtype=pikepdf.Name.Widget,
        FT=pikepdf.Name.Btn,
        Rect=rect,
        T=pikepdf.String(ff.name),
        TU=pikepdf.String(ff.tooltip or ff.label),
        DA=pikepdf.String("/ZaDb 10 Tf 0 g"),
        Ff=_field_flags(ff),
        F=4,
        V=v_state,
        DV=pikepdf.Name("/Off"),
        AS=v_state,
    )
    d["/AP"] = _checkbox_ap(pdf, ff, zadb_ref)
    return d


def _checkbox_ap(
    pdf: pikepdf.Pdf,
    ff: FormField,
    zadb_ref: pikepdf.Object,
) -> pikepdf.Dictionary:
    w, h = ff.width, ff.height

    off_cs = _border_fill_cs(w, h)
    on_cs = _border_fill_cs(w, h) + _checkmark_cs(w, h)

    off_s = _form_xobject(pdf, off_cs, w, h)
    on_s = _form_xobject(pdf, on_cs, w, h, font_key="ZaDb", font_ref=zadb_ref)

    return pikepdf.Dictionary(
        N=pikepdf.Dictionary(
            Off=pdf.make_indirect(off_s),
            Yes=pdf.make_indirect(on_s),
        )
    )


def _checkmark_cs(w: float, h: float) -> str:
    """PDF content for a simple checkmark drawn with line segments."""
    margin = max(w, h) * 0.15
    x0, y0 = margin, h * 0.45
    x1, y1 = w * 0.4, margin
    x2, y2 = w - margin, h - margin
    return (
        f"0 0 0 RG\n"
        f"1.5 w\n"
        f"{x0:.2f} {y0:.2f} m\n"
        f"{x1:.2f} {y1:.2f} l\n"
        f"{x2:.2f} {y2:.2f} l\n"
        f"S\n"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# Choice field (combobox / listbox)
# ═══════════════════════════════════════════════════════════════════════════════


def _choice_widget(
    pdf: pikepdf.Pdf,
    ff: FormField,
    rect: pikepdf.Array,
    helv_ref: pikepdf.Object,
) -> pikepdf.Dictionary:
    is_combo = ff.field_type == "combobox"
    flags = _field_flags(ff)
    if is_combo:
        flags |= 1 << 17   # Combo

    opts = _build_opt_array(ff)

    d = pikepdf.Dictionary(
        Type=pikepdf.Name.Annot,
        Subtype=pikepdf.Name.Widget,
        FT=pikepdf.Name.Ch,
        Rect=rect,
        T=pikepdf.String(ff.name),
        TU=pikepdf.String(ff.tooltip or ff.label),
        DA=pikepdf.String("/Helv 10 Tf 0 g"),
        Ff=flags,
        F=4,
    )

    if opts:
        d["/Opt"] = pikepdf.Array(opts)
    if ff.default_value:
        d["/V"] = pikepdf.String(ff.default_value)
        d["/DV"] = pikepdf.String(ff.default_value)

    d["/AP"] = _text_ap(pdf, ff, helv_ref)  # Reuse simple text appearance.
    return d


def _build_opt_array(ff: FormField) -> List[pikepdf.Object]:
    opts: List[pikepdf.Object] = []
    for idx, label in enumerate(ff.options):
        if idx < len(ff.option_values) and ff.option_values[idx] != label:
            opts.append(pikepdf.Array([pikepdf.String(ff.option_values[idx]),
                                       pikepdf.String(label)]))
        else:
            opts.append(pikepdf.String(label))
    return opts


# ═══════════════════════════════════════════════════════════════════════════════
# Push button
# ═══════════════════════════════════════════════════════════════════════════════


def _button_widget(
    pdf: pikepdf.Pdf,
    ff: FormField,
    rect: pikepdf.Array,
    helv_ref: pikepdf.Object,
) -> pikepdf.Dictionary:
    caption = ff.label or ff.name
    d = pikepdf.Dictionary(
        Type=pikepdf.Name.Annot,
        Subtype=pikepdf.Name.Widget,
        FT=pikepdf.Name.Btn,
        Rect=rect,
        T=pikepdf.String(ff.name),
        TU=pikepdf.String(ff.tooltip or ff.label),
        DA=pikepdf.String("/Helv 10 Tf 0 g"),
        Ff=1 << 16,   # Pushbutton
        F=4,
        MK=pikepdf.Dictionary(CA=pikepdf.String(caption)),
    )

    w, h = ff.width, ff.height
    btn_cs = (
        _border_fill_cs(w, h, fill_gray=0.8)
        + f"BT\n/Helv 9 Tf\n0 0 0 rg\n"
        f"{w / 2 - len(caption) * 2.5:.2f} {(h - 9) / 2:.2f} Td\n"
        f"({_pdf_escape(caption)}) Tj\nET\n"
    )
    stream = _form_xobject(pdf, btn_cs, w, h, font_key="Helv", font_ref=helv_ref)
    d["/AP"] = pikepdf.Dictionary(N=pdf.make_indirect(stream))
    return d


# ═══════════════════════════════════════════════════════════════════════════════
# Signature field
# ═══════════════════════════════════════════════════════════════════════════════


def _signature_widget(
    pdf: pikepdf.Pdf,
    ff: FormField,
    rect: pikepdf.Array,
) -> pikepdf.Dictionary:
    w, h = ff.width, ff.height
    sig_cs = (
        _border_fill_cs(w, h, stroke_width=1.5)
    )
    stream = _form_xobject(pdf, sig_cs, w, h)

    d = pikepdf.Dictionary(
        Type=pikepdf.Name.Annot,
        Subtype=pikepdf.Name.Widget,
        FT=pikepdf.Name.Sig,
        Rect=rect,
        T=pikepdf.String(ff.name),
        TU=pikepdf.String(ff.tooltip or ff.label),
        F=4,
        Ff=0,
    )
    d["/AP"] = pikepdf.Dictionary(N=pdf.make_indirect(stream))
    return d


# ═══════════════════════════════════════════════════════════════════════════════
# Radio button group
# ═══════════════════════════════════════════════════════════════════════════════


def _build_radio_group(
    pdf: pikepdf.Pdf,
    group_name: str,
    members: List[FormField],
    zadb_ref: pikepdf.Object,
) -> Tuple[Optional[pikepdf.Object], List[pikepdf.Object]]:
    if not members:
        return None, []

    # Determine initial selected value.
    selected = next(
        (m.radio_value or m.name for m in members
         if m.default_value.lower() not in ("", "0", "false", "off")),
        "",
    )

    # Create kids first so we can gather refs.
    kid_dicts: List[pikepdf.Dictionary] = []
    kid_refs: List[pikepdf.Object] = []
    for m in members:
        export = m.radio_value or m.name
        ap_state = pikepdf.Name(f"/{export}") if (export == selected) else pikepdf.Name("/Off")
        kid = pikepdf.Dictionary(
            Type=pikepdf.Name.Annot,
            Subtype=pikepdf.Name.Widget,
            Rect=_rect(m),
            F=4,
            DA=pikepdf.String("/ZaDb 10 Tf 0 g"),
            AS=ap_state,
        )
        kid["/AP"] = _radio_ap(pdf, m, export, zadb_ref)
        kid_dicts.append(kid)

    # Make kids indirect and collect refs.
    for kd in kid_dicts:
        kid_refs.append(pdf.make_indirect(kd))

    # Build parent field.
    parent = pikepdf.Dictionary(
        FT=pikepdf.Name.Btn,
        T=pikepdf.String(group_name),
        Ff=1 << 15,   # Radio
        Kids=pikepdf.Array(kid_refs),
        V=pikepdf.Name(f"/{selected}") if selected else pikepdf.Name("/Off"),
        DV=pikepdf.Name("/Off"),
    )
    parent_ref = pdf.make_indirect(parent)

    # Set /Parent on each kid.
    for kd in kid_dicts:
        kd["/Parent"] = parent_ref

    return parent_ref, list(kid_refs)


def _radio_ap(
    pdf: pikepdf.Pdf,
    ff: FormField,
    export_value: str,
    zadb_ref: pikepdf.Object,
) -> pikepdf.Dictionary:
    w, h = ff.width, ff.height

    off_s = _form_xobject(pdf, _circle_cs(w, h, filled=False), w, h)
    on_s = _form_xobject(
        pdf, _circle_cs(w, h, filled=True), w, h,
        font_key="ZaDb", font_ref=zadb_ref,
    )

    return pikepdf.Dictionary(
        N=pikepdf.Dictionary(**{"Off": pdf.make_indirect(off_s),
                                export_value: pdf.make_indirect(on_s)})
    )


# ═══════════════════════════════════════════════════════════════════════════════
# Appearance-stream helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _border_fill_cs(
    w: float,
    h: float,
    fill_gray: float = 1.0,
    stroke_gray: float = 0.0,
    stroke_width: float = 0.5,
) -> str:
    """Return PDF content that draws a filled, stroked rectangle."""
    return (
        f"q\n"
        f"{fill_gray:.3f} g\n"
        f"0 0 {w:.3f} {h:.3f} re f\n"
        f"{stroke_gray:.3f} G\n"
        f"{stroke_width:.3f} w\n"
        f"0 0 {w:.3f} {h:.3f} re S\n"
        f"Q\n"
    )


def _circle_cs(w: float, h: float, filled: bool) -> str:
    """Draw a circle inscribed in the bounding box using Bezier curves."""
    cx, cy = w / 2.0, h / 2.0
    r = min(w, h) / 2.0 - 1.0
    k = r * _KAPPA

    circle = (
        f"{cx:.3f} {cy + r:.3f} m\n"
        f"{cx + k:.3f} {cy + r:.3f} {cx + r:.3f} {cy + k:.3f} {cx + r:.3f} {cy:.3f} c\n"
        f"{cx + r:.3f} {cy - k:.3f} {cx + k:.3f} {cy - r:.3f} {cx:.3f} {cy - r:.3f} c\n"
        f"{cx - k:.3f} {cy - r:.3f} {cx - r:.3f} {cy - k:.3f} {cx - r:.3f} {cy:.3f} c\n"
        f"{cx - r:.3f} {cy + k:.3f} {cx - k:.3f} {cy + r:.3f} {cx:.3f} {cy + r:.3f} c\n"
    )

    if filled:
        dr = r * 0.45  # inner dot radius
        dk = dr * _KAPPA
        dot = (
            f"{cx:.3f} {cy + dr:.3f} m\n"
            f"{cx + dk:.3f} {cy + dr:.3f} {cx + dr:.3f} {cy + dk:.3f} {cx + dr:.3f} {cy:.3f} c\n"
            f"{cx + dr:.3f} {cy - dk:.3f} {cx + dk:.3f} {cy - dr:.3f} {cx:.3f} {cy - dr:.3f} c\n"
            f"{cx - dk:.3f} {cy - dr:.3f} {cx - dr:.3f} {cy - dk:.3f} {cx - dr:.3f} {cy:.3f} c\n"
            f"{cx - dr:.3f} {cy + dk:.3f} {cx - dk:.3f} {cy + dr:.3f} {cx:.3f} {cy + dr:.3f} c\n"
            f"f\n"
        )
        return (
            f"q\n1 g\n0 0 {w:.3f} {h:.3f} re f\n"
            f"0 G 0.5 w\n{circle}S\n"
            f"0 g\n{dot}"
            f"Q\n"
        )
    else:
        return (
            f"q\n1 g\n0 0 {w:.3f} {h:.3f} re f\n"
            f"0 G 0.5 w\n{circle}S\n"
            f"Q\n"
        )


def _form_xobject(
    pdf: pikepdf.Pdf,
    content: str,
    w: float,
    h: float,
    font_key: Optional[str] = None,
    font_ref: Optional[pikepdf.Object] = None,
) -> pikepdf.Stream:
    """Create a Form XObject stream with the given PDF content."""
    stream = pikepdf.Stream(pdf, content.encode("latin-1"))
    stream["/Type"] = pikepdf.Name.XObject
    stream["/Subtype"] = pikepdf.Name.Form
    stream["/BBox"] = pikepdf.Array([0, 0, w, h])

    if font_key and font_ref is not None:
        stream["/Resources"] = pikepdf.Dictionary(
            ProcSet=pikepdf.Array([pikepdf.Name.PDF, pikepdf.Name.Text]),
            Font=pikepdf.Dictionary(**{font_key: font_ref}),
        )
    return stream


# ═══════════════════════════════════════════════════════════════════════════════
# Utility helpers
# ═══════════════════════════════════════════════════════════════════════════════


def _rect(ff: FormField) -> pikepdf.Array:
    return pikepdf.Array([ff.x, ff.y, ff.x + ff.width, ff.y + ff.height])


def _field_flags(ff: FormField) -> int:
    flags = 0
    if ff.readonly:
        flags |= 1         # ReadOnly (bit 1)
    if ff.required:
        flags |= 1 << 1    # Required (bit 2)
    return flags


def _std_font(pdf: pikepdf.Pdf, base_font: str) -> pikepdf.Dictionary:
    d = pikepdf.Dictionary(
        Type=pikepdf.Name.Font,
        Subtype=pikepdf.Name.Type1,
        BaseFont=pikepdf.Name(f"/{base_font}"),
    )
    if base_font != "ZapfDingbats":
        d["/Encoding"] = pikepdf.Name("/WinAnsiEncoding")
    return d


def _pdf_escape(text: str) -> str:
    """Minimal escaping for text inside a PDF literal string.

    Escapes backslash, parentheses, and newline characters per the PDF spec.
    """
    return (
        text
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )
