"""
Define el esquema de la colección 'aves' mediante la Schema API de Solr.

Se ejecuta una sola vez, antes de cargar los datos:
    docker compose run --rm app python crear_esquema.py
"""
import os
import sys

import requests

SOLR_URL = os.getenv("SOLR_URL", "http://localhost:8983/solr/aves")

# Tipo espacial con JTS necesario para consultar con polígonos arbitrarios.
TIPO_ESPACIAL = {
    "name": "location_jts",
    "class": "solr.SpatialRecursivePrefixTreeFieldType",
    "spatialContextFactory": "JTS",
    "autoIndex": "true",
    "validationRule": "repairBuffer0",
    "geo": "true",
    "distErrPct": "0.025",
    "maxDistErr": "0.001",
    "distanceUnits": "kilometers",
}

# (nombre, tipo). 'string' = categórico exacto (filtros y facets),
# 'text_general' = texto tokenizado (búsqueda libre), p* = numéricos/fecha.
CAMPOS = [
    ("gbifID", "plong"),
    ("occurrenceID", "string"),
    ("scientificName", "text_general"),
    ("species", "string"),
    ("genus", "string"),
    ("family", "string"),
    ("order", "string"),
    ("class", "string"),
    ("taxonRank", "string"),
    ("decimalLatitude", "pdouble"),
    ("decimalLongitude", "pdouble"),
    ("ubicacion_solr", "location_jts"),   # polígonos (Intersects)
    ("ubicacion_punto", "location"),      # proximidad (geofilt, geodist)
    ("locality", "text_general"),
    ("stateProvince", "string"),
    ("countryCode", "string"),
    ("eventDate", "pdate"),
    ("year", "pint"),
    ("month", "pint"),
    ("day", "pint"),
    ("trimestre", "string"),                # campo derivado 1
    ("epoca", "string"),                    # campo derivado 2
    ("individualCount_imp", "pint"),
    ("basisOfRecord", "string"),
    ("recordedBy", "string"),
    ("cod_esta", "string"),
    ("nom_esta", "string"),
    ("altitud", "pdouble"),
    ("distancia_km", "pdouble"),
    ("temp_prom_imp", "pdouble"),
    ("precip_prom_diaria_imp", "pdouble"),
    ("hr_prom_imp", "pdouble"),
    ("clima_imputado", "boolean"),
]


def post(ruta, cuerpo):
    r = requests.post(f"{SOLR_URL}/{ruta}", json=cuerpo, timeout=30)
    if not r.ok:
        sys.exit(f"Error en {ruta}: {r.status_code} {r.text}")
    return r.json()


def main():
    # Desactivar el modo "schemaless" para que Solr NO invente campos.
    post("config", {"set-user-property": {"update.autoCreateFields": "false"}})

    # Ver qué existe ya, para que el script se pueda ejecutar varias veces.
    tipos = {t["name"] for t in requests.get(f"{SOLR_URL}/schema/fieldtypes").json()["fieldTypes"]}
    campos = {c["name"] for c in requests.get(f"{SOLR_URL}/schema/fields").json()["fields"]}
    copias = requests.get(f"{SOLR_URL}/schema/copyfields").json()["copyFields"]

    cambios = {}
    if TIPO_ESPACIAL["name"] not in tipos:
        cambios["add-field-type"] = TIPO_ESPACIAL

    nuevos = [
        # ubicacion_punto se llena por copyField: no hace falta almacenarlo dos veces.
        {"name": n, "type": t, "indexed": True, "stored": n != "ubicacion_punto",
         "multiValued": False}
        for n, t in CAMPOS if n not in campos
    ]
    if nuevos:
        cambios["add-field"] = nuevos

    if not any(c["source"] == "ubicacion_solr" and c["dest"] == "ubicacion_punto" for c in copias):
        cambios["add-copy-field"] = {"source": "ubicacion_solr", "dest": "ubicacion_punto"}

    if cambios:
        post("schema", cambios)
        print(f"Esquema actualizado: {len(nuevos)} campos nuevos.")
    else:
        print("El esquema ya estaba completo.")


if __name__ == "__main__":
    main()