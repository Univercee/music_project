# syntax=docker/dockerfile:1
# The documentation of the project as a site, served to developers at
# dev.<domain>/docs/ (docker-compose.hosts.yml). Built from the repository's own
# Markdown: docs/, README.md and CHANGELOG.md. The context is the repository.

FROM squidfunk/mkdocs-material:9.6.21 AS build
WORKDIR /site
COPY infra/docs/mkdocs.yml ./mkdocs.yml
COPY docs ./pages
COPY README.md ./pages/index.md
COPY CHANGELOG.md ./pages/changelog.md
COPY frontend/ui/README.md ./pages/ui-kit.md
# The logo of the application, as everywhere (frontend/public/favicon.svg).
COPY frontend/public/favicon.svg ./pages/assets/logo.svg
# The pages now lie side by side: links that went through folders go straight.
RUN sed -i -E 's#\]\(docs/#](#g; s#\]\(frontend/ui/README\.md#](ui-kit.md#g; s#\]\(CHANGELOG\.md#](changelog.md#g' pages/index.md \
    && sed -i -E 's#\]\(\.\./README\.md#](index.md#g; s#\]\(\.\./frontend/ui/README\.md#](ui-kit.md#g; s#\]\(\.\./CHANGELOG\.md#](changelog.md#g' pages/*.md \
    && mkdocs build --site-dir /out/docs

FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime
COPY infra/docs/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /out/docs /usr/share/nginx/html/docs
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
