FROM python:3.12-slim

WORKDIR /app

# Dépendances d'abord pour profiter du cache Docker sur les rebuilds
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py db.py ./

# Où la base SQLite est écrite à l'intérieur du conteneur ;
# ce dossier est monté en volume depuis l'hôte (voir docker-compose.yml)
ENV DB_PATH=/app/data/alters.db

CMD ["python", "bot.py"]
