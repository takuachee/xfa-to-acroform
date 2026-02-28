"""Tests for xfa_to_acroform.models data classes."""

import pytest

from xfa_to_acroform.models import FormField, FormSchema, PageInfo


# ═══════════════════════════════════════════════════════════════════════════════
# FormField tests
# ═══════════════════════════════════════════════════════════════════════════════


class TestFormFieldDefaults:
    """Verify the default attribute values of a freshly instantiated FormField."""

    def _minimal_field(self, **overrides) -> FormField:
        """Return a FormField created with only the required positional args
        (plus any overrides)."""
        kwargs = dict(
            name="test_field",
            field_type="text",
            x=0.0,
            y=0.0,
            width=72.0,
            height=18.0,
        )
        kwargs.update(overrides)
        return FormField(**kwargs)

    def test_instantiation_with_required_args_only(self):
        f = self._minimal_field()
        assert isinstance(f, FormField)

    def test_default_page_is_zero(self):
        f = self._minimal_field()
        assert f.page == 0

    def test_default_label_is_empty_string(self):
        f = self._minimal_field()
        assert f.label == ""

    def test_default_default_value_is_empty_string(self):
        f = self._minimal_field()
        assert f.default_value == ""

    def test_default_options_is_empty_list(self):
        f = self._minimal_field()
        assert f.options == []

    def test_default_option_values_is_empty_list(self):
        f = self._minimal_field()
        assert f.option_values == []

    def test_default_required_is_false(self):
        f = self._minimal_field()
        assert f.required is False

    def test_default_readonly_is_false(self):
        f = self._minimal_field()
        assert f.readonly is False

    def test_default_multiline_is_false(self):
        f = self._minimal_field()
        assert f.multiline is False

    def test_default_max_length_is_none(self):
        f = self._minimal_field()
        assert f.max_length is None

    def test_default_tooltip_is_empty_string(self):
        f = self._minimal_field()
        assert f.tooltip == ""

    def test_default_group_name_is_none(self):
        f = self._minimal_field()
        assert f.group_name is None

    def test_default_radio_value_is_empty_string(self):
        f = self._minimal_field()
        assert f.radio_value == ""

    def test_options_lists_are_independent(self):
        """Each instance should get its own list, not a shared default."""
        f1 = self._minimal_field()
        f2 = self._minimal_field(name="other")
        f1.options.append("X")
        assert f2.options == [], "Mutable defaults must not be shared between instances"

    def test_field_type_stored_correctly(self):
        for ftype in ("text", "checkbox", "radio", "combobox", "select",
                      "button", "signature", "numeric", "date", "password"):
            f = self._minimal_field(field_type=ftype)
            assert f.field_type == ftype

    def test_required_can_be_set_to_true(self):
        f = self._minimal_field(required=True)
        assert f.required is True

    def test_readonly_can_be_set_to_true(self):
        f = self._minimal_field(readonly=True)
        assert f.readonly is True

    def test_multiline_can_be_set_to_true(self):
        f = self._minimal_field(multiline=True)
        assert f.multiline is True

    def test_max_length_can_be_set(self):
        f = self._minimal_field(max_length=100)
        assert f.max_length == 100

    def test_tooltip_can_be_set(self):
        f = self._minimal_field(tooltip="Helpful hint")
        assert f.tooltip == "Helpful hint"

    def test_group_name_can_be_set(self):
        f = self._minimal_field(field_type="radio", group_name="MyGroup")
        assert f.group_name == "MyGroup"

    def test_radio_value_can_be_set(self):
        f = self._minimal_field(field_type="radio", radio_value="option_a")
        assert f.radio_value == "option_a"


# ═══════════════════════════════════════════════════════════════════════════════
# PageInfo tests
# ═══════════════════════════════════════════════════════════════════════════════


class TestPageInfoDefaults:
    """PageInfo initialises with an empty fields list."""

    def test_instantiation(self):
        p = PageInfo(width=612.0, height=792.0)
        assert isinstance(p, PageInfo)

    def test_width_stored(self):
        p = PageInfo(width=595.0, height=842.0)
        assert p.width == 595.0

    def test_height_stored(self):
        p = PageInfo(width=595.0, height=842.0)
        assert p.height == 842.0

    def test_default_fields_is_empty_list(self):
        p = PageInfo(width=612.0, height=792.0)
        assert p.fields == []

    def test_fields_list_is_independent_per_instance(self):
        p1 = PageInfo(612.0, 792.0)
        p2 = PageInfo(612.0, 792.0)
        dummy = FormField("x", "text", 0, 0, 72, 18)
        p1.fields.append(dummy)
        assert p2.fields == [], "fields list must not be shared between instances"

    def test_fields_provided_explicitly(self):
        dummy = FormField("x", "text", 0, 0, 72, 18)
        p = PageInfo(612.0, 792.0, fields=[dummy])
        assert len(p.fields) == 1
        assert p.fields[0].name == "x"


# ═══════════════════════════════════════════════════════════════════════════════
# FormSchema tests
# ═══════════════════════════════════════════════════════════════════════════════


class TestFormSchemaDefaults:
    """FormSchema initialises with empty pages list and sensible defaults."""

    def test_instantiation_no_args(self):
        s = FormSchema()
        assert isinstance(s, FormSchema)

    def test_default_pages_is_empty_list(self):
        s = FormSchema()
        assert s.pages == []

    def test_default_title_is_empty_string(self):
        s = FormSchema()
        assert s.title == ""

    def test_default_xfa_type_is_static(self):
        s = FormSchema()
        assert s.xfa_type == "static"

    def test_default_source_metadata_is_empty_dict(self):
        s = FormSchema()
        assert s.source_metadata == {}

    def test_pages_list_is_independent_per_instance(self):
        s1 = FormSchema()
        s2 = FormSchema()
        s1.pages.append(PageInfo(612, 792))
        assert s2.pages == [], "pages list must not be shared between instances"

    def test_title_can_be_set(self):
        s = FormSchema(title="My Form")
        assert s.title == "My Form"

    def test_xfa_type_can_be_set(self):
        s = FormSchema(xfa_type="dynamic")
        assert s.xfa_type == "dynamic"

    def test_source_metadata_can_be_set(self):
        meta = {"input_path": "/some/path.pdf"}
        s = FormSchema(source_metadata=meta)
        assert s.source_metadata["input_path"] == "/some/path.pdf"

    def test_source_metadata_is_independent_per_instance(self):
        s1 = FormSchema()
        s2 = FormSchema()
        s1.source_metadata["key"] = "value"
        assert "key" not in s2.source_metadata

    def test_pages_appended(self):
        s = FormSchema()
        s.pages.append(PageInfo(612, 792))
        s.pages.append(PageInfo(595, 842))
        assert len(s.pages) == 2
