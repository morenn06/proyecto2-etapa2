"""
Constructores de consultas Solr (JSON Request API).

Cada función recibe los valores elegidos en la interfaz y devuelve el cuerpo
JSON que se envía a /select. No hablan con Solr: así se pueden probar solas.
"""

CAMPOS_TABLA = [
    "id", "species", "family", "order", "stateProvince", "eventDate", "epoca",
    "nom_esta", "temp_prom_imp", "precip_prom_diaria_imp", "hr_prom_imp",
    "altitud", "individualCount_imp", "decimalLatitude", "decimalLongitude",
]
RIQUEZA = "unique(species)"          # riqueza = número de especies distintas
SOLO_CLIMA_REAL = "clima_imputado:false"
CLIMA_COMPLETO = ("temp_prom_imp:[* TO *] AND precip_prom_diaria_imp:[* TO *] "
                  "AND hr_prom_imp:[* TO *]")


def literal(valor: str) -> str:
    """Escapa un valor para usarlo como término exacto: family:"Trochilidae"."""
    return '"' + str(valor).replace("\\", "\\\\").replace('"', '\\"') + '"'


# ---------------------------------------------------------------- A. Búsqueda y filtrado

def c1_busqueda_texto(texto, familia=None, filas=50):
    """C1. Texto libre + filtro categórico + orden por fecha."""
    cuerpo = {
        "query": texto.strip() or "*:*",
        "filter": [],
        "fields": CAMPOS_TABLA,
        "sort": "eventDate desc",
        "limit": filas,
        "params": {"defType": "edismax", "qf": "scientificName genus family locality"},
    }
    if familia:
        cuerpo["filter"].append(f"family:{literal(familia)}")
    return cuerpo


def c2_operadores_logicos(familias, epoca, provincia_excluida=None, filas=50):
    """C2. (familia A OR familia B) AND epoca NOT provincia."""
    q = "(" + " OR ".join(f"family:{literal(f)}" for f in familias) + ")"
    q += f" AND epoca:{literal(epoca)}"
    if provincia_excluida:
        q += f" NOT stateProvince:{literal(provincia_excluida)}"
    return {
        "query": q,
        "fields": CAMPOS_TABLA,
        "sort": "eventDate asc",
        "limit": filas,
        "facet": {"por_familia": {"type": "terms", "field": "family",
                                  "facet": {"riqueza": RIQUEZA}}},
    }


def c3_rangos(precip_min, precip_max, fecha_ini, fecha_fin, solo_reales=True, filas=50):
    """C3. Rango numérico (lluvia) + rango temporal (fecha) + orden por 2 atributos."""
    filtros = [
        f"precip_prom_diaria_imp:[{precip_min} TO {precip_max}]",
        f"eventDate:[{fecha_ini}T00:00:00Z TO {fecha_fin}T23:59:59Z]",
    ]
    if solo_reales:
        filtros.append(SOLO_CLIMA_REAL)
    return {
        "query": "*:*",
        "filter": filtros,
        "fields": CAMPOS_TABLA,
        "sort": "precip_prom_diaria_imp desc, eventDate asc",
        "limit": filas,
    }


def c4_filtros_combinados(provincia, orden, alt_min, alt_max, meses, orden_1, orden_2, filas=50):
    """C4. Varios fq independientes + ordenamiento elegido por el usuario."""
    filtros = [f"altitud:[{alt_min} TO {alt_max}]"]
    if provincia:
        filtros.append(f"stateProvince:{literal(provincia)}")
    if orden:
        filtros.append(f"order:{literal(orden)}")
    if meses:
        filtros.append("month:(" + " OR ".join(str(m) for m in meses) + ")")
    return {
        "query": "*:*",
        "filter": filtros,
        "fields": CAMPOS_TABLA,
        "sort": f"{orden_1}, {orden_2}",
        "limit": filas,
    }


# ---------------------------------------------------------------- B. Facets

