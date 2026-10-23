# The tools of the test of Telegram through a proxy (infra/telegram-test/test.sh):
# Telegram's API as far as it needs it, a proxy, and the blocked server with the
# backend's notifier (its code is mounted; these are the packages it imports).
FROM python:3.13-alpine
RUN apk add --no-cache openssl openssh-client \
    && pip install --no-cache-dir --disable-pip-version-check \
        "pydantic-settings>=2.6" "prometheus-client>=0.21"
COPY telegram.py proxy.py client.py /test/
