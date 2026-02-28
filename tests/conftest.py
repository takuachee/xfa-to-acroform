"""Shared pytest fixtures and helpers for xfa-to-acroform tests."""

import io
import textwrap

import pikepdf
import pytest


# ── Minimal XFA template strings ─────────────────────────────────────────────

TEMPLATE_STATIC_XML = textwrap.dedent("""\
    <?xml version="1.0" encoding="UTF-8"?>
    <template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
      <subform name="form1" layout="tb" w="8.5in" h="11in">
        <pageSet>
          <pageArea name="Page1">
            <medium stock="letter"/>
          </pageArea>
        </pageSet>
        <subform name="page1" layout="position" x="0" y="0" w="8.5in" h="11in">
          <field name="FirstName" x="1in" y="1in" w="2in" h="0.25in">
            <ui><textEdit/></ui>
            <caption placement="left">
              <value><text>First Name</text></value>
            </caption>
            <value><text>John</text></value>
          </field>
          <field name="AcceptTerms" x="1in" y="1.5in" w="0.2in" h="0.2in">
            <ui><checkButton/></ui>
            <caption placement="right">
              <value><text>Accept Terms</text></value>
            </caption>
          </field>
          <field name="Gender" x="1in" y="2in" w="2in" h="0.25in">
            <ui><choiceList/></ui>
            <items>
              <text>Male</text>
              <text>Female</text>
              <text>Other</text>
            </items>
            <items save="1">
              <text>M</text>
              <text>F</text>
              <text>O</text>
            </items>
          </field>
          <field name="Notes" x="1in" y="2.5in" w="4in" h="1in">
            <ui><textEdit multiLine="1"/></ui>
          </field>
          <field name="BirthDate" x="1in" y="3.5in" w="2in" h="0.25in">
            <ui><dateTimeEdit/></ui>
          </field>
          <field name="Age" x="3.5in" y="3.5in" w="1in" h="0.25in">
            <ui><numericEdit/></ui>
          </field>
          <field name="Sign" x="1in" y="4in" w="3in" h="0.75in">
            <ui><signature/></ui>
          </field>
          <field name="Submit" x="5in" y="4in" w="1in" h="0.25in">
            <ui><button/></ui>
            <caption><value><text>Submit</text></value></caption>
          </field>
        </subform>
      </subform>
    </template>
""").encode("utf-8")

TEMPLATE_RADIO_XML = textwrap.dedent("""\
    <?xml version="1.0" encoding="UTF-8"?>
    <template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
      <subform name="form1" layout="tb" w="8.5in" h="11in">
        <pageSet>
          <pageArea name="Page1">
            <medium stock="letter"/>
          </pageArea>
        </pageSet>
        <subform name="page1" layout="position" x="0" y="0" w="8.5in" h="11in">
          <exclGroup name="Color" x="1in" y="1in">
            <field name="Red" x="0" y="0" w="0.2in" h="0.2in">
              <ui><checkButton shape="round"/></ui>
              <items save="1"><text>red</text></items>
            </field>
            <field name="Blue" x="0" y="0.3in" w="0.2in" h="0.2in">
              <ui><checkButton shape="round"/></ui>
              <items save="1"><text>blue</text></items>
            </field>
          </exclGroup>
        </subform>
      </subform>
    </template>
""").encode("utf-8")

TEMPLATE_MULTIPAGE_XML = textwrap.dedent("""\
    <?xml version="1.0" encoding="UTF-8"?>
    <template xmlns="http://www.xfa.org/schema/xfa-template/3.3/">
      <subform name="form1" layout="tb">
        <pageSet>
          <pageArea name="Page1">
            <medium stock="letter"/>
          </pageArea>
          <pageArea name="Page2">
            <medium stock="A4"/>
          </pageArea>
        </pageSet>
        <subform name="page1" layout="position" x="0" y="0" w="8.5in" h="11in">
          <field name="Field1" x="1in" y="1in" w="2in" h="0.25in">
            <ui><textEdit/></ui>
          </field>
        </subform>
      </subform>
    </template>
""").encode("utf-8")


# ── PDF builder helpers ───────────────────────────────────────────────────────

def _make_xfa_stream_array(pdf: pikepdf.Pdf, template_xml: bytes) -> pikepdf.Array:
    """Build an XFA array with a template stream and minimal preamble/postamble."""
    preamble = pdf.make_indirect(pikepdf.Stream(pdf, b"<xfa:preamble/>"))
    template_stream = pdf.make_indirect(pikepdf.Stream(pdf, template_xml))
    postamble = pdf.make_indirect(pikepdf.Stream(pdf, b"<xfa:postamble/>"))

    return pikepdf.Array([
        pikepdf.String("preamble"), preamble,
        pikepdf.String("template"), template_stream,
        pikepdf.String("postamble"), postamble,
    ])


def make_xfa_pdf_bytes(template_xml: bytes = TEMPLATE_STATIC_XML) -> bytes:
    """Create a minimal PDF in memory that contains an XFA form."""
    pdf = pikepdf.Pdf.new()

    # Add a blank page so the PDF is valid.
    page = pikepdf.Dictionary(
        Type=pikepdf.Name.Page,
        MediaBox=pikepdf.Array([0, 0, 612, 792]),
        Resources=pikepdf.Dictionary(),
    )
    pdf.pages.append(pikepdf.Page(pdf.make_indirect(page)))

    # Attach XFA via AcroForm.
    xfa_array = _make_xfa_stream_array(pdf, template_xml)
    pdf.Root["/AcroForm"] = pdf.make_indirect(
        pikepdf.Dictionary(
            Fields=pikepdf.Array([]),
            XFA=xfa_array,
        )
    )

    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def make_plain_acroform_pdf_bytes() -> bytes:
    """Create a PDF with an AcroForm but NO XFA."""
    pdf = pikepdf.Pdf.new()
    page = pikepdf.Dictionary(
        Type=pikepdf.Name.Page,
        MediaBox=pikepdf.Array([0, 0, 612, 792]),
        Resources=pikepdf.Dictionary(),
    )
    pdf.pages.append(pikepdf.Page(pdf.make_indirect(page)))
    pdf.Root["/AcroForm"] = pdf.make_indirect(
        pikepdf.Dictionary(Fields=pikepdf.Array([]))
    )
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def make_plain_pdf_bytes() -> bytes:
    """Create a minimal PDF with no AcroForm at all."""
    pdf = pikepdf.Pdf.new()
    page = pikepdf.Dictionary(
        Type=pikepdf.Name.Page,
        MediaBox=pikepdf.Array([0, 0, 612, 792]),
        Resources=pikepdf.Dictionary(),
    )
    pdf.pages.append(pikepdf.Page(pdf.make_indirect(page)))
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


# ── Pytest fixtures ───────────────────────────────────────────────────────────


@pytest.fixture
def xfa_pdf_bytes() -> bytes:
    return make_xfa_pdf_bytes()


@pytest.fixture
def xfa_pdf_file(tmp_path, xfa_pdf_bytes) -> str:
    p = tmp_path / "sample.pdf"
    p.write_bytes(xfa_pdf_bytes)
    return str(p)


@pytest.fixture
def plain_pdf_bytes() -> bytes:
    return make_plain_pdf_bytes()


@pytest.fixture
def plain_acroform_bytes() -> bytes:
    return make_plain_acroform_pdf_bytes()
