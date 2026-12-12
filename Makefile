.PHONY: install demo serve public-demo test lint js check eval docker

install:  ## Create the virtualenv and install with dev tools
	uv venv && uv pip install -e ".[dev]"

demo:  ## Fill the dashboard with scripted runs (no API key needed)
	.venv/bin/opspilot demo

serve:  ## Run the API, dashboard and autopilot on http://127.0.0.1:8000
	.venv/bin/opspilot serve

public-demo:  ## Run the public demo locally: scripted agents on a loop, no API key
	.venv/bin/opspilot serve --demo

test:  ## Run the offline test suite
	.venv/bin/pytest -q

lint:  ## Lint with ruff
	.venv/bin/ruff check .

js:  ## Syntax-check the dashboard's JavaScript (needs Node)
	@for f in $$(git ls-files 'src/opspilot/web/*.js'); do node --check "$$f" || exit 1; done

check: lint test js  ## Everything CI runs

eval:  ## Run the live scenario evals (calls Claude, costs tokens)
	.venv/bin/opspilot eval

docker:  ## Build and start with Docker Compose
	docker compose up --build