def c5_field_facet(campo, top=15, epoca=None):
    """C5. Field facet: conteo y riqueza por valor de un campo categórico."""
    return {
        "query": "*:*",
        "filter": [f"epoca:{literal(epoca)}"] if epoca else [],
        "limit": 0,
        "facet": {"grupos": {"type": "terms", "field": campo, "limit": top,
                             "missing": True, "facet": {"riqueza": RIQUEZA}}},
    }


def c6_range_facet_fecha(provincia=None):
    """C6. Range facet temporal: registros y riqueza por mes 2018-2020."""
    return {
        "query": "*:*",
        "filter": [f"stateProvince:{literal(provincia)}"] if provincia else [],
        "limit": 0,
        "facet": {"por_mes": {"type": "range", "field": "eventDate",
                              "start": "2018-01-01T00:00:00Z",
                              "end": "2021-01-01T00:00:00Z", "gap": "+1MONTH",
                              "facet": {"riqueza": RIQUEZA}}},
    }


def c7_range_facet_numerico(campo, inicio, fin, intervalo, solo_reales=True):
    """C7. Range facet numérico: registros y riqueza por intervalo de clima/altitud."""
    return {
        "query": "*:*",
        "filter": [SOLO_CLIMA_REAL] if solo_reales else [],
        "limit": 0,
        "facet": {"intervalos": {"type": "range", "field": campo, "start": inicio,
                                 "end": fin, "gap": intervalo, "other": "all",
                                 "facet": {"riqueza": RIQUEZA}}},
    }


CONDICIONES_CLIMA = {
    "Época seca (dic-abr)": "epoca:seca",
    "Época lluviosa (may-nov)": "epoca:lluviosa",
    "Lluvia baja (< 4.5 mm/día)": "precip_prom_diaria_imp:[* TO 4.5}",
    "Lluvia alta (≥ 7 mm/día)": "precip_prom_diaria_imp:[7 TO *]",
    "Cálido (≥ 27 °C)": "temp_prom_imp:[27 TO *]",
    "Fresco (< 24 °C)": "temp_prom_imp:[* TO 24}",
    "Muy húmedo (HR ≥ 85 %)": "hr_prom_imp:[85 TO *]",
    "Lluvia alta Y época lluviosa": "precip_prom_diaria_imp:[7 TO *] AND epoca:lluviosa",
}


def c8_query_facets(solo_reales=True):
    """C8. Query facets: cuántos registros/especies cumplen cada condición climática."""
    return {
        "query": "*:*",
        "filter": [SOLO_CLIMA_REAL] if solo_reales else [],
        "limit": 0,
        "facet": {
            f"c{i}": {"type": "query", "q": q,
                      "facet": {"riqueza": RIQUEZA, "individuos": "sum(individualCount_imp)"}}
            for i, q in enumerate(CONDICIONES_CLIMA.values())
        },
    }


def c9_facets_anidados(campo_externo="stateProvince", campo_interno="epoca"):
    """C9. Facets anidados: provincia -> época -> (conteo, riqueza)."""
    return {
        "query": "*:*",
        "limit": 0,
        "facet": {"externo": {"type": "terms", "field": campo_externo, "limit": 20,
                              "facet": {"interno": {"type": "terms", "field": campo_interno,
                                                    "limit": 20,
                                                    "facet": {"riqueza": RIQUEZA}}}}},
    }


def c10_facets_estadisticos(solo_reales=True):
    """C10. Facets con funciones: por estación, clima promedio vs. riqueza."""
    # Solo estaciones con las 3 variables: un promedio sobre un campo ausente no es un dato.
    filtros = [CLIMA_COMPLETO] + ([SOLO_CLIMA_REAL] if solo_reales else [])
    return {
        "query": "*:*",
        "filter": filtros,
        "limit": 0,
        "facet": {"estaciones": {"type": "terms", "field": "nom_esta", "limit": 60,
                                 "facet": {
                                     "riqueza": RIQUEZA,
                                     "temp_prom": "avg(temp_prom_imp)",
                                     "precip_prom": "avg(precip_prom_diaria_imp)",
                                     "hr_prom": "avg(hr_prom_imp)",
                                     "altitud": "avg(altitud)",
                                     "individuos": "sum(individualCount_imp)",
                                     "dist_min": "min(distancia_km)",
                                     "dist_max": "max(distancia_km)",
                                 }}},
    }


