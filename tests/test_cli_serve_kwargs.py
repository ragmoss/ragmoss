import inspect

from fastmcp import FastMCP


def test_serve_run_kwargs_are_accepted_by_fastmcp():
    """Regression guard: `ragmoss serve` must not pass kwargs that
    FastMCP.run() / run_http_async() reject (this crashed the
    container on startup when max_request_body_size was passed)."""
    params = set(inspect.signature(FastMCP.run_http_async).parameters)
    for key in ("transport", "host", "port", "uvicorn_config"):
        assert key in params, f"FastMCP.run_http_async no longer accepts {key!r}"
