# Blood Test Extractor 🔬

A **privacy-preserving** tool for extracting and anonymizing blood test data locally. Process PDFs on your machine, get clean JSON with all PII removed—safe to share with any LLM.

## Why This Matters

Blood test reports contain sensitive personal information: name, DOB, medical ID, clinic details, doctor names. Sending raw PDFs to online services risks privacy. This tool:

✅ **Local processing** — Everything runs on your machine (pdfplumber + Ollama)  
✅ **Automatic anonymization** — Removes all PII before output  
✅ **Structured JSON** — Clean, analyzable format  
✅ **Safe sharing** — Copy the JSON to Claude Desktop or any online LLM  

## How It Works

```
Blood Test PDF (local)
    ↓
[1] Extract text (pdfplumber)
    ↓
[2] Anonymize & structure (local Ollama LLM)
    ↓
[3] Clean JSON (saved locally + displayed)
    ↓
Copy-paste to Claude or your favorite LLM for analysis
```

## Setup

### Requirements
- **macOS** (M1/Intel) or Linux
- **Python 3.9+**
- **Ollama** (https://ollama.ai) installed and running
- ~2-10GB disk space (depending on Ollama model)

### 1. Clone & Install

```bash
git clone https://github.com/yourusername/labsafe.git
cd labsafe

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install pdfplumber ollama
```

### 2. Pull an Ollama Model

Choose one (in another terminal):

```bash
# Recommended (good balance)
ollama pull llama3.1:8b

# Or higher quality (needs ~10GB RAM)
ollama pull phi4:14b

# Or lighter (needs ~4GB RAM)
ollama pull mistral:7b
```

Start Ollama:
```bash
ollama serve
```

### 3. Run the Extractor

```bash
python3 blood_test_extractor.py path/to/blood_test.pdf
```

or with a different model:

```bash
python3 blood_test_extractor.py path/to/report.pdf --model phi4:14b
```

## Output

The script will:
1. Extract text from the PDF
2. Send to local Ollama for anonymization & structuring
3. Print results to console (categorized by test type)
4. Save clean JSON to `blood-test-extracts/<filename>.json`
5. Show a copy-paste block ready for Claude

**Example output:**
```
═══════════════════════════════════════════════════════════
  EXTRACTED LAB RESULTS (12 tests found)
═══════════════════════════════════════════════════════════

  ── CBC ──
    Hemoglobin                         13.5 g/dL  [ref: 12.0–17.5 g/dL]
    White Blood Cells                  7.2 K/µL   [ref: 4.5–11.0 K/µL]
    Platelets                          250 K/µL   [ref: 150–400 K/µL]

  ── Metabolic Panel ──
    Glucose (Fasting)                  95 mg/dL   [ref: 70–100 mg/dL]
    Creatinine                         0.9 mg/dL  [ref: 0.7–1.3 mg/dL]
```

## Privacy & Security

- **Local processing**: PDFs never leave your machine
- **Automatic anonymization**: Name, DOB, doctor name, clinic, ID numbers removed
- **Folder permissions**: `lab-reports/` and `blood-test-extracts/` have restrictive access (700)
- **Git exclusion**: `.gitignore` prevents accidental commits of PDFs or extracts

## Handling Scanned PDFs

If your PDF is image-based (scanned), the tool automatically falls back to OCR:

```bash
# Install OCR dependencies (one-time setup)
pip install pytesseract pdf2image
brew install tesseract poppler
```

The tool will auto-detect and process scanned PDFs without manual intervention.

## Troubleshooting

### "Cannot reach Ollama or model not found"
- Is Ollama running? Start it with `ollama serve` in another terminal
- Is the model pulled? Check: `ollama list`
- Pull the model: `ollama pull llama3.1:8b`

### "Very little text extracted. PDF appears to be scanned"
- Install OCR deps: `pip install pytesseract pdf2image && brew install tesseract poppler`
- Re-run the script; it will auto-fallback to OCR

### "Could not parse JSON from model output"
- The Ollama model produced invalid JSON
- Try a different model: `--model phi4:14b` (usually more reliable)
- Check the raw output in the error message

### Script hangs/seems frozen
- Watch the spinner—it shows elapsed time
- Ollama can take 1-5 minutes depending on PDF size and model
- Larger PDFs and heavier models (phi4) take longer

## Next Steps

After extraction:

1. **Copy the JSON** from the "COPY THIS TO CLAUDE" section
2. **Paste into Claude Desktop** (or any LLM) with a prompt like:
   ```
   Analyze these blood test results. Explain anything outside normal range, 
   highlight any concerning patterns, and provide general wellness context.
   ```
3. **Save extracts** — All JSONs are automatically saved to `blood-test-extracts/`

## Architecture

```
blood_test_extractor.py
├── extract_pdf_text()         → pdfplumber (native text)
├── extract_pdf_text_ocr()     → pytesseract (scanned PDFs)
├── check_ollama_running()     → validate Ollama + model
├── extract_with_ollama()      → send to LLM, get JSON
├── print_results()            → pretty-print
└── save_extraction()          → write to blood-test-extracts/
```

## Contributing

Bug reports and feature suggestions welcome! Please open an issue.

## Disclaimer

This tool is for **informational analysis only**. It does not provide medical advice. Always consult qualified healthcare professionals for medical decisions. Use at your own risk.

## License

MIT License — See LICENSE file for details.

---

**Questions or issues?** Open an issue on GitHub.
