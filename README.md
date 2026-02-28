# xfa-to-acroform

Convert legacy **XFA**-based PDF forms into standard **AcroForm** PDFs that
work in any modern browser or PDF viewer — no Adobe Reader required.

---

## Why this exists

Many government and enterprise PDFs — including forms from agencies like
**Texas Health and Human Services** — embed their form definitions using
**XML Forms Architecture (XFA)**.  XFA is a proprietary Adobe technology that:

* Is **not supported** by Chrome, Firefox, Safari, or most non-Adobe PDF viewers.
* Requires a licensed copy of Adobe Acrobat/Reader to fill out or process.
* Blocks automation, accessibility pipelines, and web-based workflows.

There is no robust open-source tool to migrate these forms.  This project fills
that gap.

---

## Features

| Feature | Status |
|---|---|
| Detect XFA (static / dynamic) | ✅ |
| Extract raw XFA XML packets | ✅ |
| Parse `<template>` into typed field schema | ✅ |
| Map XFA field types → AcroForm equivalents | ✅ |
| Preserve field names, positions, defaults | ✅ |
| Preserve dropdown / radio options | ✅ |
| Generate appearance streams (borders, checkmarks, circles) | ✅ |
| Multi-page forms | ✅ |
| CLI (`convert`, `detect`, `extract`) | ✅ |
| Python library API | ✅ |

### Supported XFA field types

| XFA UI element | AcroForm type |
|---|---|
| `<textEdit>` | Text field (`/Tx`) |
| `<textEdit multiLine="1">` | Multiline text (`/Tx` + Multiline flag) |
| `<checkButton>` | Checkbox (`/Btn`) |
| `<exclGroup>` | Radio group (`/Btn` + Radio flag) |
| `<choiceList>` | Combobox or Listbox (`/Ch`) |
| `<dateTimeEdit>` | Date text field (`/Tx`) |
| `<numericEdit>` | Numeric text field (`/Tx`) |
| `<passwordEdit>` | Password field (`/Tx` + Password flag) |
| `<signature>` | Signature field (`/Sig`) |
| `<button>` | Push button (`/Btn` + Pushbutton flag) |

---

## Installation

```bash
pip install xfa-to-acroform
```

Or from source:

```bash
git clone https://github.com/your-org/xfa-to-acroform.git
cd xfa-to-acroform
pip install -e .
```

**Requires Python 3.9+** and depends only on [`pikepdf`](https://pikepdf.readthedocs.io/).

---

## CLI usage

### Convert an XFA PDF to AcroForm

```bash
xfa-to-acroform convert input.pdf output.pdf
xfa-to-acroform convert input.pdf output.pdf --title "My Form"
```

Example output:

```
Converted 'input.pdf' → 'output.pdf'
  XFA type : static
  Pages    : 3
  Fields   : 47
```

### Detect whether a PDF contains XFA

```bash
xfa-to-acroform detect form.pdf
xfa-to-acroform detect form.pdf --json
```

Exits with code `0` if XFA is present, `1` if not.

### Dump raw XFA XML packets

```bash
xfa-to-acroform extract form.pdf --output-dir ./xfa_packets/
```

Writes one `.xml` file per packet (e.g. `template.xml`, `datasets.xml`, …).

---

## Python API

### One-line conversion

```python
from xfa_to_acroform import convert

schema = convert("input.pdf", "output.pdf")
print(f"Converted {sum(len(p.fields) for p in schema.pages)} fields "
      f"across {len(schema.pages)} pages")
```

### Step-by-step pipeline

```python
from xfa_to_acroform import (
    detect_xfa,
    extract_xfa_packets,
    get_template_xml,
    parse_xfa_template,
)
from xfa_to_acroform.builder import build_acroform_pdf

# 1. Detect
info = detect_xfa("form.pdf")
print(info.has_xfa, info.xfa_type, info.packet_names)

# 2. Extract
packets = extract_xfa_packets("form.pdf")
template_xml = get_template_xml(packets)   # bytes

# 3. Parse → intermediate schema
schema = parse_xfa_template(template_xml, title="My Form")
for page in schema.pages:
    for field in page.fields:
        print(field.name, field.field_type, field.x, field.y)

# 4. Build AcroForm PDF
build_acroform_pdf(schema, "output.pdf")
```

### Data models

```python
@dataclass
class FormField:
    name: str
    field_type: str        # 'text' | 'checkbox' | 'radio' | 'combobox' | ...
    x: float               # PDF points, bottom-left origin
    y: float
    width: float
    height: float
    page: int              # 0-indexed
    label: str
    default_value: str
    options: list[str]     # display labels for choice / radio fields
    option_values: list[str]
    required: bool
    readonly: bool
    multiline: bool
    max_length: int | None
    tooltip: str
    group_name: str | None  # radio group name
    radio_value: str        # export value for radio option

@dataclass
class PageInfo:
    width: float            # PDF points
    height: float
    fields: list[FormField]

@dataclass
class FormSchema:
    pages: list[PageInfo]
    title: str
    xfa_type: str           # 'static' | 'dynamic' | 'unknown'
    source_metadata: dict
```

---

## How it works

```
XFA PDF
  │
  ├─ detect_xfa()       Check /AcroForm/XFA in PDF catalog
  │
  ├─ extract_xfa_packets()
  │     Reads /XFA stream array (name/stream pairs) or
  │     a single monolithic XDP stream
  │
  ├─ parse_xfa_template()
  │     Walks the <template> XML tree:
  │       • <pageSet>/<pageArea>/<medium> → page dimensions
  │       • <subform layout="position">  → accumulates x/y offsets
  │       • <field>/<ui>                 → field type detection
  │       • <exclGroup>                  → radio button groups
  │       • Coordinate conversion: XFA (top-left, y↓) → PDF (bottom-left, y↑)
  │
  └─ build_acroform_pdf()
        Creates a new PDF with:
          • Blank pages at correct dimensions
          • /AcroForm dictionary with /DA, /DR, NeedAppearances
          • Widget annotations (/Subtype /Widget) per field
          • Appearance streams (/AP) for each widget
          • Radio groups: parent /Btn field + kid widget annotations
```

### Coordinate system conversion

XFA uses a **top-left origin** with **y increasing downward**, while PDF uses a
**bottom-left origin** with **y increasing upward**.  The conversion is:

```
pdf_y = page_height - xfa_y - field_height
```

XFA measurements (`in`, `mm`, `cm`, `pt`, `px`) are all converted to PDF points
(1 inch = 72 pt).

---

## Limitations

* **Dynamic XFA** (reflowable, scripted forms) is partially supported: field
  definitions are extracted but positional data may be absent or approximate.
  Static XFA is fully supported.
* **JavaScript actions** (validation scripts, calculate events) are not
  preserved — these require a scripting engine beyond the PDF spec.
* **XFA datasets** (pre-filled values from `<datasets>`) are not merged into
  field default values in this version.
* **Complex visual styling** (gradients, custom fonts, XFA borders) is not
  replicated; the output uses simple borders and standard PDF fonts.

---

## Development

```bash
pip install -e ".[dev]"
pytest
```

```
tests/
  test_detector.py    — XFA presence detection
  test_extractor.py   — Packet extraction from PDFs
  test_parser.py      — XFA XML → FormSchema (114 assertions)
  test_builder.py     — AcroForm PDF generation
  test_converter.py   — End-to-end pipeline
```

---

## License

MIT — see [LICENSE](LICENSE).
