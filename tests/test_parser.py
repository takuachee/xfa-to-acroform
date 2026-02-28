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


# ── Additional parser edge-case tests ─────────────────────────────────────────


class TestDeeplyNestedSubforms:
    """Field inside subform inside subform inside root subform."""

    def test_field_found_in_triple_nested_subform(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform name="outer" layout="position" x="0" y="0" w="8.5in" h="11in">
              <subform name="middle" layout="position" x="0.5in" y="0.5in">
                <subform name="inner" layout="position" x="0.25in" y="0.25in">
                  <field name="DeepField" x="0" y="0" w="2in" h="0.25in">
                    <ui><textEdit/></ui>
                  </field>
                </subform>
              </subform>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        assert len(schema.pages) == 1
        names = [f.name for f in schema.pages[0].fields]
        assert "DeepField" in names

    def test_nested_field_coordinates_accumulate_offsets(self):
        # outer x=0.5in, middle x=0.25in, field x=0.25in
        # total xfa_x = 0.5in + 0.25in + 0.25in = 1in = 72pt
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform name="outer" layout="position" x="0" y="0" w="8.5in" h="11in">
              <subform name="middle" layout="position" x="0.5in" y="0in">
                <subform name="inner" layout="position" x="0.25in" y="0in">
                  <field name="DeepField" x="0.25in" y="0in" w="2in" h="0.25in">
                    <ui><textEdit/></ui>
                  </field>
                </subform>
              </subform>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.x == pytest.approx(72.0, rel=1e-3)  # 1in = 72pt


class TestBareNumberCoordinates:
    """Fields with x/y as bare numbers (no unit suffix) should be treated as points."""

    def test_bare_x_treated_as_points(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="BareField" x="36" y="72" w="144" h="18">
                <ui><textEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        # x=36pt stays as 36pt (half an inch)
        assert f.x == pytest.approx(36.0, abs=1.0)

    def test_bare_w_treated_as_points(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="BareField" x="0" y="0" w="200" h="20">
                <ui><textEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.width == pytest.approx(200.0, abs=1.0)
        assert f.height == pytest.approx(20.0, abs=1.0)


class TestMissingWidthHeight:
    """<field> with no w/h attributes should use default dimensions."""

    def test_missing_w_uses_default(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="NoSize" x="1in" y="1in">
                <ui><textEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        # Parser defaults: w=72pt (1in), h=18pt (0.25in)
        assert f.width > 0
        assert f.height > 0

    def test_missing_h_uses_default(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="NoHeight" x="1in" y="1in" w="2in">
                <ui><textEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.height > 0


class TestZeroWidthHeight:
    """<field> with w/h of "0" should not crash and should use safe defaults."""

    def test_zero_width_does_not_crash(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="ZeroSize" x="1in" y="1in" w="0" h="0">
                <ui><textEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        # Should parse without raising
        assert len(schema.pages[0].fields) == 1

    def test_zero_width_field_has_positive_dims(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="ZeroSize" x="1in" y="1in" w="0" h="0">
                <ui><textEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        # Parser uses `or 72.0` / `or 18.0` so 0 → default
        assert f.width > 0
        assert f.height > 0


class TestLegalPageSize:
    """<medium stock="legal"> should give height 14in = 1008pt."""

    def test_legal_page_height(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="14in">
            <pageSet>
              <pageArea name="Page1">
                <medium stock="legal"/>
              </pageArea>
            </pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="14in">
              <field name="f1" x="1in" y="1in" w="2in" h="0.25in">
                <ui><textEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        assert len(schema.pages) == 1
        assert schema.pages[0].height == pytest.approx(14.0 * 72, rel=1e-3)

    def test_legal_page_width(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb">
            <pageSet>
              <pageArea name="Page1">
                <medium stock="legal"/>
              </pageArea>
            </pageSet>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        assert schema.pages[0].width == pytest.approx(8.5 * 72, rel=1e-3)


class TestPageAreaExplicitDimensions:
    """<pageArea> with explicit w/h attributes (no <medium>) should use those."""

    def test_explicit_page_area_width_height(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb">
            <pageSet>
              <pageArea name="Page1" w="7in" h="9in">
              </pageArea>
            </pageSet>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        assert len(schema.pages) == 1
        assert schema.pages[0].width == pytest.approx(7.0 * 72, rel=1e-3)
        assert schema.pages[0].height == pytest.approx(9.0 * 72, rel=1e-3)


class TestRequiredAndReadonly:
    """Test that required/readonly flags are extracted correctly."""

    def _make_xml(self, field_attrs="", validate_attrs="", extra_elements=""):
        template = f"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="F1" x="1in" y="1in" w="2in" h="0.25in" {field_attrs}>
                <ui><textEdit/></ui>
                {extra_elements}
              </field>
            </subform>
          </subform>
        </template>"""
        return template.encode("utf-8")

    def test_required_when_nulltest_error(self):
        xml = self._make_xml(
            extra_elements='<validate nullTest="error"/>'
        )
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.required is True

    def test_required_when_nulltest_warning(self):
        xml = self._make_xml(
            extra_elements='<validate nullTest="warning"/>'
        )
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.required is True

    def test_not_required_when_nulltest_disabled(self):
        xml = self._make_xml(
            extra_elements='<validate nullTest="disabled"/>'
        )
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.required is False

    def test_not_required_by_default(self):
        xml = self._make_xml()
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.required is False

    def test_readonly_when_access_readOnly(self):
        xml = self._make_xml(field_attrs='access="readOnly"')
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.readonly is True

    def test_not_readonly_by_default(self):
        xml = self._make_xml()
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.readonly is False


class TestTooltipExtraction:
    """Test that tooltip is extracted from <assist><toolTip>."""

    def test_tooltip_extracted(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="TipField" x="1in" y="1in" w="2in" h="0.25in">
                <ui><textEdit/></ui>
                <assist>
                  <toolTip>Enter your full name here.</toolTip>
                </assist>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.tooltip == "Enter your full name here."

    def test_tooltip_empty_when_absent(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="NoTip" x="1in" y="1in" w="2in" h="0.25in">
                <ui><textEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.tooltip == ""

    def test_tooltip_whitespace_stripped(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="TipField" x="1in" y="1in" w="2in" h="0.25in">
                <ui><textEdit/></ui>
                <assist>
                  <toolTip>  Spaced tip  </toolTip>
                </assist>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.tooltip == "Spaced tip"


class TestPasswordFieldType:
    """Test that <passwordEdit> maps to field_type='password'."""

    def test_password_field_type(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="Pwd" x="1in" y="1in" w="2in" h="0.25in">
                <ui><passwordEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.field_type == "password"

    def test_password_field_name(self):
        xml = b"""<template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
          <subform name="form1" layout="tb" w="8.5in" h="11in">
            <pageSet><pageArea><medium stock="letter"/></pageArea></pageSet>
            <subform layout="position" x="0" y="0" w="8.5in" h="11in">
              <field name="SecretPass" x="1in" y="1in" w="2in" h="0.25in">
                <ui><passwordEdit/></ui>
              </field>
            </subform>
          </subform>
        </template>"""
        schema = parse_xfa_template(xml)
        f = schema.pages[0].fields[0]
        assert f.name == "SecretPass"
