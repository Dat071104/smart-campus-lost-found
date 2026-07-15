# Stage 1 — Build production static bundle
FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm ci --include=dev

COPY . .
RUN npm run build

# Stage 2 — Serve via nginx as non-root user
FROM nginx:alpine

# Remove default site config
RUN rm /etc/nginx/conf.d/default.conf

# Write custom nginx.conf that works as non-root:
#   - pid in /tmp (writable by everyone)
#   - listen on port 8080 (non-privileged, works with USER nginx)
#   - all temp paths under /tmp
#   - access/error logs to stdout/stderr (always writable)
RUN printf '%s\n' \
    'pid /tmp/nginx.pid;' \
    'events {' \
    '    worker_connections 1024;' \
    '}' \
    'http {' \
    '    # Permit the backend 5 MiB image limit plus multipart/form-data overhead.' \
    '    client_max_body_size 6m;' \
    '    include       /etc/nginx/mime.types;' \
    '    default_type  application/octet-stream;' \
    '    sendfile      on;' \
    '    tcp_nopush    on;' \
    '    client_body_temp_path /tmp/client_body;' \
    '    proxy_temp_path       /tmp/proxy;' \
    '    fastcgi_temp_path     /tmp/fastcgi;' \
    '    uwsgi_temp_path       /tmp/uwsgi;' \
    '    scgi_temp_path        /tmp/scgi;' \
    '    access_log /dev/stdout;' \
    '    error_log  /dev/stderr;' \
    '    server {' \
    '        listen       8080;' \
    '        server_name  localhost;' \
    '        location /api/ {' \
    '            proxy_pass http://backend:8000/api/;' \
    '            proxy_set_header Host $host;' \
    '            proxy_set_header X-Real-IP $remote_addr;' \
    '        }' \
    '        location /health {' \
    '            proxy_pass http://backend:8000/health;' \
    '            proxy_set_header Host $host;' \
    '            proxy_set_header X-Real-IP $remote_addr;' \
    '        }' \
    '        location / {' \
    '            root   /usr/share/nginx/html;' \
    '            index  index.html;' \
    '            try_files $uri $uri/ /index.html;' \
    '        }' \
    '        location ~* \\.(js|css|png|jpg|jpeg|gif|ico|svg|webp|woff2?)$ {' \
    '            root   /usr/share/nginx/html;' \
    '            expires 1y;' \
    '            add_header Cache-Control "public, immutable";' \
    '        }' \
    '    }' \
    '}' > /etc/nginx/nginx.conf

# Copy production build output
COPY --from=builder /app/dist /usr/share/nginx/html

# Ensure everything is readable by everyone (nginx user needs access)
RUN chmod -R a+rX /usr/share/nginx/html

# Drop root — run as nginx user
USER nginx

EXPOSE 8080

CMD ["nginx", "-c", "/etc/nginx/nginx.conf", "-g", "daemon off;"]
