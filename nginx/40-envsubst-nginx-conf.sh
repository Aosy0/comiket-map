#!/bin/sh
set -eu

envsubst '${GEMINI_API_KEY}' < /etc/nginx/nginx.conf.template > /etc/nginx/nginx.conf
