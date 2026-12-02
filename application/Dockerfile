FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENV=DEV

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Создаем непривилегированного пользователя
RUN groupadd -r appuser && useradd -r -g appuser appuser

COPY --chown=appuser:appuser app /app/app
COPY --chown=appuser:appuser cmd.sh /app/cmd.sh
RUN chmod +x /app/cmd.sh

USER appuser

EXPOSE 5000

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health')" || exit 1

CMD ["/app/cmd.sh"]