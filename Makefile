up:      ; docker compose up --build -d
down:    ; docker compose down
seed:    ; docker compose exec api sh -c "python seed.py && python sync_idp.py"
test:    ; cd services/api && pytest -q
smoke:   ; bash scripts/smoke.sh
logs:    ; docker compose logs -f api
reset:   ; docker compose down -v
