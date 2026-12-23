"""Puts the server-sent events of a conversation into the OpenAPI document.

FastAPI describes request and response models, not the frames of a stream. The frame models of
``schemas.STREAM_EVENT_MODELS`` are added to ``components.schemas``, and the response of the
event stream names them, so a client can generate its types for the stream as for everything else.
"""

from typing import Any

from fastapi import FastAPI
from pydantic.json_schema import models_json_schema

from helpdesk.api.schemas.events import STREAM_EVENT_MODELS

EVENTS_PATH = "/api/conversations/{public_id}/events"
_REF_TEMPLATE = "#/components/schemas/{model}"


def install_stream_schema(app: FastAPI) -> None:
    """Make ``app.openapi()`` include the stream frames; the document is built once and cached."""
    original = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is not None:
            return app.openapi_schema
        document = original()
        _add_stream_events(document)
        return document

    app.openapi = openapi


def _add_stream_events(document: dict[str, Any]) -> None:
    _, definitions = models_json_schema(
        [(model, "serialization") for model in STREAM_EVENT_MODELS], ref_template=_REF_TEMPLATE
    )
    components = document.setdefault("components", {}).setdefault("schemas", {})
    components.update(definitions.get("$defs", {}))
    names = [model.__name__ for model in STREAM_EVENT_MODELS]
    stream = document["paths"][EVENTS_PATH]["get"]["responses"]["200"]["content"][
        "text/event-stream"
    ]
    stream["schema"] = {
        "oneOf": [{"$ref": _REF_TEMPLATE.format(model=name)} for name in names],
        "discriminator": {
            "propertyName": "type",
            "mapping": {
                _event_type(components[name]): _REF_TEMPLATE.format(model=name) for name in names
            },
        },
        "description": "One frame is `event: <type>` and `data: <JSON of the model>`.",
    }


def _event_type(schema: dict[str, Any]) -> str:
    return schema["properties"]["type"]["const"]
