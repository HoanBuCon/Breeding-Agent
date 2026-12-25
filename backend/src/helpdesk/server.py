"""The web server as deployed: ``uv run uvicorn helpdesk.server:app --no-proxy-headers``.

The only place that joins the API to the assistant and to the adapters of external systems
(INTEGRATION TH-02)."""

from helpdesk.api.app import create_app
from helpdesk.assembly import open_chat
from helpdesk.integrations import build_directory, build_sign_in
from helpdesk.sample_data import demo_reset, read_documents

app = create_app(
    open_chat=open_chat,
    build_directory=build_directory,
    build_sign_in=build_sign_in,
    build_demo_reset=demo_reset,
    read_documents=read_documents,
)
