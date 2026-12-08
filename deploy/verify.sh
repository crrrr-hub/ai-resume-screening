#!/usr/bin/env bash
set -u

echo "===== sqlmodel version in container ====="
docker exec jianli_app pip show sqlmodel | head -2

echo
echo "===== wait for app ====="
sleep 3
curl -s -o /dev/null -w "login_page=%{http_code}\n" http://127.0.0.1/auth/login

echo
echo "===== full login flow test (session + captcha bypass not possible, check endpoint errors only) ====="
curl -s -c /tmp/ck.txt -o /dev/null http://127.0.0.1/auth/captcha
curl -s -b /tmp/ck.txt -X POST http://127.0.0.1/auth/login \
  -d "username=admin&password=wrongpass&captcha=xxxx" \
  -o /tmp/resp.txt -w "post_login=%{http_code}\n"
cat /tmp/resp.txt; echo

echo
echo "===== app log tail ====="
docker compose -f /root/docker_compose/docker-compose.yml logs --tail 12 app 2>&1 | tail -12
