"""Server-side HTTPS client. Tokens stay in local server sessions, never browser JS."""
from contextvars import ContextVar
from hashlib import sha256
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler
import ssl

from django.conf import settings
from .errors import DashboardError

current = ContextVar('manager_api_context', default=None)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def call(path, *, token=None, data=None, params=None):
    base = settings.MANAGER_API_URL.rstrip('/')
    parsed = urlsplit(base)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment or parsed.port not in (None, 443)):
        raise DashboardError('HTTPS API 주소 설정을 확인해 주세요.', 'api_configuration', 503)
    if path not in ('auth/login/', 'auth/me/', 'cohorts/', 'progress/', 'accounts/', 'accounts/credentials/'):
        raise ValueError('Unknown manager API operation')
    if token is None and current.get():
        token = current.get()['token']
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    payload = None
    if data is not None:
        headers['Content-Type'] = 'application/json'
        payload = json.dumps(data).encode()
    url = base + '/api/v1/' + path
    if params:
        url += '?' + urlencode(params, doseq=True)
    try:
        opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))
        with opener.open(Request(url, data=payload, headers=headers), timeout=15) as response:
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError('Oversized API response')
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError('Invalid API response')
            return result
    except HTTPError as exc:
        if exc.code == 401:
            raise DashboardError('아이디·비밀번호를 확인하거나 다시 로그인해 주세요.', 'authentication_required', 401) from None
        if exc.code == 403:
            raise DashboardError('이 기수를 조회할 권한이 없습니다.', 'forbidden', 403) from None
        if exc.code == 429:
            raise DashboardError('요청이 많습니다. 잠시 뒤 다시 시도해 주세요.', 'rate_limited', 429) from None
        if exc.code in (400, 409):
            raise DashboardError('계정 생성 요청·기수 상태를 확인하세요. 중단된 작업은 같은 요청으로 이어서 진행하세요.', 'request_conflict', exc.code) from None
        raise DashboardError('조회 서버 응답을 확인하지 못했습니다.', 'api_unavailable', 503) from None
    except (URLError, OSError, ValueError):
        raise DashboardError('조회 서버에 연결하지 못했습니다. HTTPS 주소와 연결 상태를 확인해 주세요.', 'api_unavailable', 503) from None


def context():
    value = current.get()
    if not value:
        raise DashboardError('다시 로그인해 주세요.', 'authentication_required', 401)
    return value


def cache_partition():
    value = context()
    return sha256((value['token'] + '|' + ','.join(sorted(value['cohorts']))).encode()).hexdigest()
