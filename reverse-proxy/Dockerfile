FROM alpine:3.23.3

RUN apk add --no-cache nginx && \
    mkdir -p /etc/nginx/sites-available /etc/nginx/sites-enabled /run/nginx && \
    chown -R nginx:nginx /run/nginx

COPY ./nginx/nginx.conf /etc/nginx/nginx.conf
COPY ./nginx/sites-available/proxy.conf /etc/nginx/sites-available/proxy.conf

RUN ln -sf /etc/nginx/sites-available/proxy.conf /etc/nginx/sites-enabled/proxy.conf

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -q --spider http://127.0.0.1/health || exit 1

CMD ["nginx", "-g", "daemon off;"]