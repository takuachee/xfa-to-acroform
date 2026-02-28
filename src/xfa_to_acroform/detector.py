"""Detect XFA forms in PDF files."""

import io
import logging
from dataclasses import dataclass, field
from typing import List, Optional

import pikepdf

logger = logging.getLogger(__name__)


@dataclass
class XFAInfo:
    """Result of XFA detection on a PDF."""

    has_xfa: bool
    xfa_type: str          # 'static' | 'dynamic' | 'unknown' | 'none'
    packet_names: List[str] = field(default_factory=list)


def detect_xfa(pdf_path: str) -> XFAInfo:
    """Detect whether a PDF file contains XFA form data.

    Args:
        pdf_path: Filesystem path to the PDF.

    Returns:
        XFAInfo describing what was found.

    Raises:
        ValueError: If the file cannot be opened as a PDF.
    """
    try:
        with pikepdf.open(pdf_path) as pdf:
            return _detect(pdf)
    except pikepdf.PdfError as exc:
        raise ValueError(f"Cannot open PDF '{pdf_path}': {exc}") from exc


def detect_xfa_from_bytes(data: bytes) -> XFAInfo:
    """Detect XFA from raw PDF bytes.

    Args:
        data: PDF file contents.

    Returns:
        XFAInfo describing what was found.
    """
    try:
        with pikepdf.open(io.BytesIO(data)) as pdf:
            return _detect(pdf)
    except pikepdf.PdfError as exc:
        raise ValueError(f"Cannot parse PDF bytes: {exc}") from exc


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _detect(pdf: pikepdf.Pdf) -> XFAInfo:
    catalog = pdf.Root

    if "/AcroForm" not in catalog:
        return XFAInfo(has_xfa=False, xfa_type="none")

    acroform = catalog.AcroForm  # type: ignore[attr-defined]
    if "/XFA" not in acroform:
        return XFAInfo(has_xfa=False, xfa_type="none")

    xfa = acroform["/XFA"]
    packet_names = _collect_packet_names(xfa)
    xfa_type = _infer_type(xfa, packet_names)

    return XFAInfo(has_xfa=True, xfa_type=xfa_type, packet_names=packet_names)


def _collect_packet_names(xfa: pikepdf.Object) -> List[str]:
    """Return the list of XFA packet names found in the /XFA value."""
    if isinstance(xfa, pikepdf.Array):
        names: List[str] = []
        items = list(xfa)
        for i in range(0, len(items) - 1, 2):
            names.append(str(items[i]))
        return names
    # Single stream → treat as monolithic XDP
    return ["xdp"]


def _infer_type(xfa: pikepdf.Object, packet_names: List[str]) -> str:
    """Heuristically classify as static or dynamic XFA."""
    try:
        template_bytes = _read_template_bytes(xfa, packet_names)
    except Exception as exc:
        logger.warning(
            "Failed to read template bytes during XFA type inference: %s", exc,
        )
        return "unknown"

    if template_bytes is None:
        return "unknown"

    # Dynamic XFA carries a <dynamicRender> element or uses flow-only layout.
    if b"<dynamicRender" in template_bytes or b"dynamicRender" in template_bytes:
        return "dynamic"
    if b'layout="position"' in template_bytes or b"layout='position'" in template_bytes:
        return "static"
    # Most government / enterprise forms we target are static.
    return "static"


def _read_template_bytes(xfa: pikepdf.Object, packet_names: List[str]) -> Optional[bytes]:
    if isinstance(xfa, pikepdf.Array):
        items = list(xfa)
        for i in range(0, len(items) - 1, 2):
            if str(items[i]) == "template":
                try:
                    return items[i + 1].read_bytes()
                except Exception as exc:
                    logger.warning(
                        "Could not read 'template' packet stream: %s", exc,
                    )
                    return None
    else:
        try:
            return xfa.read_bytes()
        except Exception as exc:
            logger.warning(
                "Could not read monolithic XFA stream: %s", exc,
            )
            return None
    return None
