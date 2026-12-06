FROM pytorch/pytorch:2.10.0-cuda12.8-cudnn9-runtime

ENV PYTHONUNBUFFERED=1 HF_HOME=/app/data/model-cache TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=4
RUN apt-get update && apt-get install -y --no-install-recommends python3.12-venv \
    && rm -rf /var/lib/apt/lists/*
RUN python -m venv --system-site-packages /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
WORKDIR /app
COPY ["project 1/requirements.txt", "/tmp/project-requirements.txt"]
RUN python -m pip install --no-cache-dir -r /tmp/project-requirements.txt
COPY ["project 1", "/app/project 1"]
COPY shared /app/shared
COPY lab_6_dlp /app/lab_6_dlp
COPY lab_7_toxicity /app/lab_7_toxicity
COPY .streamlit /app/.streamlit
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)" || exit 1
CMD ["streamlit", "run", "project 1/app.py", "--server.address=0.0.0.0", "--server.port=8501"]
