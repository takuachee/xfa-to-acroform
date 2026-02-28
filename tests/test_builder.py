"""Tests for xfa_to_acroform.builder."""

import io

import pikepdf
import pytest

from xfa_to_acroform.builder import build_acroform_pdf
from xfa_to_acroform.models import FormField, FormSchema, PageInfo


# ── Helpers ───────────────────────────────────────────────────────────────────


def _make_schema(*fields: FormField, width=612.0, height=792.0) -> FormSchema:
    schema = FormSchema(title="Test Form")
    schema.pages.append(PageInfo(width=width, height=height, fields=list(fields)))
    return schema


def _field(**kwargs) -> FormField:
    defaults = dict(
        name="f1",
        field_type="text",
        x=72.0,
        y=648.0,
        width=144.0,
        height=18.0,
        page=0,
    )
    defaults.update(kwargs)
    return FormField(**defaults)


def _pdf_from_schema(schema: FormSchema, tmp_path) -> pikepdf.Pdf:
    out = str(tmp_path / "out.pdf")
    build_acroform_pdf(schema, out)
    return pikepdf.open(out)


# ── Tests ──────────────────────────────────────────────────────────────────────


class TestBuildBasicPdf:
    def test_creates_file(self, tmp_path):
        schema = _make_schema(_field())
        out = str(tmp_path / "out.pdf")
        build_acroform_pdf(schema, out)
        import os
        assert os.path.exists(out)
        assert os.path.getsize(out) > 0

    def test_output_is_valid_pdf(self, tmp_path):
        schema = _make_schema(_field())
        with _pdf_from_schema(schema, tmp_path) as pdf:
            assert len(pdf.pages) == 1

    def test_page_count_matches_schema(self, tmp_path):
        schema = FormSchema(title="Two Pages")
        schema.pages.append(PageInfo(612, 792, [_field()]))
        schema.pages.append(PageInfo(595, 842, [_field(name="p2f1", y=700)]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            assert len(pdf.pages) == 2

    def test_page_size_matches(self, tmp_path):
        schema = _make_schema(_field(), width=612.0, height=792.0)
        with _pdf_from_schema(schema, tmp_path) as pdf:
            mb = pdf.pages[0].MediaBox
            assert float(mb[2]) == pytest.approx(612.0)
            assert float(mb[3]) == pytest.approx(792.0)

    def test_acroform_present(self, tmp_path):
        schema = _make_schema(_field())
        with _pdf_from_schema(schema, tmp_path) as pdf:
            assert "/AcroForm" in pdf.Root

    def test_acroform_has_fields(self, tmp_path):
        schema = _make_schema(_field(name="a"), _field(name="b", y=620))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            fields = list(pdf.Root.AcroForm.Fields)
            assert len(fields) == 2

    def test_need_appearances_set(self, tmp_path):
        schema = _make_schema(_field())
        with _pdf_from_schema(schema, tmp_path) as pdf:
            na = pdf.Root.AcroForm.get("/NeedAppearances")
            assert bool(na) is True

    def test_empty_schema_produces_valid_pdf(self, tmp_path):
        schema = FormSchema(title="Empty")
        schema.pages.append(PageInfo(612, 792))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            assert len(pdf.pages) == 1

    def test_page_annotations_present(self, tmp_path):
        schema = _make_schema(_field())
        with _pdf_from_schema(schema, tmp_path) as pdf:
            annots = pdf.pages[0].get("/Annots", [])
            assert len(list(annots)) >= 1


class TestTextFields:
    def test_text_field_ft(self, tmp_path):
        schema = _make_schema(_field(name="txt", field_type="text"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Tx"

    def test_text_field_name(self, tmp_path):
        schema = _make_schema(_field(name="MyField"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/T"]) == "MyField"

    def test_default_value_set(self, tmp_path):
        schema = _make_schema(_field(default_value="hello"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f.get("/V", "")) == "hello"

    def test_max_len_set(self, tmp_path):
        schema = _make_schema(_field(max_length=50))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert int(f["/MaxLen"]) == 50

    def test_multiline_flag(self, tmp_path):
        schema = _make_schema(_field(multiline=True))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            ff_val = int(f["/Ff"])
            assert ff_val & (1 << 12)

    def test_has_appearance_stream(self, tmp_path):
        schema = _make_schema(_field())
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert "/AP" in f

    def test_numeric_mapped_to_tx(self, tmp_path):
        schema = _make_schema(_field(field_type="numeric"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Tx"

    def test_date_mapped_to_tx(self, tmp_path):
        schema = _make_schema(_field(field_type="date"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Tx"


class TestCheckboxFields:
    def test_checkbox_ft_btn(self, tmp_path):
        schema = _make_schema(_field(field_type="checkbox"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Btn"

    def test_checkbox_not_radio_flag(self, tmp_path):
        schema = _make_schema(_field(field_type="checkbox"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            ff_val = int(f["/Ff"])
            # Radio bit (15) and Pushbutton bit (16) must NOT be set.
            assert not (ff_val & (1 << 15))
            assert not (ff_val & (1 << 16))

    def test_checkbox_has_on_off_appearances(self, tmp_path):
        schema = _make_schema(_field(field_type="checkbox"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            ap = f["/AP"]["/N"]
            assert "/Off" in ap
            assert "/Yes" in ap

    def test_checkbox_default_unchecked(self, tmp_path):
        schema = _make_schema(_field(field_type="checkbox", default_value=""))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/V"]) == "/Off"

    def test_checkbox_default_checked(self, tmp_path):
        schema = _make_schema(_field(field_type="checkbox", default_value="1"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/V"]) == "/Yes"


class TestChoiceFields:
    def test_combobox_ft_ch(self, tmp_path):
        schema = _make_schema(_field(field_type="combobox",
                                     options=["A", "B"], option_values=["a", "b"]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Ch"

    def test_combobox_flag_set(self, tmp_path):
        schema = _make_schema(_field(field_type="combobox", options=["X"]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert int(f["/Ff"]) & (1 << 17)

    def test_listbox_combo_flag_not_set(self, tmp_path):
        schema = _make_schema(_field(field_type="select", options=["X"]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert not (int(f["/Ff"]) & (1 << 17))

    def test_opt_array_populated(self, tmp_path):
        schema = _make_schema(_field(field_type="combobox",
                                     options=["Alpha", "Beta"]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            opt = list(f["/Opt"])
            assert len(opt) == 2


class TestRadioGroups:
    def _radio_schema(self) -> FormSchema:
        schema = FormSchema(title="Radio Test")
        page = PageInfo(612, 792)
        page.fields = [
            FormField(name="opt1", field_type="radio", x=72, y=720,
                      width=14, height=14, group_name="Color", radio_value="red"),
            FormField(name="opt2", field_type="radio", x=72, y=700,
                      width=14, height=14, group_name="Color", radio_value="blue"),
        ]
        schema.pages.append(page)
        return schema

    def test_one_top_level_field_for_group(self, tmp_path):
        with _pdf_from_schema(self._radio_schema(), tmp_path) as pdf:
            fields = list(pdf.Root.AcroForm.Fields)
            # Radio group contributes 1 parent field.
            assert len(fields) == 1

    def test_parent_has_radio_flag(self, tmp_path):
        with _pdf_from_schema(self._radio_schema(), tmp_path) as pdf:
            parent = list(pdf.Root.AcroForm.Fields)[0]
            ff = int(parent["/Ff"])
            assert ff & (1 << 15)

    def test_parent_has_kids(self, tmp_path):
        with _pdf_from_schema(self._radio_schema(), tmp_path) as pdf:
            parent = list(pdf.Root.AcroForm.Fields)[0]
            kids = list(parent["/Kids"])
            assert len(kids) == 2

    def test_parent_group_name(self, tmp_path):
        with _pdf_from_schema(self._radio_schema(), tmp_path) as pdf:
            parent = list(pdf.Root.AcroForm.Fields)[0]
            assert str(parent["/T"]) == "Color"

    def test_two_radio_groups_give_two_parents(self, tmp_path):
        schema = FormSchema(title="Two Groups")
        page = PageInfo(612, 792)
        page.fields = [
            FormField("r1", "radio", 72, 720, 14, 14, group_name="G1", radio_value="a"),
            FormField("r2", "radio", 72, 700, 14, 14, group_name="G2", radio_value="x"),
        ]
        schema.pages.append(page)
        with _pdf_from_schema(schema, tmp_path) as pdf:
            assert len(list(pdf.Root.AcroForm.Fields)) == 2


class TestSignatureAndButton:
    def test_signature_ft_sig(self, tmp_path):
        schema = _make_schema(_field(field_type="signature"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Sig"

    def test_button_ft_btn_with_pushbutton_flag(self, tmp_path):
        schema = _make_schema(_field(field_type="button", label="Click Me"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Btn"
            assert int(f["/Ff"]) & (1 << 16)


# ── Additional builder tests ───────────────────────────────────────────────────


class TestReadonlyFlag:
    """readonly=True must set the ReadOnly bit (bit 1) in /Ff."""

    def test_readonly_sets_bit_in_text_field(self, tmp_path):
        schema = _make_schema(_field(readonly=True))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            ff_val = int(f["/Ff"])
            assert ff_val & 1, "ReadOnly bit (1) should be set"

    def test_not_readonly_does_not_set_bit(self, tmp_path):
        schema = _make_schema(_field(readonly=False))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            ff_val = int(f["/Ff"])
            assert not (ff_val & 1), "ReadOnly bit (1) should NOT be set"

    def test_readonly_checkbox(self, tmp_path):
        schema = _make_schema(_field(field_type="checkbox", readonly=True))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            ff_val = int(f["/Ff"])
            assert ff_val & 1


class TestTooltipOnWidget:
    """tooltip is set as /TU on the widget annotation."""

    def test_tooltip_set_as_tu(self, tmp_path):
        schema = _make_schema(_field(tooltip="Enter your name"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/TU"]) == "Enter your name"

    def test_label_used_as_tu_when_no_tooltip(self, tmp_path):
        schema = _make_schema(_field(tooltip="", label="Full Name"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/TU"]) == "Full Name"

    def test_tooltip_takes_precedence_over_label(self, tmp_path):
        schema = _make_schema(_field(tooltip="My tip", label="My Label"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/TU"]) == "My tip"

    def test_tu_on_checkbox(self, tmp_path):
        schema = _make_schema(_field(field_type="checkbox", tooltip="Check this"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/TU"]) == "Check this"


class TestPasswordFieldBuilder:
    """Password fields should use /FT /Tx and have the Password bit set."""

    def test_password_ft_is_tx(self, tmp_path):
        schema = _make_schema(_field(field_type="password"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Tx"

    def test_password_ff_has_password_bit(self, tmp_path):
        schema = _make_schema(_field(field_type="password"))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            ff_val = int(f["/Ff"])
            # Password bit is bit 14 (1-indexed) = 1 << 13
            assert ff_val & (1 << 13), "Password bit (1<<13) should be set"


class TestEmptyOptionsCombobox:
    """An empty options list on a combobox produces no /Opt key."""

    def test_no_opt_when_options_empty(self, tmp_path):
        schema = _make_schema(_field(field_type="combobox", options=[], option_values=[]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert "/Opt" not in f

    def test_ft_still_ch_with_empty_options(self, tmp_path):
        schema = _make_schema(_field(field_type="combobox", options=[]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            assert str(f["/FT"]) == "/Ch"


class TestZeroFieldPage:
    """A page with no fields at all should still produce a valid PDF page."""

    def test_zero_field_page_is_valid(self, tmp_path):
        schema = FormSchema(title="Empty Page Form")
        schema.pages.append(PageInfo(612, 792, fields=[]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            assert len(pdf.pages) == 1

    def test_zero_field_page_has_no_annots(self, tmp_path):
        schema = FormSchema(title="Empty Page Form")
        schema.pages.append(PageInfo(612, 792, fields=[]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            annots = pdf.pages[0].get("/Annots", [])
            assert len(list(annots)) == 0

    def test_zero_field_page_acroform_fields_empty(self, tmp_path):
        schema = FormSchema(title="Empty Page Form")
        schema.pages.append(PageInfo(612, 792, fields=[]))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            acroform_fields = list(pdf.Root.AcroForm.Fields)
            assert len(acroform_fields) == 0


class TestFieldRectCoordinates:
    """Verify that the field /Rect matches the schema's x, y, w, h values."""

    def test_rect_x_matches(self, tmp_path):
        schema = _make_schema(_field(x=100.0, y=200.0, width=150.0, height=20.0))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            rect = list(f["/Rect"])
            assert float(rect[0]) == pytest.approx(100.0, abs=0.5)

    def test_rect_y_matches(self, tmp_path):
        schema = _make_schema(_field(x=100.0, y=200.0, width=150.0, height=20.0))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            rect = list(f["/Rect"])
            assert float(rect[1]) == pytest.approx(200.0, abs=0.5)

    def test_rect_x2_matches_x_plus_width(self, tmp_path):
        schema = _make_schema(_field(x=100.0, y=200.0, width=150.0, height=20.0))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            rect = list(f["/Rect"])
            assert float(rect[2]) == pytest.approx(250.0, abs=0.5)  # x + width

    def test_rect_y2_matches_y_plus_height(self, tmp_path):
        schema = _make_schema(_field(x=100.0, y=200.0, width=150.0, height=20.0))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            rect = list(f["/Rect"])
            assert float(rect[3]) == pytest.approx(220.0, abs=0.5)  # y + height

    def test_rect_for_checkbox(self, tmp_path):
        schema = _make_schema(_field(field_type="checkbox", x=50.0, y=700.0,
                                     width=14.0, height=14.0))
        with _pdf_from_schema(schema, tmp_path) as pdf:
            f = list(pdf.Root.AcroForm.Fields)[0]
            rect = list(f["/Rect"])
            assert float(rect[0]) == pytest.approx(50.0, abs=0.5)
            assert float(rect[1]) == pytest.approx(700.0, abs=0.5)
