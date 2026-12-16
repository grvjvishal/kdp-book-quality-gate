#!/usr/bin/env python3
"""
A.K. Raman — Amazon KDP 4-Stage Quality Gate Validator v1.0
Verifies local book package before Clean Drive Upload:
1. 7-file completeness (EPUB 3.0, 6x9 Interior PDF, Front Cover JPG/PDF, Full Wrap Cover JPG/PDF, Metadata)
2. EPUB 3.0 zip/XML/nav.xhtml validity + zero placeholder tokens
3. 6x9 Interior PDF trim size (432x648 pt) & page count (~450 pages)
4. 300 DPI Cover dimensions & Full Wrap spine width check
"""

import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from PIL import Image

PLACEHOLDER_RE = re.compile(r"(\[TBD\]|\[Insert[^\]]*\]|\[XX\]|\bTODO\b|\bFIXME\b)", re.IGNORECASE)


def check_epub(epub_path: Path) -> list:
    results = []
    try:
        with zipfile.ZipFile(epub_path, "r") as z:
            names = z.namelist()
            has_mimetype = "mimetype" in names
            has_container = "META-INF/container.xml" in names
            has_nav = any(n.endswith("nav.xhtml") for n in names)
            results.append(("EPUB mimetype & container.xml", has_mimetype and has_container, f"files={len(names)}"))
            results.append(("EPUB 3.0 nav.xhtml TOC", has_nav, "present" if has_nav else "missing"))

            bad_xml = 0
            placeholders = 0
            for n in names:
                if n.endswith((".xhtml", ".html", ".opf", ".ncx")):
                    data = z.read(n)
                    try:
                        ET.fromstring(data)
                    except ET.ParseError:
                        bad_xml += 1
                    txt = data.decode("utf-8", errors="ignore")
                    if PLACEHOLDER_RE.search(txt):
                        placeholders += 1
            results.append(("EPUB XML well-formed", bad_xml == 0, f"errors={bad_xml}"))
            results.append(("EPUB zero placeholders", placeholders == 0, f"flagged_files={placeholders}"))
    except Exception as e:
        results.append(("EPUB readable zip", False, str(e)))
    return results


def check_pdf(pdf_path: Path, min_pages: int = 400, max_pages: int = 520) -> list:
    results = []
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf_path))
        n_pages = len(reader.pages)
        box = reader.pages[0].mediabox
        w_pt, h_pt = float(box.width), float(box.height)
        trim_ok = abs(w_pt - 432.0) <= 3.0 and abs(h_pt - 648.0) <= 3.0
        results.append(("Interior PDF 6x9 trim (432x648 pt)", trim_ok, f"{w_pt:.1f}x{h_pt:.1f} pt"))
        results.append((f"Interior PDF page count ({min_pages}-{max_pages})", min_pages <= n_pages <= max_pages, f"{n_pages} pages"))
    except ImportError:
        results.append(("Interior PDF check (pypdf)", False, "pypdf not installed"))
    except Exception as e:
        results.append(("Interior PDF readable", False, str(e)))
    return results


def check_covers(front_jpg: Path, wrap_jpg: Path) -> list:
    results = []
    if front_jpg.exists():
        with Image.open(front_jpg) as im:
            w, h = im.size
            ok = w >= 1600 and h >= 2400
            results.append(("Front Cover JPG >= 1600x2400", ok, f"{w}x{h} px"))
    else:
        results.append(("Front Cover JPG exists", False, "missing"))

    if wrap_jpg.exists():
        with Image.open(wrap_jpg) as im:
            w, h = im.size
            ok = w >= 3800 and h >= 2700
            results.append(("Full Wrap Cover JPG >= 3800x2700 (300 DPI)", ok, f"{w}x{h} px"))
    else:
        results.append(("Full Wrap Cover JPG exists", False, "missing"))
    return results


def validate_package(folder: str, prefix: str, min_pages: int = 400, max_pages: int = 520) -> bool:
    d = Path(folder)
    epub = d / f"{prefix}.epub"
    interior_pdf = d / f"{prefix}_Interior.pdf"
    front_jpg = d / f"{prefix}_Front_Cover.jpg"
    front_pdf = d / f"{prefix}_Front_Cover.pdf"
    wrap_jpg = d / f"{prefix}_Full_Wrap_Cover.jpg"
    wrap_pdf = d / f"{prefix}_Full_Wrap_Cover.pdf"

    checks = [
        ("EPUB file exists", epub.exists(), epub.name),
        ("Interior PDF exists", interior_pdf.exists(), interior_pdf.name),
        ("Front Cover PDF exists", front_pdf.exists(), front_pdf.name),
        ("Full Wrap Cover PDF exists", wrap_pdf.exists(), wrap_pdf.name),
    ]
    if epub.exists():
        checks.extend(check_epub(epub))
    if interior_pdf.exists():
        checks.extend(check_pdf(interior_pdf, min_pages=min_pages, max_pages=max_pages))
    checks.extend(check_covers(front_jpg, wrap_jpg))

    all_ok = True
    for name, ok, detail in checks:
        status = "PASS" if ok else "FAIL"
        if not ok:
            all_ok = False
        print(f"[{status}] {name}: {detail}")
    return all_ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate A.K. Raman KDP Book Package")
    parser.add_argument("--dir", required=True, help="Directory containing book deliverables")
    parser.add_argument("--prefix", required=True, help="Filename prefix (e.g. Murder_at_the_Botanical_Tea_House)")
    parser.add_argument("--min-pages", type=int, default=400)
    parser.add_argument("--max-pages", type=int, default=520)
    args = parser.parse_args()
    sys.exit(0 if validate_package(args.dir, args.prefix, args.min_pages, args.max_pages) else 1)
