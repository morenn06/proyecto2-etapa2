FROM solr:9.10

# JTS no viene incluido en Solr y es obligatorio para consultas con POLYGON.
# Debe ir en WEB-INF/lib (no funciona en otras carpetas lib de Solr).
USER root
ADD --chmod=644 https://repo1.maven.org/maven2/org/locationtech/jts/jts-core/1.17.1/jts-core-1.17.1.jar \
    /opt/solr/server/solr-webapp/webapp/WEB-INF/lib/jts-core-1.17.1.jar
USER solr