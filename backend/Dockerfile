FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# libgl1 / libglib2.0-0 / libgomp1: required by OpenCV and PaddlePaddle (OCR of
# scanned PDF pages). Without them PaddleOCR fails to load and scanned pages
# are left flagged "needs OCR".
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 libgl1 libglib2.0-0 libgomp1 libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libfontconfig1 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# PaddleOCR first, in its own layer (>1 GB). It only changes when
# requirements/ocr.txt changes, so normal deploys reuse it and the server only
# downloads the small layers below. C/C++ headers aren't needed at runtime.
COPY requirements/ocr.txt requirements/ocr.txt
RUN pip install -r requirements/ocr.txt \
    && rm -rf /usr/local/lib/python3.12/site-packages/paddle/include

COPY requirements/ requirements/
COPY scripts/bake_embedding_model.py scripts/bake_embedding_model.py
RUN pip install -r requirements/production.txt

# Local embeddings for map mode's semantic fill (CAPABILITY_MAP_FILL=semantic; apps/evidence_map/semantic.py):
# fastembed, and the bge-small model files baked into the image at /opt/embeddings/bge-small-en-v1.5, so the server
# never downloads weights (settings.BAKED_EMBEDDING_PATH is used when CAPABILITY_EMBEDDING_PATH is empty). The check
# at the end fails the build if the files are incomplete or the model cannot embed, rather than the run failing later.
RUN pip install -r requirements/semantic.txt \
    && python scripts/bake_embedding_model.py /opt/embeddings/bge-small-en-v1.5

# The reports' typefaces (SIL Open Font License; the licences are beside the files): DM Sans for text and data, and
# Source Serif 4 for titles (mock v6, 1 Dec 2026). Without them every report on the server fell back to DejaVu Sans,
# which the templates were never designed for (found 1 Dec 2026 in run 4's PDFs). The check fails the build if a PDF
# still comes out without either, rather than the reports quietly changing.
COPY fonts/ /usr/local/share/fonts/ai-ready/
RUN python -c "from weasyprint import HTML; pdf = HTML(string='<p style=\"font-family:DM Sans;font-weight:600\">AI-READY</p><p style=\"font-family:\x27Source Serif 4\x27\">AI-READY</p>').write_pdf(uncompressed_pdf=True); assert b'DM-Sans' in pdf or b'DMSans' in pdf, 'DM Sans is not installed for the reports'; assert b'Source-Serif' in pdf or b'SourceSerif' in pdf, 'Source Serif 4 is not installed for the reports'"

COPY . .
RUN chmod +x docker-entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120"]
