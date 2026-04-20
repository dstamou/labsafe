#!/usr/bin/env python3
"""
Blood Test Extractor - Privacy-preserving local extraction via Ollama
----------------------------------------------------------------------
Step 1: Extracts raw text from a blood test PDF (locally, via pdfplumber)
Step 2: Sends text to a local Ollama model to anonymize & structure the data
Step 3: Prints clean JSON you can safely copy-paste to Claude or any online LLM

Usage:
    python blood_test_extractor.py <path_to_pdf>

Requirements:
    pip install pdfplumber ollama

Ollama model (pull one of these first):
    ollama pull llama3.1:8b       # recommended balance
    ollama pull phi4:14b           # best quality, needs ~10GB RAM
    ollama pull mistral:7b         # lighter alternative
"""

import sys
import json
import re
import os
import pdfplumber
import ollama
import time
from threading import Thread

# ── CONFIG ────────────────────────────────────────────────────────────────────
OLLAMA_MODEL = "llama3.1:8b"   # change to phi4:14b for better accuracy

EXTRACTION_PROMPT = """You are a medical data extraction assistant running locally on a private machine.

Your job: extract ALL laboratory test results from the blood test report below and return them as structured JSON.

STRICT RULES:
1. Remove ALL personally identifiable information (PII): patient name, date of birth, age, gender, patient ID, doctor name, clinic/hospital name, address, phone, email, insurance number, barcode numbers, sample collection date/time.
2. Keep ONLY the lab results themselves.
3. For each test, extract:
   - "test": full test name (e.g. "Hemoglobin", "Fasting Glucose", "TSH")
   - "value": numeric value as a number (e.g. 5.4)
   - "unit": unit string (e.g. "g/dL", "mmol/L", "mIU/L") — use null if not present
   - "ref_low": lower bound of reference range as number — null if not available
   - "ref_high": upper bound of reference range as number — null if not available
   - "ref_text": reference range as raw text if it cannot be parsed numerically (e.g. "Negative", "<5.0") — null otherwise
   - "category": group if apparent (e.g. "CBC", "Lipid Panel", "Thyroid", "Liver", "Kidney", "Diabetes", "Electrolytes", "Other")

4. Return ONLY a valid JSON object with this structure — no explanation, no markdown, no preamble:
{{
  "results": [ ... array of test objects ... ],
  "notes": "any non-PII clinical notes or comments worth preserving, or null"
}}

If a value appears non-numeric (e.g. "Positive", "Negative", "Reactive"), put it as a string in a "value_text" field and set "value" to null.

Blood test report text:
---
{text}
---

Return only the JSON object:"""


# ── PDF EXTRACTION ─────────────────────────────────────────────────────────────

def extract_pdf_text(pdf_path: str) -> str:
    """Extract all text from PDF using pdfplumber (handles tables well)."""
    pages_text = []

    with pdfplumber.open(pdf_path) as pdf:
        print(f"  → PDF has {len(pdf.pages)} page(s)")
        for i, page in enumerate(pdf.pages):
            # Try table extraction first for structured lab reports
            tables = page.extract_tables()
            if tables:
                for table in tables:
                    for row in table:
                        if row:
                            cleaned_row = [cell.strip() if cell else "" for cell in row]
                            pages_text.append(" | ".join(cleaned_row))
            # Also grab plain text (catches values outside tables)
            plain = page.extract_text()
            if plain:
                pages_text.append(plain)

    full_text = "\n".join(pages_text)
    return full_text


def extract_pdf_text_ocr(pdf_path: str) -> str:
    """Fallback OCR extraction for image-based PDFs using pytesseract."""
    try:
        from pdf2image import convert_from_path
        import pytesseract
    except ImportError:
        print("\n❌ OCR dependencies not installed.")
        print("   Install with:")
        print("     pip install pdf2image pytesseract")
        print("     brew install tesseract poppler")
        sys.exit(1)

    try:
        print("  → Converting PDF to images and running OCR (this may take a minute)...")
        images = convert_from_path(pdf_path, dpi=300, first_page=1, last_page=None)
        ocr_text = "\n".join(pytesseract.image_to_string(img) for img in images)
        return ocr_text
    except Exception as e:
        print(f"\n❌ OCR failed: {e}")
        sys.exit(1)


# ── OLLAMA EXTRACTION ──────────────────────────────────────────────────────────

class ProgressSpinner:
    """Simple spinner showing elapsed time during processing."""
    def __init__(self, message: str = "Processing"):
        self.message = message
        self.running = False
        self.start_time = None
        self.thread = None
        self.frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self.frame_idx = 0

    def start(self):
        self.running = True
        self.start_time = time.time()
        self.thread = Thread(target=self._animate, daemon=True)
        self.thread.start()

    def _animate(self):
        while self.running:
            elapsed = int(time.time() - self.start_time)
            frame = self.frames[self.frame_idx % len(self.frames)]
            mins, secs = divmod(elapsed, 60)
            time_str = f"{mins}:{secs:02d}" if mins > 0 else f"{secs}s"
            sys.stdout.write(f"\r  {frame} {self.message} ({time_str})...")
            sys.stdout.flush()
            self.frame_idx += 1
            time.sleep(0.1)

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join()
        sys.stdout.write("\r" + " " * 60 + "\r")
        sys.stdout.flush()


def check_ollama_running(model: str) -> bool:
    """Verify Ollama is running and the model exists."""
    try:
        models = ollama.list()
        model_names = [m.get("name", "").split(":")[0] for m in models.get("models", [])]
        if not any(model.startswith(name) for name in model_names):
            return False
        return True
    except Exception:
        return False


