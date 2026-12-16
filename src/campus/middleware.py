import sqlite3
from ipaddress import ip_address
from django.conf import settings
from django.db import OperationalError
from django.http import HttpResponse
from django.utils.deprecation import MiddlewareMixin


class DatabaseBusyMiddleware(MiddlewareMixin):
    """Handle SQLite contention only after the view's transaction has unwound."""

    def process_exception(self, request, exception):
        if not isinstance(exception, OperationalError):
            return None
        cause = exception.__cause__
        if not isinstance(cause, sqlite3.OperationalError):
            return None
        # Extended SQLite result codes retain the primary code in the low byte.
        code = getattr(cause, 'sqlite_errorcode', 0) & 0xff
        if code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            return None
        return HttpResponse(
            '系统繁忙，请稍后查看最新状态，确认操作未生效后再试。',
            status=503, content_type='text/plain; charset=utf-8',
            headers={'Retry-After': '2', 'Cache-Control': 'no-store'},
        )


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Bundled Nginx overwrites X-Forwarded-For with exactly one IP. The
        # application port must remain private whenever this option is enabled.
        if settings.TRUST_PROXY:
            try:
                request.META['REMOTE_ADDR'] = str(ip_address(request.META.get('HTTP_X_FORWARDED_FOR', '')))
            except ValueError:
                pass
        response = self.get_response(request)
        response['Content-Security-Policy'] = (
            "default-src 'self'; style-src 'self'; script-src 'self'; "
            "img-src 'self' data:; font-src 'self'; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        )
        response['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        if request.user.is_authenticated:
            response['Cache-Control'] = 'private, no-store'
        return response
