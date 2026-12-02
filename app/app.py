"""Aves y clima en Costa Rica: interfaz de consultas sobre Apache Solr."""
import json
from datetime import date

import folium
import pandas as pd
import plotly.express as px
import streamlit as st
from folium.plugins import Draw
from streamlit_folium import st_folium

import consultas as C
from solr_cliente import ErrorSolr, consultar

st.set_page_config(page_title="PY2 - Visualizador", layout="wide")
CENTRO_CR = [9.9, -84.2]


# ------------------------------------------------------------------ utilidades

def ejecutar(cuerpo):
    """Envía la consulta, muestra la petición exacta y detiene la página si hay error."""
    with st.expander("Consulta enviada a Solr (JSON Request API)"):
        st.code(json.dumps(cuerpo, indent=2, ensure_ascii=False), language="json")
    try:
        return consultar(cuerpo)
    except ErrorSolr as e:
        st.error(str(e))
        st.stop()


@st.cache_data(ttl=600)
def _opciones(campo):
    r = consultar(C.opciones_campo(campo))
    return [b["val"] for b in r["facets"].get("v", {}).get("buckets", [])]


def opciones(campo):
    """Valores para los selectores. Un error no se guarda en caché, se reintenta."""
    try:
        return _opciones(campo)
    except ErrorSolr:
        return []


def docs_df(r):
    return pd.DataFrame(r["response"]["docs"])


def buckets_df(facet):
    filas = []
    for b in facet.get("buckets", []):
        fila = {k: v for k, v in b.items() if not isinstance(v, dict)}
        filas.append(fila)
    return pd.DataFrame(filas)


def mostrar_total(r, etiqueta="Registros encontrados"):
    st.metric(etiqueta, f"{r['response']['numFound']:,}")


def mapa_puntos(df, poligono=None, centro=None, radio_km=None):
    m = folium.Map(location=centro or CENTRO_CR, zoom_start=8 if centro is None else 10)
    if poligono:
        folium.Polygon([(lat, lon) for lon, lat in poligono], color="red", fill=False).add_to(m)
    if centro and radio_km:
        folium.Circle(centro, radius=radio_km * 1000, color="red", fill=False).add_to(m)
    for _, f in df.iterrows():
        folium.CircleMarker(
            [f["decimalLatitude"], f["decimalLongitude"]], radius=3, weight=0,
            fill=True, fill_opacity=0.7,
            tooltip=f"{f.get('species', '')} - {str(f.get('eventDate', ''))[:10]}",
        ).add_to(m)
    return m


# ------------------------------------------------------------------ páginas A

def pagina_c1():
    st.header("C1 - Búsqueda por especie o familia")
    st.caption("¿Dónde y cuándo se ha observado una especie o grupo de aves?")
    texto = st.text_input("Texto (nombre científico, género, familia o localidad)", "Ramphastos")
    familia = st.selectbox("Filtrar por familia (opcional)", [""] + opciones("family"))
    if st.button("Ejecutar"):
        r = ejecutar(C.c1_busqueda_texto(texto, familia or None))
        mostrar_total(r)
        st.dataframe(docs_df(r), width="stretch")


def pagina_c2():
    st.header("C2 - Operadores lógicos AND / OR / NOT")
    st.caption("¿Cuántos colibríes o atrapamoscas se registran en época lluviosa fuera de San José?")
    familias = st.multiselect("Familias (se unen con OR)", opciones("family"),
                              default=[f for f in ["Trochilidae", "Tyrannidae"] if f in opciones("family")])
    epoca = st.radio("Época (AND)", ["lluviosa", "seca"], horizontal=True)
    excluir = st.selectbox("Excluir provincia (NOT)", [""] + opciones("stateProvince"))
    if st.button("Ejecutar") and familias:
        r = ejecutar(C.c2_operadores_logicos(familias, epoca, excluir or None))
        mostrar_total(r)
        st.dataframe(buckets_df(r["facets"]["por_familia"]), width="stretch")
        st.dataframe(docs_df(r), width="stretch")


