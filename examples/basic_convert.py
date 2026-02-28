"""
Basic example: convert an XFA PDF to AcroForm.

Usage:
    python examples/basic_convert.py input.pdf output.pdf
"""
import sys
from xfa_to_acroform import convert

def main():
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <input.pdf> <output.pdf>")
        sys.exit(1)

    input_path, output_path = sys.argv[1], sys.argv[2]

    try:
        schema = convert(input_path, output_path)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    total = sum(len(p.fields) for p in schema.pages)
    print(f"Success! Converted {total} fields across {len(schema.pages)} page(s).")
    print(f"Output: {output_path}")

if __name__ == "__main__":
    main()
