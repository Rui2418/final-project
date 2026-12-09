from ipaddress import ip_address
from django.conf import settings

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
