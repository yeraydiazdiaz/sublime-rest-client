import json
import os.path
import sys
import threading
import traceback
from glob import glob
from http import HTTPStatus
from time import perf_counter
from typing import Any, Dict, Optional, Tuple

# Import dependencies
sys.path.append(os.path.dirname(__file__) + "/deps")

import sublime
import sublime_plugin
from dotenv import dotenv_values

from .rest_client import Response, client, parser
from .rest_client.request import Request

OUTPUT_NAME = "REST Client Response"
SETTINGS_FILE = "REST.sublime-settings"


class RestException(Exception):
    pass


class HttpRequestThread(threading.Thread):
    def __init__(self, request: Request) -> None:
        super().__init__()
        self.request = request
        self.success: Optional[bool] = None
        self.response: Optional[Response] = None
        self.error: Optional[Tuple[Exception, str]] = None

    def run(self) -> None:
        self._start = perf_counter()
        try:
            self.response = client.request(self.request)
            self.success = True
        except Exception as exc:
            self.error = (exc, traceback.format_exc())
            self.success = False
        finally:
            self._end = perf_counter()
            self.elapsed = self._end - self._start

    def get_response(self) -> Response:
        if self.success is None or self.response is None:
            raise RestException("Attempted to retrieve response before completion")
        return self.response

    def get_error(self) -> Tuple[Exception, str]:
        if self.success is None or self.error is None:
            raise RestException("Attempted to retrieve error before completion")
        return self.error


class RestRequestCommand(sublime_plugin.WindowCommand):
    def __init__(self, *args: Tuple[Any], **kwargs: Dict[Any, Any]) -> None:
        super().__init__(*args, **kwargs)
        self._tick = 0
        self.settings = sublime.load_settings(SETTINGS_FILE)
        client.manager.configure(self.settings)
        self.settings.add_on_change(
            "rest_client", lambda: client.manager.configure(self.settings)
        )
        self.request_view = self.window.active_view()

    def run(self, *args: Tuple[Any]) -> None:
        self.request_view = self.window.active_view()
        contents, pos = self.get_request_text_from_selection()
        if contents == "":
            self.log_to_status("Invalid request text: `{}`".format(contents))
            return

        self.log_to_status("Sending request for: `{}`".format(contents))
        dotenv_vars = self._read_dotenv_vars()

        try:
            request = parser.parse(contents, pos, dotenv_vars)
        except Exception as exc:
            print(exc)
            self.log_to_status(
                "Error while parsing REST request. "
                "Please check the console (View > Show Console) "
                "and report the error on "
                "https://github.com/yeraydiazdiaz/sublime-rest-client/issues"
            )
        else:
            if request is None:
                self.log_to_status("No request block detected at position.")
            else:
                self.request_view.assign_syntax("scope:source.http")
                thread = HttpRequestThread(request)
                thread.start()
                self.handle_thread(thread)

    def handle_thread(self, thread: HttpRequestThread) -> None:
        if thread.is_alive():
            dots = "".join("." if j != self._tick % 3 else " " for j in range(3))
            self.log_to_status(f"Waiting for response {dots}")
            self._tick += 1
            sublime.set_timeout_async(lambda: self.handle_thread(thread), 100)
        elif thread.success:
            self.on_success(thread)
        else:
            self.on_error(thread)

    def get_response_view(self) -> sublime.View:
        response_view = self.settings.get("response_view")
        if response_view == "panel":
            view = self.window.create_output_panel(OUTPUT_NAME)
            self.window.run_command("show_panel", {"panel": f"output.{OUTPUT_NAME}"})
        else:
            view = self.window.new_file()
            view.set_name(OUTPUT_NAME)
        return view

    def on_success(self, thread: HttpRequestThread) -> None:
        msg = f"Response received in {thread.elapsed:.3f} seconds"
        self.log_to_status(msg)
        response = thread.get_response()
        response_text = self.get_response_content(
            thread.request, response.status, response.headers, response.data
        )

        response_view = self.get_response_view()
        response_view.run_command("rest_replace_view_text", {"text": response_text})
        self.log_to_status(msg, response_view)

    def on_error(self, thread: HttpRequestThread) -> None:
        msg = f"Error sending request in {thread.elapsed:.3f} seconds"
        self.log_to_status(msg)
        error = thread.get_error()
        error_text = self.get_error_content(thread.request, *error)
        response_view = self.get_response_view()
        response_view.run_command("rest_replace_view_text", {"text": error_text})
        self.log_to_status(msg, response_view)

    def log_to_status(self, msg: str, view: sublime.View = None) -> None:
        """Displays the message in the status bar of the view."""
        view = view or self.request_view
        view.set_status("rest", "REST: {}".format(msg))

    def get_request_text_from_selection(self) -> Tuple[str, int]:
        """Expands the selection to the boundaries of the request."""
        selections = self.request_view.sel()
        pos = selections[0].a
        contents = self.request_view.substr(sublime.Region(0, self.request_view.size()))
        return contents, pos

    def get_response_content(
        self, request: Request, status: int, headers: Dict[str, str], body: str
    ) -> str:
        """Combine request and response elements into a string for the response view."""
        headers_text = "\n".join(
            f"{header}: {value}" for header, value in headers.items()
        )
        http_status = HTTPStatus(status)
        content_type = headers.get("Content-Type")
        if (
            self.settings["format_json"] is True
            and content_type is not None
            and "application/json" in content_type
        ):
            body = self._format_json(body)

        return "\n\n".join(
            [
                f"{request.method} {request.url} {status} {http_status.name}",
                headers_text,
                body,
            ]
        )

    def _format_json(self, body: str) -> str:
        try:
            payload = json.loads(body)
            return json.dumps(
                payload,
                indent=self.settings["format_json_indent"],
                sort_keys=self.settings["format_json_sort_keys"],
                ensure_ascii=False,
            )
        except Exception:
            print("Failed to format JSON payload")
            return body

    def get_error_content(
        self, request: Request, exc: Exception, traceback: str
    ) -> str:
        """Compose error content for the response view."""
        return "\n\n".join(
            [
                f"REST Client: Error on request to {request.url}",
                repr(exc),
                traceback,
            ]
        )

    def _read_dotenv_vars(self) -> Dict[str, Optional[str]]:
        dotenv_file_paths = []
        for folder in self.window.folders():
            path = os.path.join(folder, ".env")
            if os.path.exists(path):
                dotenv_file_paths.append(path)
            for env_file_path in glob(os.path.join(folder, "*.env")):
                dotenv_file_paths.append(env_file_path)

        dotenv_vars = {}
        for dotenv_file_path in dotenv_file_paths:
            dotenv_vars.update(dotenv_values(dotenv_file_path))

        return dotenv_vars


class RestReplaceViewTextCommand(sublime_plugin.TextCommand):
    """Replaces the text in a view.

    Usage:
    >>> view.run_command("rest_replace_view_text", {"text": "Hello, World!"})

    """

    def run(self, edit, text, point=None) -> None:  # type: ignore
        self.view.set_scratch(True)
        self.view.erase(edit, sublime.Region(0, self.view.size()))
        self.view.assign_syntax("scope:source.http-response")
        self.view.insert(edit, 0, text)
        if point is not None:
            self.view.sel().clear()
            self.view.sel().add(sublime.Region(point))
            self.view.sel().clear()
            self.view.sel().add(sublime.Region(point))
