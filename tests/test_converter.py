"""Integration tests for xfa_to_acroform.converter (end-to-end pipeline)."""

import os

import pikepdf
import pytest

from xfa_to_acroform.converter import convert
from xfa_to_acroform.models import FormSchema

from .conftest import (
    TEMPLATE_RADIO_XML,
    TEMPLATE_STATIC_XML,
    make_plain_pdf_bytes,
    make_xfa_pdf_bytes,
)


class TestConvertSuccess:
    def test_returns_form_schema(self, tmp_path, xfa_pdf_file):
        out = str(tmp_path / "out.pdf")
        schema = convert(xfa_pdf_file, out)
        assert isinstance(schema, FormSchema)

    def test_output_file_exists(self, tmp_path, xfa_pdf_file):
        out = str(tmp_path / "out.pdf")
        convert(xfa_pdf_file, out)
        assert os.path.exists(out)
        assert os.path.getsize(out) > 0

    def test_output_is_valid_pdf(self, tmp_path, xfa_pdf_file):
        out = str(tmp_path / "out.pdf")
        convert(xfa_pdf_file, out)
        with pikepdf.open(out) as pdf:
            assert len(pdf.pages) >= 1

    def test_output_has_acroform(self, tmp_path, xfa_pdf_file):
        out = str(tmp_path / "out.pdf")
        convert(xfa_pdf_file, out)
        with pikepdf.open(out) as pdf:
            assert "/AcroForm" in pdf.Root

    def test_fields_present_in_output(self, tmp_path, xfa_pdf_file):
        out = str(tmp_path / "out.pdf")
        schema = convert(xfa_pdf_file, out)
        total = sum(len(p.fields) for p in schema.pages)
        assert total > 0

    def test_schema_xfa_type_set(self, tmp_path, xfa_pdf_file):
        out = str(tmp_path / "out.pdf")
        schema = convert(xfa_pdf_file, out)
        assert schema.xfa_type in ("static", "dynamic", "unknown")

    def test_schema_metadata_source(self, tmp_path, xfa_pdf_file):
        out = str(tmp_path / "out.pdf")
        schema = convert(xfa_pdf_file, out)
        assert schema.source_metadata.get("input_path") == xfa_pdf_file

    def test_title_from_filename(self, tmp_path):
        pdf_bytes = make_xfa_pdf_bytes()
        inp = str(tmp_path / "myform.pdf")
        out = str(tmp_path / "out.pdf")
        with open(inp, "wb") as f:
            f.write(pdf_bytes)
        schema = convert(inp, out)
        assert schema.title == "myform"

    def test_custom_title(self, tmp_path):
        pdf_bytes = make_xfa_pdf_bytes()
        inp = str(tmp_path / "f.pdf")
        out = str(tmp_path / "out.pdf")
        with open(inp, "wb") as f:
            f.write(pdf_bytes)
        schema = convert(inp, out, title="Custom Title")
        assert schema.title == "Custom Title"

    def test_radio_form_converts(self, tmp_path):
        pdf_bytes = make_xfa_pdf_bytes(TEMPLATE_RADIO_XML)
        inp = str(tmp_path / "radio.pdf")
        out = str(tmp_path / "radio_out.pdf")
        with open(inp, "wb") as f:
            f.write(pdf_bytes)
        schema = convert(inp, out)
        with pikepdf.open(out) as pdf:
            assert "/AcroForm" in pdf.Root


class TestConvertErrors:
    def test_plain_pdf_raises_value_error(self, tmp_path):
        f = tmp_path / "plain.pdf"
        f.write_bytes(make_plain_pdf_bytes())
        with pytest.raises(ValueError, match="XFA"):
            convert(str(f), str(tmp_path / "out.pdf"))

    def test_missing_input_raises(self, tmp_path):
        with pytest.raises(Exception):
            convert(str(tmp_path / "ghost.pdf"), str(tmp_path / "out.pdf"))

    def test_bad_output_path_raises(self, tmp_path, xfa_pdf_file):
        # Writing to a directory should fail.
        with pytest.raises(Exception):
            convert(xfa_pdf_file, str(tmp_path))  # directory, not a file

    def test_field_names_preserved_in_output(self, tmp_path):
        pdf_bytes = make_xfa_pdf_bytes(TEMPLATE_STATIC_XML)
        inp = str(tmp_path / "in.pdf")
        out = str(tmp_path / "out.pdf")
        with open(inp, "wb") as f:
            f.write(pdf_bytes)
        convert(inp, out)
        with pikepdf.open(out) as pdf:
            annots = list(pdf.pages[0].get("/Annots", []))
            names = set()
            for a in annots:
                t = a.get("/T")
                if t is not None:
                    names.add(str(t))
            # Some field names from TEMPLATE_STATIC_XML should appear.
            assert names & {"FirstName", "AcceptTerms", "Gender", "Notes"}
