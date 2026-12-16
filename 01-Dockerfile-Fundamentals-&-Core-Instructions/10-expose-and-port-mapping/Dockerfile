FROM python:3.11-slim

WORKDIR /app 

# Install Flask without keeping pip's cache, to keep the image small
RUN pip install --no-cache-dir flask

COPY app.py .

# Metadata only: documents the ports the app uses
EXPOSE 5000 9090

CMD ["python", "app.py"]