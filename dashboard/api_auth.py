from types import SimpleNamespace
from uuid import UUID
from django import forms
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.http import JsonResponse
from . import api_client
from .errors import DashboardError


class ApiLoginForm(forms.Form):
    username = forms.CharField(max_length=150)
    password = forms.CharField(max_length=1024, widget=forms.PasswordInput)


class ApiSessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.MANAGER_API_ENABLED:
            return self.get_response(request)
        request.user = AnonymousUser()
        request.manager_api_error = None
        state = None
        token = request.session.get('manager_api_token')
        if token and request.path not in ('/login/', '/logout/') and not request.path.startswith('/static/'):
            try:
                identity = api_client.call('auth/me/', token=token)
                user = identity['user']
                request.user = SimpleNamespace(pk=UUID(user['user_uuid']), username=user['username'],
                    is_authenticated=True, is_active=True, is_staff=True, is_superuser=False)
                state = api_client.current.set({'token': token, 'cohorts': frozenset(identity['cohorts'])})
            except DashboardError as exc:
                request.manager_api_error = exc
                if exc.status in (401, 403):
                    request.session.flush()
                if request.path.startswith('/api/'):
                    return JsonResponse({'message': str(exc), 'error': exc.code}, status=exc.status)
            except (KeyError, TypeError, ValueError):
                return JsonResponse({'message':'조회 서버의 인증 응답을 확인하지 못했습니다.','error':'api_contract'},status=503)
        try:
            response = self.get_response(request)
            response['Cache-Control'] = 'no-store'
            return response
        finally:
            if state is not None:
                api_client.current.reset(state)