def pagina_c3():
    st.header("C3 - Rangos numéricos y temporales")
    st.caption("¿Qué se observó en zonas con lluvia diaria promedio entre X e Y mm en un periodo dado?")
    pmin, pmax = st.slider("Precipitación promedio diaria (mm)", 0.0, 14.0, (7.0, 14.0), 0.5)
    f1, f2 = st.date_input("Periodo", (date(2018, 1, 1), date(2020, 12, 31)),
                           min_value=date(2018, 1, 1), max_value=date(2020, 12, 31))
    reales = st.checkbox("Solo estaciones con clima medido (no imputado)", True)
    if st.button("Ejecutar"):
        r = ejecutar(C.c3_rangos(pmin, pmax, f1.isoformat(), f2.isoformat(), reales))
        mostrar_total(r)
        st.dataframe(docs_df(r), width="stretch")


def pagina_c4():
    st.header("C4 - Filtros combinados y ordenamiento")
    st.caption("Combina provincia, orden taxonómico, altitud y meses; ordena por dos atributos.")
    c1, c2 = st.columns(2)
    provincia = c1.selectbox("Provincia", [""] + opciones("stateProvince"))
    orden = c2.selectbox("Orden taxonómico", [""] + opciones("order"))
    amin, amax = st.slider("Altitud de la estación (m)", 0, 2600, (0, 2600), 50)
    meses = st.multiselect("Meses", list(range(1, 13)))
    campos_orden = ["eventDate", "temp_prom_imp", "precip_prom_diaria_imp", "altitud",
                    "individualCount_imp"]
    o1 = c1.selectbox("Ordenar primero por", campos_orden, 3)
    d1 = c1.radio("Dirección 1", ["desc", "asc"], horizontal=True)
    o2 = c2.selectbox("Luego por", campos_orden, 0)
    d2 = c2.radio("Dirección 2", ["asc", "desc"], horizontal=True)
    if st.button("Ejecutar"):
        r = ejecutar(C.c4_filtros_combinados(provincia or None, orden or None, amin, amax,
                                             meses, f"{o1} {d1}", f"{o2} {d2}"))
        mostrar_total(r)
        st.dataframe(docs_df(r), width="stretch")


# ------------------------------------------------------------------ páginas B

def pagina_c5():
    st.header("C5 - Field facet: registros y riqueza por categoría")
    st.caption("¿Qué provincias / estaciones / familias concentran más registros y especies?")
    campo = st.selectbox("Agrupar por", ["stateProvince", "nom_esta", "family", "order", "epoca"])
    epoca = st.radio("Época", ["(todas)", "seca", "lluviosa"], horizontal=True)
    if st.button("Ejecutar"):
        r = ejecutar(C.c5_field_facet(campo, epoca=None if epoca == "(todas)" else epoca))
        df = buckets_df(r["facets"]["grupos"])
        st.plotly_chart(px.bar(df, x="val", y=["count", "riqueza"], barmode="group",
                               labels={"val": campo, "value": "valor"}), width="stretch")
        st.dataframe(df, width="stretch")


def pagina_c6():
    st.header("C6 - Range facet temporal: actividad por mes")
    st.caption("¿Cambian los registros y la riqueza entre época seca y lluviosa a lo largo de 2018-2020?")
    provincia = st.selectbox("Provincia (opcional)", [""] + opciones("stateProvince"))
    if st.button("Ejecutar"):
        r = ejecutar(C.c6_range_facet_fecha(provincia or None))
        df = buckets_df(r["facets"]["por_mes"])
        df["mes"] = pd.to_datetime(df["val"])
        df["epoca"] = df["mes"].dt.month.map(lambda m: "seca" if m in (12, 1, 2, 3, 4) else "lluviosa")
        st.plotly_chart(px.bar(df, x="mes", y="count", color="epoca"), width="stretch")
        st.plotly_chart(px.line(df, x="mes", y="riqueza", markers=True), width="stretch")


def pagina_c7():
    st.header("C7 - Range facet numérico: clima por intervalos")
    st.caption("¿Cómo se distribuyen registros y riqueza según la lluvia, temperatura, humedad o altitud?")
    campos = {"precip_prom_diaria_imp": (0, 14, 1), "temp_prom_imp": (18, 30, 1),
              "hr_prom_imp": (50, 100, 5), "altitud": (0, 2800, 250)}
    campo = st.selectbox("Variable", list(campos))
    ini, fin, gap = campos[campo]
    gap = st.number_input("Tamaño del intervalo", value=float(gap), min_value=0.1)
    reales = st.checkbox("Solo clima medido (no imputado)", campo != "altitud")
    if st.button("Ejecutar"):
        r = ejecutar(C.c7_range_facet_numerico(campo, ini, fin, gap, reales))
        df = buckets_df(r["facets"]["intervalos"])
        st.plotly_chart(px.bar(df, x="val", y=["count", "riqueza"], barmode="group"),
                        width="stretch")
        st.dataframe(df, width="stretch")


