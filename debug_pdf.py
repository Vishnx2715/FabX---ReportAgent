#!/usr/bin/env python3
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import pdfplumber, re

def show_pdf(path):
    with pdfplumber.open(path) as pdf:
        print(f"Pages: {len(pdf.pages)}")
        full = ""
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                full += t + "\n"
        print(f"Total chars extracted: {len(full)}")
        print("=== FIRST 1000 CHARS ===")
        print(full[:1000])
        print("=== LINES (first 40) ===")
        for i, line in enumerate(full.split('\n')[:40]):
            print(f"  {i:02d}: {repr(line)}")

if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(f"\n{'='*60}")
        print(f"FILE: {f}")
        show_pdf(f)
