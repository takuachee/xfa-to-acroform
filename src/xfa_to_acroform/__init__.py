"""xfa-to-acroform — Convert legacy XFA PDF forms to standard AcroForm PDFs."""

from .builder import build_acroform_pdf
from .converter import convert
from .detector import XFAInfo, detect_xfa, detect_xfa_from_bytes
from .extractor import extract_xfa_packets, extract_xfa_packets_from_bytes, get_template_xml
from .models import FormField, FormSchema, PageInfo
from .parser import parse_xfa_template

__version__ = "0.1.0"
__all__ = [
    # High-level API
    "convert",
    # Detection
    "detect_xfa",
    "detect_xfa_from_bytes",
    "XFAInfo",
    # Extraction
    "extract_xfa_packets",
    "extract_xfa_packets_from_bytes",
    "get_template_xml",
    # Parsing
    "parse_xfa_template",
    # Building
    "build_acroform_pdf",
    # Data models
    "FormField",
    "FormSchema",
    "PageInfo",
]
