# Common commands, wrapping Docker Compose so nobody has to remember the
# raw invocations. See CLAUDE.md section 15. Every target assumes `make up`
# has already been run, except up/down themselves.

.PHONY: up down migrate superuser seed test lint types shell logs

up:
	docker compose up --build -d

down:
	docker compose down

migrate:
	docker compose exec backend python manage.py migrate

superuser:
	docker compose exec backend python manage.py createsuperuser

seed:
	# Loads (or refreshes, it's safe to re-run) the Maryland rules from
	# backend/apps/mva_guide/fixtures/maryland_v1.json. No demo deal data
	# yet, that arrives with the frontend flows (build step 7).
	docker compose exec backend python manage.py loaddata maryland_v1

test:
	# -e overrides the backend service's DJANGO_SETTINGS_MODULE (dev, set
	# in docker-compose.yml), which otherwise beats pytest-django's own
	# ini setting and runs tests against dev settings instead of test.
	docker compose exec -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest
	# No frontend test framework is chosen yet (build step 7). Lint and
	# the type checker are the closest thing to a frontend test today.
	cd frontend && pnpm lint && pnpm typecheck

lint:
	docker compose exec backend ruff check .
	docker compose exec backend mypy .
	cd frontend && pnpm lint && pnpm typecheck

types:
	# Reads the live schema straight from the running backend, no
	# intermediate file. Requires `make up` first.
	cd frontend && pnpm exec openapi-typescript http://localhost:8000/api/schema/ -o lib/api/schema.d.ts

shell:
	docker compose exec backend python manage.py shell

logs:
	docker compose logs -f