def pagina_c8():
    st.header("C8 - Query facets: condiciones climáticas")
    st.caption("¿Cuántos registros y especies hay bajo cada condición climática definida?")
    reales = st.checkbox("Solo clima medido (no imputado)", True)
    if st.button("Ejecutar"):
        r = ejecutar(C.c8_query_facets(reales))
        filas = [{"condición": nombre, **{k: r["facets"][f"c{i}"].get(k, 0)
                                          for k in ("count", "riqueza", "individuos")}}
                 for i, nombre in enumerate(C.CONDICIONES_CLIMA)]
        df = pd.DataFrame(filas)
        st.plotly_chart(px.bar(df, x="condición", y=["count", "riqueza"], barmode="group"),
                        width="stretch")
        st.dataframe(df, width="stretch")


def pagina_c9():
    st.header("C9 - Facets anidados: provincia × época")
    st.caption("¿En qué provincias cambia más la riqueza entre época seca y lluviosa?")
    interno = st.selectbox("Segundo nivel", ["epoca", "trimestre", "year"])
    metrica = st.radio("Métrica", ["count", "riqueza"], horizontal=True)
    if st.button("Ejecutar"):
        r = ejecutar(C.c9_facets_anidados("stateProvince", interno))
        filas = [{"provincia": b["val"], interno: s["val"], "count": s["count"],
                  "riqueza": s["riqueza"]}
                 for b in r["facets"]["externo"]["buckets"] for s in b["interno"]["buckets"]]
        df = pd.DataFrame(filas)
        tabla = df.pivot(index="provincia", columns=interno, values=metrica).fillna(0)
        st.plotly_chart(px.imshow(tabla, text_auto=True, aspect="auto"), width="stretch")
        st.dataframe(df, width="stretch")


def pagina_c10():
    st.header("C10 - Facets con funciones estadísticas por estación")
    st.caption("¿Las estaciones más lluviosas o cálidas tienen más especies asociadas?")
    reales = st.checkbox("Solo clima medido (no imputado)", True)
    eje_x = st.radio("Eje X del gráfico", ["precip_prom", "temp_prom", "hr_prom", "altitud"],
                     horizontal=True)
    if st.button("Ejecutar"):
        r = ejecutar(C.c10_facets_estadisticos(reales))
        df = buckets_df(r["facets"]["estaciones"])
        # La riqueza crece con el esfuerzo de muestreo: se normaliza por registros.
        df["especies_por_100_registros"] = (100 * df["riqueza"] / df["count"]).round(1)
        st.plotly_chart(px.scatter(df, x=eje_x, y="riqueza", size="count", hover_name="val",
                                   color="temp_prom"), width="stretch")
        st.dataframe(df, width="stretch")


# ------------------------------------------------------------------ páginas C

def pagina_g1():
    st.header("G1 - Proximidad a un punto")
    st.caption("¿Qué aves se registran a menos de N km de un punto? Haga clic en el mapa.")
    radio = st.slider("Radio (km)", 1, 50, 10)
    base = folium.Map(location=CENTRO_CR, zoom_start=8)
    salida = st_folium(base, height=400, use_container_width=True, key="mapa_g1",
                       returned_objects=["last_clicked"])
    clic = (salida or {}).get("last_clicked")
    if clic:
        st.session_state["g1_punto"] = (clic["lat"], clic["lng"])
    punto = st.session_state.get("g1_punto")
    if not punto:
        st.info("Haga clic en el mapa para elegir el centro.")
        return
    st.write(f"Centro: {punto[0]:.5f}, {punto[1]:.5f}")
    if st.button("Ejecutar"):
        r = ejecutar(C.g1_proximidad(punto[0], punto[1], radio))
        mostrar_total(r)
        st.metric("Riqueza (especies distintas)", r["facets"].get("riqueza", 0))
        df = docs_df(r)
        if not df.empty:
            st_folium(mapa_puntos(df, centro=list(punto), radio_km=radio), height=450,
                      use_container_width=True, key="res_g1", returned_objects=[])
            st.dataframe(buckets_df(r["facets"]["top_especies"]), width="stretch")
            st.dataframe(df, width="stretch")


