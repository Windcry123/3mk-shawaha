FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python manage.py collectstatic --noinput
CMD ["sh", "-c", "python manage.py migrate && python manage.py import_programming_curriculum && python manage.py create_programming_assessments && python manage.py publish_english_units && gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000}"]
