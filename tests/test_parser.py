"""Tests for xfa_to_acroform.parser."""

import pytest

from xfa_to_acroform.models import FormField, FormSchema, PageInfo
from xfa_to_acroform.parser import _pts, parse_xfa_template

from .conftest import (
    TEMPLATE_MULTIPAGE_XML,
    TEMPLATE_RADIO_XML,
    TEMPLATE_STATIC_XML,
)


# ── Unit tests for the measurement converter ──────────────────────────────────


class TestMeasurementConversion:
    def test_inches(self):
        assert _pts("1in") == pytest.approx(72.0)

    def test_half_inch(self):
        assert _pts("0.5in") == pytest.approx(36.0)

    def test_mm(self):
        assert _pts("25.4mm") == pytest.approx(72.0, rel=1e-4)

    def test_cm(self):
        assert _pts("2.54cm") == pytest.approx(72.0, rel=1e-4)

    def test_pt(self):
        assert _pts("72pt") == pytest.approx(72.0)

    def test_px(self):
        # 96 px = 72 pt
        assert _pts("96px") == pytest.approx(72.0, rel=1e-4)

    def test_bare_number_treated_as_points(self):
        assert _pts("36") == pytest.approx(36.0)

    def test_none_input(self):
        assert _pts(None) is None

    def test_empty_string(self):
        assert _pts("") is None

    def test_percentage_returns_none(self):
        assert _pts("50%") is None

    def test_invalid_string_returns_none(self):
        assert _pts("auto") is None


# ── FormSchema structure tests ─────────────────────────────────────────────────


class TestParseStaticTemplate:
    def setup_method(self):
        self.schema = parse_xfa_template(TEMPLATE_STATIC_XML)

    def test_returns_form_schema(self):
        assert isinstance(self.schema, FormSchema)

    def test_one_page(self):
        assert len(self.schema.pages) == 1

    def test_page_is_letter(self):
        page = self.schema.pages[0]
        assert page.width == pytest.approx(612.0, rel=1e-3)
        assert page.height == pytest.approx(792.0, rel=1e-3)

    def test_fields_detected(self):
        page = self.schema.pages[0]
        assert len(page.fields) > 0

    def test_field_names(self):
        names = {f.name for f in self.schema.pages[0].fields}
        assert "FirstName" in names
        assert "AcceptTerms" in names
        assert "Gender" in names
        assert "Notes" in names

    def test_text_field_type(self):
        first = next(f for f in self.schema.pages[0].fields if f.name == "FirstName")
        assert first.field_type == "text"

    def test_checkbox_field_type(self):
        cb = next(f for f in self.schema.pages[0].fields if f.name == "AcceptTerms")
        assert cb.field_type == "checkbox"

    def test_choice_field_type(self):
        g = next(f for f in self.schema.pages[0].fields if f.name == "Gender")
        assert g.field_type in ("combobox", "select")

    def test_multiline_flag(self):
        notes = next(f for f in self.schema.pages[0].fields if f.name == "Notes")
        assert notes.multiline is True

    def test_date_field_type(self):
        bd = next(f for f in self.schema.pages[0].fields if f.name == "BirthDate")
        assert bd.field_type == "date"

    def test_numeric_field_type(self):
        age = next(f for f in self.schema.pages[0].fields if f.name == "Age")
        assert age.field_type == "numeric"

    def test_signature_field_type(self):
        sig = next(f for f in self.schema.pages[0].fields if f.name == "Sign")
        assert sig.field_type == "signature"

    def test_button_field_type(self):
        btn = next(f for f in self.schema.pages[0].fields if f.name == "Submit")
        assert btn.field_type == "button"

    def test_default_value_preserved(self):
        first = next(f for f in self.schema.pages[0].fields if f.name == "FirstName")
        assert first.default_value == "John"

    def test_label_extracted(self):
        first = next(f for f in self.schema.pages[0].fields if f.name == "FirstName")
        assert "First Name" in first.label

    def test_choice_options_parsed(self):
        g = next(f for f in self.schema.pages[0].fields if f.name == "Gender")
        assert "Male" in g.options
        assert "Female" in g.options

    def test_choice_option_values_parsed(self):
        g = next(f for f in self.schema.pages[0].fields if f.name == "Gender")
        assert "M" in g.option_values

    def test_pdf_y_coordinate_in_range(self):
        # All fields should have y >= 0 (within the page)
        for f in self.schema.pages[0].fields:
            assert f.y >= 0, f"Field {f.name} has negative y: {f.y}"
            assert f.y + f.height <= self.schema.pages[0].height + 1, (
                f"Field {f.name} extends beyond page height"
            )

    def test_coordinates_are_pdf_convention(self):
        # In XFA y=1in from top ↔ pdf_y = page_h - 1in - field_h.
        # FirstName is at xfa_y=1in, h=0.25in → pdf_y = 792 - 72 - 18 = 702
        first = next(f for f in self.schema.pages[0].fields if f.name == "FirstName")
        expected_y = 792 - 72 - 18  # page_h - y - h
        assert first.y == pytest.approx(expected_y, abs=1.0)

    def test_field_dimensions_reasonable(self):
        first = next(f for f in self.schema.pages[0].fields if f.name == "FirstName")
        assert first.width == pytest.approx(144.0, rel=1e-3)   # 2in
        assert first.height == pytest.approx(18.0, rel=1e-3)   # 0.25in


