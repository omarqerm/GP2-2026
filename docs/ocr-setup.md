# Reading scanned PDFs (OCR)

Some CVs are PDFs made of pictures (a scan or a photo), so they have no text to copy.
GP2 can read those with **Tesseract**, a free OCR program, in English and Arabic.

Tesseract is optional. Without it everything else works, and a picture-only PDF gets the
"No readable text found" message.

OCR only runs when a PDF has no text at all. It reads the first 5 pages, takes a few seconds
per page, and can make mistakes (more often in Arabic), so a text PDF or DOCX is always better.

## Windows

1. Open the Tesseract download page: https://github.com/UB-Mannheim/tesseract/wiki
   and download the latest 64-bit installer (`tesseract-ocr-w64-setup-....exe`).
2. Run it. On the **Choose Components** screen, open **Additional language data (download)**
   and tick **Arabic**. English is already included.
3. Keep the default folder: `C:\Program Files\Tesseract-OCR`.
4. Check it in the VS Code terminal:

   ```powershell
   & "C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs
   ```

   The list should contain `ara` and `eng`.
5. Restart GP2. It finds Tesseract in that folder by itself.

If you installed it somewhere else, add this line to `.env` with your path:

```
TESSERACT_PATH=D:\Tools\Tesseract-OCR\tesseract.exe
```

### Arabic missing from the list

Download `ara.traineddata` from https://github.com/tesseract-ocr/tessdata/blob/main/ara.traineddata
(the download button on that page) and copy it into
`C:\Program Files\Tesseract-OCR\tessdata`. Windows will ask for administrator permission.

## Linux and macOS

```bash
sudo apt install tesseract-ocr tesseract-ocr-ara   # Ubuntu / Debian
brew install tesseract tesseract-lang              # macOS
```
