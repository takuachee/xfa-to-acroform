"""
Inspect XFA structure: detect, extract, and print field info.

Usage:
    python examples/inspect_xfa.py input.pdf
"""
import sys
from xfa_to_acroform import detect_xfa, extract_xfa_packets, get_template_xml, parse_xfa_template

def main():
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <input.pdf>")
        sys.exit(1)

    path = sys.argv[1]

    # Detect
    info = detect_xfa(path)
    print(f"File: {path}")
    print(f"Has XFA: {info.has_xfa}")
    if not info.has_xfa:
        print("No XFA found. This is already an AcroForm or non-form PDF.")
        sys.exit(0)

    print(f"XFA type: {info.xfa_type}")
    print(f"Packets: {', '.join(info.packet_names)}")
    print()

    # Parse
    packets = extract_xfa_packets(path)
    template_xml = get_template_xml(packets)
    if template_xml is None:
        print("Could not find template XML.")
        sys.exit(1)

    schema = parse_xfa_template(template_xml)
    print(f"Pages: {len(schema.pages)}")

    for i, page in enumerate(schema.pages):
        print(f"\n--- Page {i + 1} ({page.width:.0f}x{page.height:.0f} pt) ---")
        for field in page.fields:
            print(f"  [{field.field_type:10s}] {field.name}")
            if field.label:
                print(f"             label: {field.label!r}")
            if field.options:
                print(f"             options: {field.options[:3]}{'...' if len(field.options) > 3 else ''}")

if __name__ == "__main__":
    main()