class TestParseRadioTemplate:
    def setup_method(self):
        self.schema = parse_xfa_template(TEMPLATE_RADIO_XML)

    def test_radio_fields_typed(self):
        fields = self.schema.pages[0].fields
        radio_fields = [f for f in fields if f.field_type == "radio"]
        assert len(radio_fields) == 2

    def test_radio_group_name(self):
        for f in self.schema.pages[0].fields:
            if f.field_type == "radio":
                assert f.group_name == "Color"

    def test_radio_export_values(self):
        radio_fields = [f for f in self.schema.pages[0].fields if f.field_type == "radio"]
        values = {f.radio_value for f in radio_fields}
        assert "red" in values
        assert "blue" in values


class TestParseMultipageTemplate:
    def setup_method(self):
        self.schema = parse_xfa_template(TEMPLATE_MULTIPAGE_XML)

    def test_two_pages(self):
        assert len(self.schema.pages) == 2

    def test_first_page_letter(self):
        page = self.schema.pages[0]
        assert page.width == pytest.approx(612.0, rel=1e-3)

    def test_second_page_a4(self):
        page = self.schema.pages[1]
        # A4: 210mm wide ≈ 595.28 pt
        assert page.width == pytest.approx(210 * 72 / 25.4, rel=1e-3)


class TestParseEdgeCases:
    def test_empty_template(self):
        xml = b'<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/"></template>'
        schema = parse_xfa_template(xml)
        assert isinstance(schema, FormSchema)
        assert len(schema.pages) == 0

    def test_invalid_xml_raises(self):
        with pytest.raises(ValueError, match="Invalid XFA XML"):
            parse_xfa_template(b"<not valid xml>>>")

    def test_wrong_root_raises(self):
        with pytest.raises(ValueError, match="Unexpected root element"):
            parse_xfa_template(b"<foo/>")

    def test_xdp_wrapper_accepted(self):
        xdp = (
            b'<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/">'
            b'<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">'
            b"<subform/></template>"
            b"</xdp:xdp>"
        )
        schema = parse_xfa_template(xdp)
        assert isinstance(schema, FormSchema)

    def test_title_preserved(self):
        xml = b'<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/"><subform/></template>'
        schema = parse_xfa_template(xml, title="My Form")
        assert schema.title == "My Form"

    def test_field_without_ui_defaults_to_text(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="bare" x="1in" y="1in" w="2in" h="0.25in"/>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.field_type == "text"
