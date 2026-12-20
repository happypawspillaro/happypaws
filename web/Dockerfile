# syntax=docker/dockerfile:1.4

FROM --platform=$BUILDPLATFORM python:3.15.2-alpine3.24 AS builder
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /happypaws
RUN apk add --no-cache --virtual \
      build-deps \ 
      cairo-dev=~1 \
      freetype-dev=~2 \
      gcc=~15 \
      g++=~15 \
      gdk-pixbuf-dev=~2 \
      harfbuzz-dev=~13 \
      jpeg-dev=~9f \
      libffi-dev=~3 \
      libxml2-dev=~2 \
      libxslt-dev=~1 \
      postgresql18-dev=~18 \
      musl-dev=~1 \
      pango-dev=~1 \
      pkgconf=~2 \
      zlib-dev=~1

COPY ./web/requirements.txt /happypaws
RUN pip install --no-cache-dir -r requirements.txt && \
    apk del build-deps

FROM --platform=$BUILDPLATFORM python:3.15.2-alpine3.24 AS base
RUN apk add --no-cache \ 
      cairo=~1 \
      curl=~8 \
      font-liberation=~2 \
      font-opensans=~0 \
      fontconfig=~2 \
      freetype=~2 \
      gdk-pixbuf=~2 \
      harfbuzz=~13 \
      jpeg=~9f \
      libffi=~3 \
      libxml2=~2 \
      libxslt=~1 \
      postgresql18-client=~18 \
      zlib~=1 
WORKDIR /home/happypaws/code
# Descargar locaciones.json desde el repositorio remoto y guardarlo en una ruta estática alterna de la imágen
RUN mkdir -p /home/happypaws/internal_static/data/ && \
      curl -fsSL -o /home/happypaws/internal_static/data/locaciones.json \
      https://raw.githubusercontent.com/happypawspillaro/esterilizaya-pillaro/d4de3cb62018d22e1cf0fb45ff54eb3123ab6572/app/static/assets/locaciones.json
       
COPY --from=builder /usr/local/lib/python3.15/site-packages /usr/local/lib/python3.15/site-packages
COPY ./web/code ./
# Crear los directorios iniciales
RUN mkdir -p /home/happypaws/media

FROM --platform=$BUILDPLATFORM base AS prod
COPY ./config/uwsgi/uwsgi.ini /home/happypaws/config/uwsgi/uwsgi.ini

# Crear grupo (GID 1001) y usuario (UID 1001) sin privilegios
RUN addgroup -g 1001 -S happypaws \
&& adduser -u 1001 -D -S -G happypaws happypaws

# Cambiar los permisos de los archivos copiados
RUN chown -R happypaws:happypaws /home/happypaws/code /home/happypaws/media /home/happypaws/config/

COPY --from=builder /usr/local/bin/uwsgi /usr/local/bin/
USER happypaws

FROM --platform=$BUILDPLATFORM base AS debug
RUN pip install --no-cache-dir django-debug-toolbar==7.*
HEALTHCHECK --interval=5m --timeout=3s \
  CMD curl -f http://localhost:8000/ || exit 1
EXPOSE 8000