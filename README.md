# Comandos para reproducir la app
```
git clone https://github.com/morenn06/proyecto2-etapa2 && cd proyecto2-etapa2
docker compose build
docker compose up -d solr
docker compose run --rm app python crear_esquema.py
docker compose run --rm app python cargar_datos.py /data/aves_clima.parquet
docker compose up -d app
# abrir http://localhost:8501
```
