# --- Production Dockerfile for FastAPI Backend ---
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1
ENV PYTHONPATH=/app/backend
ENV OMP_NUM_THREADS=2

WORKDIR /app

# Install system dependencies (including compiler tools, curl, LibreOffice, and Gujarati fonts)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    python3-dev \
    curl \
    libreoffice-nogui \
    fonts-gargi \
    fonts-noto-core \
    fonts-samyak-gujr \
    fonts-lohit-gujr \
    fonts-crosextra-carlito \
    fonts-crosextra-caladea \
    fonts-noto-extra \
    fontconfig \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -f -v

# Install Python dependencies
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir gunicorn uvicorn psutil
RUN python -c "import pypdfium2, rapidocr_onnxruntime, onnxruntime; from rapidocr_onnxruntime import RapidOCR; print('OCR dependencies verified')"

# Copy backend application code
COPY backend/ ./backend/

# Create necessary directories
RUN mkdir -p backend/uploads/templates_storage \
             backend/uploads/outputs \
             backend/uploads/temp_renders \
             backend/uploads/temp_previews \
             backend/backups \
             backend/data

# Expose port
EXPOSE 8000

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:8000/api/health || exit 1

# Start script
CMD ["gunicorn", "-c", "/app/backend/gunicorn_conf.py", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "backend.main:app"]
