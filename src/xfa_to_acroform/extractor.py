"""Extract XFA XML packets from PDF files."""

import io
import logging
import xml.etree.ElementTree as ET
from typing import Dict, Optional

import pikepdf

logger = logging.getLogger(__name__)


def extract_xfa_packets(pdf_path: str) -> Dict[str, bytes]:
    """Extract all XFA XML packets from a PDF file.

    Args:
        pdf_path: Filesystem path to the PDF.

    Returns:
        Mapping of packet name → raw XML bytes.
        When the XFA is stored as a single stream the key is ``'xdp'``.

    Raises:
        ValueError: If the file is not a PDF, lacks AcroForm, or has no XFA.
    """
    try:
        with pikepdf.open(pdf_path) as pdf:
            return _extract(pdf)
    except pikepdf.PdfError as exc:
        raise ValueError(f"Cannot open PDF '{pdf_path}': {exc}") from exc


def extract_xfa_packets_from_bytes(data: bytes) -> Dict[str, bytes]:
    """Extract XFA packets from raw PDF bytes.

    Args:
        data: PDF file contents.

    Returns:
        Mapping of packet name → raw XML bytes.
    """
    try:
        with pikepdf.open(io.BytesIO(data)) as pdf:
            return _extract(pdf)
    except pikepdf.PdfError as exc:
        raise ValueError(f"Cannot parse PDF bytes: {exc}") from exc


def get_template_xml(packets: Dict[str, bytes]) -> Optional[bytes]:
    """Return template XML bytes from an already-extracted packet mapping.

    If the packets dict contains a ``'template'`` key that is returned
    directly.  If only an ``'xdp'`` key exists the ``<template>`` element is
    extracted from the XDP envelope.

    Args:
        packets: Dictionary returned by :func:`extract_xfa_packets`.

    Returns:
        Template XML bytes, or ``None`` if no template was found.
    """
    if "template" in packets:
        return packets["template"]
    if "xdp" in packets:
        return _pull_template_from_xdp(packets["xdp"])
    return None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _extract(pdf: pikepdf.Pdf) -> Dict[str, bytes]:
    catalog = pdf.Root

    if "/AcroForm" not in catalog:
        raise ValueError("PDF does not contain an AcroForm dictionary.")

    acroform = catalog.AcroForm  # type: ignore[attr-defined]

    if "/XFA" not in acroform:
        raise ValueError("AcroForm does not contain XFA data.")

    xfa = acroform["/XFA"]
    packets = _read_packets(xfa)
    logger.info(
        "Extracted %d XFA packet(s): %s", len(packets), list(packets.keys()),
    )
    return packets


def _read_packets(xfa: pikepdf.Object) -> Dict[str, bytes]:
    packets: Dict[str, bytes] = {}

    if isinstance(xfa, pikepdf.Array):
        items = list(xfa)
        for i in range(0, len(items) - 1, 2):
            name = str(items[i])
            stream = items[i + 1]
            try:
                packets[name] = stream.read_bytes()
            except Exception as exc:
                logger.warning(
                    "Could not read XFA packet %r: %s; storing empty bytes",
                    name, exc,
                )
                packets[name] = b""
    else:
        # Monolithic stream (full XDP document)
        try:
            packets["xdp"] = xfa.read_bytes()
        except Exception as exc:
            logger.warning(
                "Could not read monolithic XFA stream: %s; storing empty bytes",
                exc,
            )
            packets["xdp"] = b""

    return packets


def _pull_template_from_xdp(xdp_bytes: bytes) -> Optional[bytes]:
    """Extract the <template> element from a full XDP XML document."""
    try:
        root = ET.fromstring(xdp_bytes)
    except ET.ParseError:
        return None

    for child in root:
        local = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if local == "template":
            return ET.tostring(child, encoding="unicode").encode("utf-8")

    return None
