# Contributing to xfa-to-acroform

Thank you for your interest in contributing! This guide covers how to set up
your development environment, run tests, and submit changes.

---

## Setting up the dev environment

1. **Clone the repository**

   ```bash
   git clone https://github.com/your-org/xfa-to-acroform.git
   cd xfa-to-acroform
   ```

2. **Install in editable mode with dev dependencies**

   ```bash
   pip install -e ".[dev]"
   ```

   This installs `pytest`, `pytest-cov`, and `ruff` alongside the package
   itself, with all changes to `src/` reflected immediately without reinstalling.

---

## Running tests

```bash
# Using make
make test

# Or directly with pytest
pytest tests/ -v
```

To run tests with a coverage report:

```bash
make test-cov
# or: pytest tests/ --cov=xfa_to_acroform --cov-report=term-missing
```

The test suite is organized as follows:

```
tests/
  test_detector.py    -- XFA presence detection
  test_extractor.py   -- Packet extraction from PDFs
  test_parser.py      -- XFA XML -> FormSchema parsing
  test_builder.py     -- AcroForm PDF generation
  test_converter.py   -- End-to-end conversion pipeline
```

All tests must pass before a PR can be merged. Please add tests for any new
functionality.

---

## Linting and formatting

This project uses [ruff](https://docs.astral.sh/ruff/) for both linting and
formatting.

```bash
# Check for lint errors
make lint

# Auto-format code
make format
```

The CI pipeline runs `ruff check src/ tests/` on every push and pull request.
Fix all lint errors before submitting a PR.

---

## Adding support for a new XFA field type

Supporting a new XFA UI element requires changes in two places:

### 1. `src/xfa_to_acroform/parser.py` — `_parse_ui()`

The function `_parse_ui()` (line 291) maps an XFA `<ui>` XML element to a
field type string and a dict of extra attributes. To add a new field type:

- Add a new `elif` branch that checks for your element tag (e.g.,
  `barcode`, `imageEdit`).
- Return a `(field_type_string, extras_dict)` tuple. The `field_type_string`
  must be a short, lowercase identifier (e.g., `"barcode"`).
- Add any element-specific attributes you need to carry forward into
  `extras_dict`.

Example pattern:

```python
elif tag == "barcode":
    return "barcode", {"barcode_type": ui_el.get("type", "code128")}
```

### 2. `src/xfa_to_acroform/builder.py` — `_build_widget()`

The function `_build_widget()` (line 159) converts a `FormField` into a
pikepdf widget annotation dictionary. To render your new field type:

- Add a new `elif field.field_type == "barcode":` branch.
- Populate the PDF widget dictionary (`/FT`, `/Ff` flags, `/AP` appearance
  stream) appropriate for the AcroForm equivalent of the field.
- If the type maps to an existing AcroForm type (e.g., text, button, choice),
  set `/FT` accordingly and apply the correct `Ff` bit flags.

Refer to existing branches (e.g., `"signature"`, `"combobox"`) as templates.

After both changes, add corresponding test cases in `tests/test_parser.py` and
`tests/test_builder.py`.

---

## Submitting a pull request

1. Fork the repository and create a feature branch:

   ```bash
   git checkout -b feature/my-new-field-type
   ```

2. Make your changes, following the guidelines above.

3. Ensure tests pass and there are no lint errors:

   ```bash
   make test
   make lint
   ```

4. Commit your changes with a descriptive message and open a pull request
   against the `main` branch.

5. In the PR description, explain what XFA element(s) are supported, link to
   any relevant XFA specification references, and include before/after examples
   if applicable.

A maintainer will review your PR and may request changes before merging.
