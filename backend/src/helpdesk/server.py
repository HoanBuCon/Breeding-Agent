"""The web server as deployed: ``uv run uvicorn helpdesk.server:app``. The only place that joins
the API to the adapters of external systems (INTEGRATION TH-02)."""

from helpdesk.api.app import create_app
from helpdesk.integrations import build_directory, build_sign_in

app = create_app(build_directory=build_directory, build_sign_in=build_sign_in)
