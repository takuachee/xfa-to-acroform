"""Tests for xfa_to_acroform.detector."""

import pytest

from xfa_to_acroform.detector import XFAInfo, detect_xfa, detect_xfa_from_bytes

from .conftest import (
    TEMPLATE_STATIC_XML,
    make_plain_acroform_pdf_bytes,
    make_plain_pdf_bytes,
    make_xfa_pdf_bytes,
)


class TestDetectXfaFromBytes:
    def test_detects_xfa_present(self):
        data = make_xfa_pdf_bytes(TEMPLATE_STATIC_XML)
        info = detect_xfa_from_bytes(data)
        assert info.has_xfa is True

    def test_xfa_type_static(self):
        data = make_xfa_pdf_bytes(TEMPLATE_STATIC_XML)
        info = detect_xfa_from_bytes(data)
        assert info.xfa_type in ("static", "unknown")

    def test_packet_names_populated(self):
        data = make_xfa_pdf_bytes()
        info = detect_xfa_from_bytes(data)
        assert "template" in info.packet_names

    def test_no_acroform(self):
        data = make_plain_pdf_bytes()
        info = detect_xfa_from_bytes(data)
        assert info.has_xfa is False
        assert info.xfa_type == "none"

    def test_acroform_without_xfa(self):
        data = make_plain_acroform_pdf_bytes()
        info = detect_xfa_from_bytes(data)
        assert info.has_xfa is False
        assert info.xfa_type == "none"

    def test_invalid_bytes_raises(self):
        with pytest.raises(ValueError, match="Cannot parse PDF"):
            detect_xfa_from_bytes(b"not a pdf")


class TestDetectXfaFromFile:
    def test_detects_from_path(self, xfa_pdf_file):
        info = detect_xfa(xfa_pdf_file)
        assert info.has_xfa is True

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(Exception):
            detect_xfa(str(tmp_path / "nonexistent.pdf"))

    def test_returns_xfainfo_instance(self, xfa_pdf_file):
        result = detect_xfa(xfa_pdf_file)
        assert isinstance(result, XFAInfo)

    def test_plain_pdf_file(self, tmp_path, plain_pdf_bytes):
        f = tmp_path / "plain.pdf"
        f.write_bytes(plain_pdf_bytes)
        info = detect_xfa(str(f))
        assert info.has_xfa is False

    def test_dynamic_xfa_detected(self):
        # A template containing 'dynamicRender' should be classified as dynamic.
        dynamic_tmpl = b"""<?xml version="1.0"?>
        <template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform><dynamicRender>required</dynamicRender></subform>
        </template>"""
        data = make_xfa_pdf_bytes(dynamic_tmpl)
        info = detect_xfa_from_bytes(data)
        assert info.has_xfa is True
        assert info.xfa_type == "dynamic"
