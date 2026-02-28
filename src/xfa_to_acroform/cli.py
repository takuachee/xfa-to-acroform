"""Command-line interface for xfa-to-acroform."""

import argparse
import json
import sys

from . import __version__
from .converter import convert
from .detector import detect_xfa
from .extractor import extract_xfa_packets


def _cmd_convert(args: argparse.Namespace) -> int:
    try:
        schema = convert(args.input, args.output, title=args.title)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    total_fields = sum(len(p.fields) for p in schema.pages)
    print(
        f"Converted '{args.input}' → '{args.output}'\n"
        f"  XFA type : {schema.xfa_type}\n"
        f"  Pages    : {len(schema.pages)}\n"
        f"  Fields   : {total_fields}"
    )
    return 0


def _cmd_detect(args: argparse.Namespace) -> int:
    try:
        info = detect_xfa(args.input)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        out = {
            "has_xfa": info.has_xfa,
            "xfa_type": info.xfa_type,
            "packet_names": info.packet_names,
        }
        print(json.dumps(out, indent=2))
    else:
        print(f"File    : {args.input}")
        print(f"Has XFA : {info.has_xfa}")
        print(f"XFA type: {info.xfa_type}")
        if info.packet_names:
            print(f"Packets : {', '.join(info.packet_names)}")

    return 0 if info.has_xfa else 1


def _cmd_extract(args: argparse.Namespace) -> int:
    import os

    try:
        packets = extract_xfa_packets(args.input)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    os.makedirs(args.output_dir, exist_ok=True)
    for name, data in packets.items():
        filename = f"{name}.xml"
        path = os.path.join(args.output_dir, filename)
        with open(path, "wb") as fh:
            fh.write(data)
        print(f"Wrote {path} ({len(data)} bytes)")

    return 0


# ── Argument parser ───────────────────────────────────────────────────────────


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xfa-to-acroform",
        description=(
            "Convert XFA PDF forms to standard AcroForm PDFs that work in "
            "any modern browser or PDF viewer."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    # ── convert ───────────────────────────────────────────────────────────────
    p_conv = sub.add_parser(
        "convert",
        help="Convert an XFA PDF to AcroForm PDF.",
        description="Convert an XFA PDF to a standards-compliant AcroForm PDF.",
    )
    p_conv.add_argument("input", help="Path to the source XFA PDF.")
    p_conv.add_argument("output", help="Path for the output AcroForm PDF.")
    p_conv.add_argument(
        "--title", default=None, help="Form title (defaults to input filename stem)."
    )
    p_conv.set_defaults(func=_cmd_convert)

    # ── detect ────────────────────────────────────────────────────────────────
    p_det = sub.add_parser(
        "detect",
        help="Report whether a PDF contains XFA form data.",
        description="Inspect a PDF and report on its XFA content.",
    )
    p_det.add_argument("input", help="Path to the PDF to inspect.")
    p_det.add_argument(
        "--json", action="store_true", help="Output results as JSON."
    )
    p_det.set_defaults(func=_cmd_detect)

    # ── extract ───────────────────────────────────────────────────────────────
    p_ext = sub.add_parser(
        "extract",
        help="Dump raw XFA XML packets to disk.",
        description="Extract all XFA XML packets and write them as .xml files.",
    )
    p_ext.add_argument("input", help="Path to the source XFA PDF.")
    p_ext.add_argument(
        "--output-dir",
        default="xfa_packets",
        metavar="DIR",
        help="Directory to write XML files to (default: xfa_packets/).",
    )
    p_ext.set_defaults(func=_cmd_extract)

    return parser


def main(argv=None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
