"""Tests for xfa_to_acroform.extractor."""

import pytest

from xfa_to_acroform.extractor import (
    extract_xfa_packets,
    extract_xfa_packets_from_bytes,
    get_template_xml,
)

from .conftest import (
    TEMPLATE_STATIC_XML,
    make_plain_acroform_pdf_bytes,
    make_plain_pdf_bytes,
    make_xfa_pdf_bytes,
)


class TestExtractPacketsFromBytes:
    def test_returns_dict(self):
        data = make_xfa_pdf_bytes()
        packets = extract_xfa_packets_from_bytes(data)
        assert isinstance(packets, dict)

    def test_template_packet_present(self):
        data = make_xfa_pdf_bytes()
        packets = extract_xfa_packets_from_bytes(data)
        assert "template" in packets

    def test_template_content_is_xml(self):
        data = make_xfa_pdf_bytes(TEMPLATE_STATIC_XML)
        packets = extract_xfa_packets_from_bytes(data)
        xml_bytes = packets.get("template", b"")
        assert b"<template" in xml_bytes or b"template" in xml_bytes

    def test_no_acroform_raises(self):
        data = make_plain_pdf_bytes()
        with pytest.raises(ValueError, match="AcroForm"):
            extract_xfa_packets_from_bytes(data)

    def test_no_xfa_raises(self):
        data = make_plain_acroform_pdf_bytes()
        with pytest.raises(ValueError, match="XFA"):
            extract_xfa_packets_from_bytes(data)

    def test_invalid_bytes_raises(self):
        with pytest.raises(ValueError):
            extract_xfa_packets_from_bytes(b"garbage")

    def test_preamble_and_postamble_extracted(self):
        data = make_xfa_pdf_bytes()
        packets = extract_xfa_packets_from_bytes(data)
        assert "preamble" in packets
        assert "postamble" in packets


class TestExtractPacketsFromFile:
    def test_extracts_from_file(self, xfa_pdf_file):
        packets = extract_xfa_packets(xfa_pdf_file)
        assert "template" in packets

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(Exception):
            extract_xfa_packets(str(tmp_path / "nope.pdf"))


class TestGetTemplateXml:
    def test_returns_template_from_packets(self):
        data = make_xfa_pdf_bytes(TEMPLATE_STATIC_XML)
        packets = extract_xfa_packets_from_bytes(data)
        xml = get_template_xml(packets)
        assert xml is not None
        assert b"template" in xml

    def test_returns_none_for_empty_packets(self):
        assert get_template_xml({}) is None

    def test_extracts_template_from_xdp_key(self):
        xdp_xml = (
            b'<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/">'
            b"<template xmlns=\"http://www.xfa.org/schema/xfa-template/3.3/\">"
            b"<subform/></template>"
            b"</xdp:xdp>"
        )
        packets = {"xdp": xdp_xml}
        xml = get_template_xml(packets)
        assert xml is not None
        assert b"subform" in xml

    def test_prefers_template_over_xdp(self):
        packets = {
            "template": b"<template/>",
            "xdp": b"<xdp/>",
        }
        xml = get_template_xml(packets)
        assert xml == b"<template/>"
