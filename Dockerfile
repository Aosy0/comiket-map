FROM nginx:alpine

ARG BUILD_ID=dev
COPY app/ /usr/share/nginx/html/
RUN sed -i "s/__BUILD_ID__/${BUILD_ID}/g" \
    /usr/share/nginx/html/index.html \
    /usr/share/nginx/html/sw.js \
    /usr/share/nginx/html/manifest.json \
    /usr/share/nginx/html/js/app.js \
    /usr/share/nginx/html/js/map.js \
    /usr/share/nginx/html/js/pdf-handler.js
COPY nginx/nginx.conf.template /etc/nginx/nginx.conf.template
COPY nginx/40-envsubst-nginx-conf.sh /docker-entrypoint.d/40-envsubst-nginx-conf.sh
RUN chmod +x /docker-entrypoint.d/40-envsubst-nginx-conf.sh
