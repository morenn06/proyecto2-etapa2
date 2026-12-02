"""
Indexa en Solr el dataset final generado por Spark (Parquet).

    docker compose run --rm app python cargar_datos.py /data/aves_clima.parquet
"""
import json
import os
import sys

import pandas as pd
import requests

SOLR_URL = os.getenv("SOLR_URL", "http://localhost:8983/solr/aves")
TAMANO_LOTE = 5000


def preparar_documentos(df: pd.DataFrame) -> list[dict]:
    """Convierte el DataFrame en documentos JSON aceptados por Solr."""
    # Solr (pdate) exige ISO-8601 en UTC: 2018-01-24T00:00:00Z.
    # Si Spark ya lo exportó así, esta línea no cambia nada.
    fechas = pd.to_datetime(df["eventDate"].astype(str).str[:10], format="%Y-%m-%d")
    df = df.assign(eventDate=fechas.dt.strftime("%Y-%m-%dT00:00:00Z"))

    # to_json convierte tipos numpy a JSON y NaN a null.
    registros = json.loads(df.to_json(orient="records"))
    # Se eliminan los nulos: un campo ausente es más limpio que un null.
    return [{k: v for k, v in r.items() if v is not None} for r in registros]


def enviar(cuerpo, params=None):
    r = requests.post(f"{SOLR_URL}/update", json=cuerpo, params=params, timeout=120)
    if not r.ok:
        sys.exit(f"Error de Solr: {r.status_code} {r.text[:500]}")


def main(ruta):
    df = pd.read_parquet(ruta)
    print(f"Leídos {len(df):,} registros y {df.shape[1]} columnas de {ruta}")
    docs = preparar_documentos(df)

    # Borrar lo anterior hace la carga reproducible (mismo resultado cada vez).
    enviar({"delete": {"query": "*:*"}})

    for i in range(0, len(docs), TAMANO_LOTE):
        enviar(docs[i:i + TAMANO_LOTE])
        print(f"  enviados {min(i + TAMANO_LOTE, len(docs)):,}/{len(docs):,}")

    enviar({"commit": {}})  # hace visibles los documentos para las búsquedas

    total = requests.get(f"{SOLR_URL}/select", params={"q": "*:*", "rows": 0}).json()
    print(f"Documentos en Solr: {total['response']['numFound']:,} (esperados {len(docs):,})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/data/aves_clima.parquet")