"""High-level orchestration: detect → extract → parse → build."""

import os
from typing import Optional

from .builder import build_acroform_pdf
from .detector import XFAInfo, detect_xfa
from .extractor import extract_xfa_packets, get_template_xml
from .models import FormSchema
from .parser import parse_xfa_template


def convert(
    input_path: str,
    output_path: str,
    title: Optional[str] = None,
) -> FormSchema:
    """Convert an XFA PDF to a standard AcroForm PDF.

    Full pipeline:

    1. **Detect** whether the PDF contains XFA (raises ``ValueError`` if not).
    2. **Extract** XFA XML packets from the PDF's ``/AcroForm/XFA`` stream.
    3. **Parse** the ``<template>`` packet into a :class:`~xfa_to_acroform.models.FormSchema`.
    4. **Build** an AcroForm PDF at *output_path*.

    Args:
        input_path:  Path to the source XFA PDF.
        output_path: Destination path for the generated AcroForm PDF.
        title:       Optional form title embedded in the schema metadata.
                     Defaults to the input filename stem.

    Returns:
        The :class:`~xfa_to_acroform.models.FormSchema` that was used to
        produce the output, useful for inspection or serialisation.

    Raises:
        ValueError: If the input PDF does not contain XFA, if extraction
            fails, or if no ``<template>`` packet is found.
        OSError:    If the output file cannot be written.
    """
    if title is None:
        title = os.path.splitext(os.path.basename(input_path))[0]

    # ── 1. Detect ────────────────────────────────────────────────────────────
    info = detect_xfa(input_path)
    if not info.has_xfa:
        raise ValueError(
            f"'{input_path}' does not contain XFA form data. "
            "Only XFA PDFs can be converted."
        )

    # ── 2. Extract ───────────────────────────────────────────────────────────
    packets = extract_xfa_packets(input_path)

    template_xml = get_template_xml(packets)
    if not template_xml:
        raise ValueError(
            "Could not locate a <template> packet in the XFA data. "
            f"Available packets: {list(packets.keys())}"
        )

    # ── 3. Parse ─────────────────────────────────────────────────────────────
    schema = parse_xfa_template(template_xml, title=title)
    schema.xfa_type = info.xfa_type
    schema.source_metadata["input_path"] = input_path
    schema.source_metadata["packets"] = info.packet_names

    # ── 4. Build ─────────────────────────────────────────────────────────────
    build_acroform_pdf(schema, output_path)

    return schema
