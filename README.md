# DataScoutGPT · PDF questions in a browser extension

Upload a text PDF and ask a question in Chinese. The extension sends the file and question to a local Flask server. The server retrieves passages from Chroma and prompts TAIDE-LX-7B-Chat.

## How retrieval works

1. pdfplumber extracts text. A recursive splitter targets 50 characters with 20 characters of overlap.
2. Multilingual MiniLM encodes both passages and questions. Chroma stores passages under `../Embedding_DB.db` relative to the working directory.
3. The server sends up to two retrieved passages to TAIDE and generates up to 256 new tokens.

## Start the prototype

Use a CUDA environment with compatible PyTorch and bitsandbytes builds, access to `taide/TAIDE-LX-7B-Chat` and space for both models. The checked-in model metadata does not include all weights. Dependency versions are unpinned.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python taide.py
```

Load the repository root as an unpacked Chromium extension. Wait for the models to load. To test the API separately, run these commands in another terminal with a text PDF named sample.pdf.

```sh
curl http://localhost:5000/test
curl -F 'pdf_file=@sample.pdf' http://localhost:5000/upload_pdf
curl -F 'user_input=這份文件的主題是什麼？' http://localhost:5000/chat
```

## Limits

All uploads share one persistent collection. Upload a document after each server restart to attach the collection. Use a single trusted local session and non-sensitive PDFs. Scanned pages require OCR elsewhere. Answers have no page citations. Compare them with the source before relying on them.

See [the Flask pipeline](taide.py) and [popup requests](popup/popup.js).
