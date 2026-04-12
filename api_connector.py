"""
Gnani AI Agent — API Connector
================================
Static utility class for managing REST API integrations.
Saves endpoints to database, tests connectivity, and fetches data as DataFrames.

Security: SSRF protection blocks private IPs and dangerous hostnames.
"""
import requests
import json
import time
import socket
import logging
from urllib.parse import urlparse

import pandas as pd
import database as db
from config import API_TIMEOUT_SECONDS, BLOCKED_IP_PREFIXES, BLOCKED_HOSTNAMES

logger = logging.getLogger(__name__)


class SSRFProtectionError(Exception):
    """Raised when a URL targets a blocked/private network."""
    pass


class APIConnector:
    """
    All methods are static — no instance state needed.
    Endpoints are persisted in SQLite via database.py.
    """

    @staticmethod
    def validate_url(url: str) -> None:
        """
        Validate a URL for SSRF protection.
        Blocks private IPs, loopback, link-local, and known metadata endpoints.
        Raises SSRFProtectionError if the URL is dangerous.
        """
        if not url:
            raise SSRFProtectionError("URL cannot be empty.")

        parsed = urlparse(url)

        # Must be http or https
        if parsed.scheme not in ('http', 'https'):
            raise SSRFProtectionError(
                f"Only http:// and https:// URLs are allowed. Got: {parsed.scheme}://"
            )

        hostname = parsed.hostname or ""
        hostname_lower = hostname.lower()

        # Block known dangerous hostnames
        for blocked in BLOCKED_HOSTNAMES:
            if hostname_lower == blocked or hostname_lower.endswith(f".{blocked}"):
                raise SSRFProtectionError(
                    f"Blocked hostname: '{hostname}'. Internal/metadata endpoints are not allowed."
                )

        # Resolve hostname to IP and check
        try:
            resolved_ips = socket.getaddrinfo(hostname, parsed.port or 80)
            for _, _, _, _, sockaddr in resolved_ips:
                ip = sockaddr[0]
                for prefix in BLOCKED_IP_PREFIXES:
                    if ip.startswith(prefix):
                        raise SSRFProtectionError(
                            f"Blocked: '{hostname}' resolves to private IP {ip}. "
                            f"Internal network access is not allowed."
                        )
                # Also block IPv6 loopback
                if ip == "::1":
                    raise SSRFProtectionError(
                        f"Blocked: '{hostname}' resolves to IPv6 loopback (::1)."
                    )
        except socket.gaierror:
            raise SSRFProtectionError(
                f"DNS resolution failed for '{hostname}'. Check the URL."
            )

    @staticmethod
    def save_endpoint(name, url, method='GET', headers=None, params=None,
                      auth_type=None, auth_value=None, json_path=None):
        """Register a new API endpoint in the database (validates URL first)."""
        # Validate URL before saving
        APIConnector.validate_url(url)

        db.save_api_endpoint(
            name=name,
            url=url,
            method=method,
            headers=headers or {},
            params=params or {},
            auth_type=auth_type,
            auth_value=auth_value,
            json_path=json_path,
        )

    @staticmethod
    def _build_request_kwargs(endpoint: dict) -> dict:
        """Build requests kwargs from an endpoint config dict."""
        headers = endpoint.get('headers', {})
        if isinstance(headers, str):
            headers = json.loads(headers)

        params = endpoint.get('params', {})
        if isinstance(params, str):
            params = json.loads(params)

        auth_type = endpoint.get('auth_type', '')
        auth_value = endpoint.get('auth_value', '')

        if auth_type and auth_type.lower() == 'bearer' and auth_value:
            headers['Authorization'] = f'Bearer {auth_value}'
        elif auth_type and auth_type.lower() == 'api_key' and auth_value:
            headers['x-api-key'] = auth_value

        kwargs = {
            'url': endpoint['url'],
            'method': endpoint.get('method', 'GET'),
            'headers': headers,
            'params': params if params else None,
            'timeout': API_TIMEOUT_SECONDS,
        }

        # Basic auth
        if auth_type and auth_type.lower() == 'basic' and auth_value and ':' in auth_value:
            user, pwd = auth_value.split(':', 1)
            kwargs['auth'] = (user, pwd)

        return kwargs

    @staticmethod
    def test_connection(endpoint: dict) -> dict:
        """Test an API endpoint and return status info."""
        try:
            # SSRF check before making the request
            APIConnector.validate_url(endpoint['url'])

            kwargs = APIConnector._build_request_kwargs(endpoint)
            start = time.time()
            response = requests.request(**kwargs)
            elapsed_ms = round((time.time() - start) * 1000)

            return {
                'success': response.ok,
                'status_code': response.status_code,
                'response_time_ms': elapsed_ms,
                'content_type': response.headers.get('Content-Type', ''),
            }
        except SSRFProtectionError as e:
            return {'success': False, 'error': f'🛡️ Security: {e}'}
        except requests.exceptions.Timeout:
            return {'success': False, 'error': f'Connection timed out ({API_TIMEOUT_SECONDS}s)'}
        except requests.exceptions.ConnectionError:
            return {'success': False, 'error': 'Connection refused / DNS failure'}
        except Exception as e:
            logger.error(f"API test failed: {e}")
            return {'success': False, 'error': str(e)}

    @staticmethod
    def fetch_data(endpoint: dict) -> pd.DataFrame:
        """Fetch data from an API endpoint and return as DataFrame."""
        # SSRF check before making the request
        APIConnector.validate_url(endpoint['url'])

        kwargs = APIConnector._build_request_kwargs(endpoint)
        response = requests.request(**kwargs)
        response.raise_for_status()

        data = response.json()

        # JSON path extraction (dot-notation, e.g. 'data.results')
        json_path = endpoint.get('json_path', '')
        if json_path:
            keys = json_path.split('.')
            target = data
            for k in keys:
                if isinstance(target, dict) and k in target:
                    target = target[k]
                elif isinstance(target, list) and k.isdigit():
                    target = target[int(k)]
                else:
                    raise ValueError(f"JSON path '{json_path}' not found in response.")
            data = target

        # Convert to DataFrame
        if isinstance(data, list):
            df = pd.json_normalize(data)
        elif isinstance(data, dict):
            df = pd.json_normalize([data])
        else:
            raise ValueError(f"Unexpected response type: {type(data).__name__}")

        # Log the task
        db.log_task(f"API Pull: {endpoint.get('name', 'unknown')}", "success",
                    f"Fetched {len(df)} rows from {endpoint['url']}")
        return df