def dibujar_poligono(clave):
    """Mapa con herramienta de dibujo; devuelve el último polígono dibujado (GeoJSON)."""
    m = folium.Map(location=CENTRO_CR, zoom_start=8)
    Draw(draw_options={"polygon": {"allowIntersection": False, "showArea": True},
                       "polyline": False, "rectangle": False, "circle": False,
                       "marker": False, "circlemarker": False},
         edit_options={"edit": False}).add_to(m)
    salida = st_folium(m, height=450, use_container_width=True, key=clave,
                       returned_objects=["all_drawings"])
    dibujos = (salida or {}).get("all_drawings") or []
    poligonos = [d["geometry"] for d in dibujos if d["geometry"]["type"] == "Polygon"]
    if poligonos:
        st.session_state[f"{clave}_geom"] = poligonos[-1]
    return st.session_state.get(f"{clave}_geom")


def pagina_g2():
    st.header("G2 - Registros dentro de un polígono")
    st.caption("Dibuje un polígono (vértice por vértice) con la herramienta del mapa; cierre en el primer vértice.")
    geom = dibujar_poligono("mapa_g2")
    filas = st.slider("Máximo de puntos a dibujar", 500, 5000, 2000, 500)
    if geom and st.button("Ejecutar consulta espacial"):
        wkt = C.geojson_a_wkt(geom)
        st.code(wkt)
        r = ejecutar(C.g2_poligono(wkt, filas))
        mostrar_total(r, "Registros dentro del polígono")
        df = docs_df(r)
        if not df.empty:
            st_folium(mapa_puntos(df, poligono=geom["coordinates"][0]), height=450,
                      use_container_width=True, key="res_g2", returned_objects=[])
            st.dataframe(df, width="stretch")


def pagina_g3():
    st.header("G3 - Polígono + atributos + facets")
    st.caption("Dentro de la región dibujada: ¿cómo cambian registros y riqueza por época, familia y estación?")
    geom = dibujar_poligono("mapa_g3")
    c1, c2 = st.columns(2)
    orden = c1.selectbox("Orden taxonómico (opcional)", [""] + opciones("order"))
    epoca = c2.selectbox("Época (opcional)", ["", "seca", "lluviosa"])
    if geom and st.button("Ejecutar consulta espacial"):
        wkt = C.geojson_a_wkt(geom)
        r = ejecutar(C.g3_poligono_facets(wkt, orden or None, epoca or None))
        mostrar_total(r, "Registros dentro del polígono")
        st.metric("Riqueza en la región", r["facets"].get("riqueza", 0))
        df = docs_df(r)
        if not df.empty:
            st_folium(mapa_puntos(df, poligono=geom["coordinates"][0]), height=450,
                      use_container_width=True, key="res_g3", returned_objects=[])
            col1, col2 = st.columns(2)
            col1.plotly_chart(px.bar(buckets_df(r["facets"]["por_epoca"]), x="val",
                                     y=["count", "riqueza"], barmode="group"),
                              width="stretch")
            col2.dataframe(buckets_df(r["facets"]["por_familia"]), width="stretch")
            st.dataframe(buckets_df(r["facets"]["por_estacion"]), width="stretch")


# ------------------------------------------------------------------ navegación

PAGINAS = {
    "A - Búsqueda y filtrado": {
        "C1 Búsqueda por texto": pagina_c1, "C2 Operadores lógicos": pagina_c2,
        "C3 Rangos": pagina_c3, "C4 Filtros y orden": pagina_c4},
    "B - Facets": {
        "C5 Field facet": pagina_c5, "C6 Range facet (fecha)": pagina_c6,
        "C7 Range facet (clima)": pagina_c7, "C8 Query facets": pagina_c8,
        "C9 Facets anidados": pagina_c9, "C10 Facets estadísticos": pagina_c10},
    "C - Geoespaciales": {
        "G1 Proximidad": pagina_g1, "G2 Polígono": pagina_g2,
        "G3 Polígono + facets": pagina_g3},
}

st.sidebar.title("Proyecto 2 - Visualizador")
st.sidebar.caption("Integrantes: Jhonny Moreno, Santiago Ballestero")
grupo = st.sidebar.radio("Tipo de consulta", list(PAGINAS))
pagina = st.sidebar.radio("Consulta", list(PAGINAS[grupo]))
st.sidebar.caption("Datos: GBIF (aves) + IMN (climatología por estación), 2018-2020")
PAGINAS[grupo][pagina]()