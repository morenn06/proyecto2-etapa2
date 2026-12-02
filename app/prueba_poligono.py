"""
Prueba independiente: compara el conteo de Solr dentro de un polígono con un
conteo calculado en Python sobre el Parquet (algoritmo de ray casting).
"""
import pandas as pd

import consultas as C
from solr_cliente import consultar

# Polígono de prueba (lon, lat): aproximadamente el Valle Central.
VERTICES = [(-84.35, 9.85), (-83.85, 9.80), (-83.80, 10.05), (-84.30, 10.12)]


def dentro(lon, lat, vertices):
    """Ray casting: cuenta cuántas aristas cruza un rayo horizontal desde el punto."""
    adentro = False
    j = len(vertices) - 1
    for i in range(len(vertices)):
        xi, yi = vertices[i]
        xj, yj = vertices[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            adentro = not adentro
        j = i
    return adentro


def main():
    geom = {"type": "Polygon", "coordinates": [[list(v) for v in VERTICES]]}
    wkt = C.geojson_a_wkt(geom)
    r = consultar({"query": "*:*", "filter": [C.filtro_poligono(wkt)], "limit": 0})
    n_solr = r["response"]["numFound"]

    df = pd.read_parquet("/data/aves_clima.parquet",
                         columns=["decimalLatitude", "decimalLongitude"])
    n_python = sum(dentro(lon, lat, VERTICES)
                   for lat, lon in zip(df.decimalLatitude, df.decimalLongitude))

    dif = abs(n_solr - n_python)
    print(f"WKT: {wkt}")
    print(f"Solr: {n_solr:,} | Python: {n_python:,} | diferencia: {dif} "
          f"({100 * dif / max(n_python, 1):.2f} %)")
    # Con distErrPct=0 la diferencia debería ser 0 o unos pocos puntos en el borde.
    print("OK" if dif / max(n_python, 1) < 0.005 else "REVISAR")


if __name__ == "__main__":
    main()