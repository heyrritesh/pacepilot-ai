FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg

WORKDIR /app

COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir gunicorn -r requirements.txt

COPY api ./api
COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts

RUN useradd --create-home vayufit && chown -R vayufit:vayufit /app
USER vayufit

EXPOSE 8000
CMD ["gunicorn", "api.index:app", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "60"]