def extract_with_ollama(raw_text: str) -> dict:
    """Send raw text to local Ollama model, get back clean structured JSON."""

    print(f"  → Sending to Ollama ({OLLAMA_MODEL})...")
    prompt = EXTRACTION_PROMPT.format(text=raw_text)

    spinner = ProgressSpinner("Extracting & anonymizing")
    spinner.start()

    try:
        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0.0}  # deterministic output
        )
    except Exception as e:
        spinner.stop()
        print(f"\n❌ Ollama request failed: {e}")
        print("   Is Ollama still running? Try: ollama serve")
        sys.exit(1)

    spinner.stop()
    raw_output = response["message"]["content"].strip()

    # Strip markdown code fences if model added them
    raw_output = re.sub(r"^```(?:json)?\s*", "", raw_output)
    raw_output = re.sub(r"\s*```$", "", raw_output)

    try:
        data = json.loads(raw_output)
    except json.JSONDecodeError as e:
        print(f"\n⚠️  Could not parse JSON from model output. Raw response saved below.")
        print(f"   JSON error: {e}\n")
        print("─── RAW MODEL OUTPUT ───")
        print(raw_output)
        print("────────────────────────")
        sys.exit(1)

    return data


# ── DISPLAY ────────────────────────────────────────────────────────────────────

def print_results(data: dict):
    """Pretty-print the extracted results for review."""
    results = data.get("results", [])
    notes = data.get("notes")

    print(f"\n{'═'*60}")
    print(f"  EXTRACTED LAB RESULTS ({len(results)} tests found)")
    print(f"{'═'*60}")

    # Group by category
    categories = {}
    for r in results:
        cat = r.get("category", "Other") or "Other"
        categories.setdefault(cat, []).append(r)

    for cat, tests in categories.items():
        print(f"\n  ── {cat} ──")
        for t in tests:
            name  = t.get("test", "?")
            val   = t.get("value") if t.get("value") is not None else t.get("value_text", "?")
            unit  = t.get("unit") or ""
            flag  = t.get("flag") or ""
            r_low = t.get("ref_low")
            r_hi  = t.get("ref_high")
            r_txt = t.get("ref_text", "")

            ref = ""
            if r_low is not None and r_hi is not None:
                ref = f"  [ref: {r_low}–{r_hi} {unit}]"
            elif r_txt:
                ref = f"  [ref: {r_txt}]"

            flag_str = f"  ← {flag}" if flag and flag != "NORMAL" else ""
            print(f"    {name:<35} {val} {unit}{ref}{flag_str}")

    if notes:
        print(f"\n  Notes: {notes}")

    print(f"\n{'═'*60}")


def print_copy_paste_block(data: dict):
    """Print the clean JSON block ready to copy-paste to Claude."""
    print("\n" + "─"*60)
    print("  COPY THIS TO CLAUDE / ONLINE LLM")
    print("  (No PII — safe to share)")
    print("─"*60 + "\n")
    print(json.dumps(data, indent=2, ensure_ascii=False))
    print("\n" + "─"*60)


def save_extraction(data: dict, pdf_path: str) -> str:
    """Save extracted JSON to blood-test-extracts folder."""
    os.makedirs("blood-test-extracts", exist_ok=True)

    # Use PDF filename with .json extension
    base_name = os.path.basename(pdf_path)
    json_name = os.path.splitext(base_name)[0] + ".json"
    output_path = os.path.join("blood-test-extracts", json_name)

    with open(output_path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return output_path


# ── MAIN ───────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: python blood_test_extractor.py <path_to_blood_test.pdf>")
        print("       python blood_test_extractor.py report.pdf --model phi4:14b")
        sys.exit(1)

    pdf_path = sys.argv[1]

    # Allow overriding model from CLI: --model <name>
    global OLLAMA_MODEL
    if "--model" in sys.argv:
        idx = sys.argv.index("--model")
        if idx + 1 < len(sys.argv):
            OLLAMA_MODEL = sys.argv[idx + 1]

    print(f"\n🔬 Blood Test Extractor")
    print(f"   PDF    : {pdf_path}")
    print(f"   Model  : {OLLAMA_MODEL} (local Ollama)\n")

    # Check Ollama is running
    print("[0/3] Checking Ollama...")
    if not check_ollama_running(OLLAMA_MODEL):
        print(f"❌ Cannot reach Ollama or model '{OLLAMA_MODEL}' not found.")
        print("   Is Ollama running? Try: ollama serve")
        print(f"   Is the model pulled? Try: ollama pull {OLLAMA_MODEL}")
        sys.exit(1)
    print(f"  → Ollama OK\n")

    # Step 1: Extract raw text
    print("[1/3] Extracting text from PDF...")
    raw_text = extract_pdf_text(pdf_path)
    char_count = len(raw_text)
    print(f"  → Extracted {char_count} characters")

    # Fallback to OCR if needed
    if char_count < 50:
        print("\n⚠️  Very little text extracted. PDF appears to be scanned/image-based.")
        print("   Attempting OCR fallback...\n")
        raw_text = extract_pdf_text_ocr(pdf_path)
        char_count = len(raw_text)
        print(f"  → OCR extracted {char_count} characters")
        print("   ⚠️  OCR quality may vary; review results carefully.\n")

    # Step 2: Anonymize + structure via Ollama
    print("[2/3] Anonymizing and structuring via local LLM...")
    data = extract_with_ollama(raw_text)

    # Step 3: Display & Save
    print("\n[3/3] Results:\n")
    print_results(data)
    print_copy_paste_block(data)

    # Save extraction
    output_path = save_extraction(data, pdf_path)
    print(f"\n💾 Saved to: {output_path}")

    print("\n✅ Done. The JSON above contains no personal information.")
    print("   Paste it into Claude with a prompt like:")
    print('   "Analyze these blood test results and explain anything outside normal range."\n')


if __name__ == "__main__":
    main()
