"""Única puerta de comunicación entre la aplicación y Apache Solr."""
import os

import requests

SOLR_URL = os.getenv("SOLR_URL", "http://localhost:8983/solr/aves")


class ErrorSolr(Exception):
    pass


def consultar(cuerpo: dict) -> dict:
    """Envía una consulta con la JSON Request API (POST /select) y devuelve la respuesta."""
    try:
        r = requests.post(f"{SOLR_URL}/select", json=cuerpo, timeout=30)
    except requests.ConnectionError as e:
        raise ErrorSolr(f"No se pudo conectar con Solr en {SOLR_URL}") from e
    if not r.ok:
        try:
            mensaje = r.json()["error"]["msg"]
        except (ValueError, KeyError):
            mensaje = r.text[:300]
        raise ErrorSolr(f"Solr respondió {r.status_code}: {mensaje}")
    return r.json()