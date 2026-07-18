FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY backend ./backend
COPY desktop/__init__.py ./desktop/__init__.py
RUN pip install --no-cache-dir .

RUN useradd --create-home --uid 10001 salonpro
USER salonpro

EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
