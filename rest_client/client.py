import os
from dataclasses import dataclass
from typing import Any, Dict, Optional, Union

import certifi  # type: ignore
import urllib3

from .request import Request


class Manager:
    _default_pool: Optional[Union[urllib3.PoolManager, urllib3.ProxyManager]] = None
    pools_per_host: Dict[str, urllib3.HTTPSConnectionPool] = {}

    @property
    def default_pool(self) -> urllib3.PoolManager:
        assert (
            self._default_pool is not None
        ), "Attempted to access default pool before initialization"
        return self._default_pool

    def configure(self, settings: Dict[str, Any]) -> None:
        proxy_url = self._get_http_proxy_url(settings)
        if proxy_url:
            print(f"Configuring client with proxy URL {proxy_url}")
            self._default_pool = urllib3.ProxyManager(
                proxy_url=proxy_url, cert_reqs="CERT_REQUIRED", ca_certs=certifi.where()
            )
        else:
            self._default_pool = urllib3.PoolManager(
                cert_reqs="CERT_REQUIRED", ca_certs=certifi.where()
            )
        for host_with_port, host_settings in settings.get("host_settings", {}).items():
            kwargs = self._settings_to_kw(host_settings)
            host = host_with_port
            port = None
            if ":" in host_with_port:
                host, port = host_with_port.split(":", maxsplit=1)

            self.pools_per_host[host_with_port] = urllib3.HTTPSConnectionPool(
                host, int(port) if port is not None else None, **kwargs
            )

    def get_pool(
        self, host: str
    ) -> Union[urllib3.HTTPSConnectionPool, urllib3.PoolManager]:
        pool = self.pools_per_host.get(host)
        return pool if pool is not None else self.default_pool

    def _settings_to_kw(self, host_settings: Dict[str, Any]) -> Dict[str, Any]:
        kwargs = {}
        for setting, value in host_settings.items():
            if setting == "disable_ssl_validation" and value:
                kwargs["cert_reqs"] = "CERT_NONE"
        return kwargs

    def _get_http_proxy_url(self, settings: Dict[str, Any]) -> Optional[str]:
        proxy_url = settings.get("proxy_url")
        return proxy_url or os.environ.get("HTTPS_PROXY", os.environ.get("HTTP_PROXY"))


@dataclass
class Response:
    status: int
    headers: Dict[str, str]
    data: str


def _get_pool(
    request: Request,
) -> Union[urllib3.PoolManager, urllib3.HTTPSConnectionPool]:
    if not request.client_cert:
        return manager.get_pool(request.host)

    if not os.path.isfile(request.client_cert):
        raise ValueError(f"Client certificate not found: {request.client_cert}")

    if request.key_file and not os.path.isfile(request.key_file):
        raise ValueError(f"Client key file not found: {request.key_file}")

    # Reuse the default pool's TLS and proxy options, honouring any
    # per-host settings, and add the client certificate for this request.
    pool_options = dict(manager.default_pool.connection_pool_kw)
    host_pool = manager.pools_per_host.get(request.host)
    if host_pool is not None:
        if host_pool.cert_reqs is not None:
            pool_options["cert_reqs"] = host_pool.cert_reqs
        if host_pool.ca_certs is not None:
            pool_options["ca_certs"] = host_pool.ca_certs

    pool_options.update(
        cert_file=request.client_cert,
        key_file=request.key_file,
        key_password=request.key_password,
    )
    return urllib3.PoolManager(**pool_options)


def request(request: Request) -> Response:
    print(f"Requesting {request.method} {request.url}")

    pool = _get_pool(request)
    response = pool.request(
        request.method,
        request.url,
        headers=request.headers,
        body=request.body.encode("utf-8") if request.body is not None else None,
    )
    return Response(
        status=response.status,
        headers=dict(response.headers),
        data=response.data.decode("utf-8"),
    )


manager = Manager()