# ---------------------------------------------------------------- C. Geoespaciales

def g1_proximidad(lat, lon, radio_km, filas=1000):
    """G1. Registros a menos de radio_km de un punto, ordenados por distancia."""
    return {
        "query": "*:*",
        "filter": ["{!geofilt}"],
        "fields": CAMPOS_TABLA + ["distancia:geodist()"],
        "sort": "geodist() asc",
        "limit": filas,
        "params": {"sfield": "ubicacion_punto", "pt": f"{lat},{lon}", "d": radio_km},
        "facet": {"top_especies": {"type": "terms", "field": "species", "limit": 10},
                  "riqueza": RIQUEZA},
    }


def geojson_a_wkt(geometria: dict) -> str:
    """Convierte el polígono GeoJSON dibujado en Leaflet a WKT para Solr.

    GeoJSON y WKT usan el mismo orden (longitud latitud), así que no se invierte.
    """
    if geometria.get("type") != "Polygon":
        raise ValueError("Se esperaba un polígono")
    anillo = [list(map(float, p[:2])) for p in geometria["coordinates"][0]]
    if anillo[0] != anillo[-1]:
        anillo.append(anillo[0])           # WKT exige cerrar el anillo
    if len(anillo) < 4:
        raise ValueError("Un polígono necesita al menos 3 vértices")
    return "POLYGON((" + ", ".join(f"{lon} {lat}" for lon, lat in anillo) + "))"


def filtro_poligono(wkt: str) -> str:
    # distErrPct=0: la cuadrícula de la consulta se refina hasta maxDistErr (~1 m),
    # para que los puntos cercanos al borde no se clasifiquen mal.
    return "{!field f=ubicacion_solr}Intersects(" + wkt + ") distErrPct=0"


def g2_poligono(wkt, filas=2000):
    """G2. Registros dentro del polígono dibujado (filtrado lo hace Solr)."""
    return {
        "query": "*:*",
        "filter": [filtro_poligono(wkt)],
        "fields": CAMPOS_TABLA,
        "limit": filas,
    }


def g3_poligono_facets(wkt, orden=None, epoca=None, filas=2000):
    """G3. Polígono + condiciones de atributos + facets dentro de la región."""
    filtros = [filtro_poligono(wkt)]
    if orden:
        filtros.append(f"order:{literal(orden)}")
    if epoca:
        filtros.append(f"epoca:{literal(epoca)}")
    return {
        "query": "*:*",
        "filter": filtros,
        "fields": CAMPOS_TABLA,
        "limit": filas,
        "facet": {
            "riqueza": RIQUEZA,
            "por_epoca": {"type": "terms", "field": "epoca",
                          "facet": {"riqueza": RIQUEZA}},
            "por_familia": {"type": "terms", "field": "family", "limit": 10,
                            "facet": {"riqueza": RIQUEZA}},
            "por_estacion": {"type": "terms", "field": "nom_esta", "limit": 10,
                             "facet": {"precip": "avg(precip_prom_diaria_imp)",
                                       "temp": "avg(temp_prom_imp)",
                                       "riqueza": RIQUEZA}},
        },
    }


def opciones_campo(campo, limite=200):
    """Valores distintos de un campo (para llenar los selectores de la interfaz)."""
    return {"query": "*:*", "limit": 0,
            "facet": {"v": {"type": "terms", "field": campo, "limit": limite, "sort": "index asc"}}}