import hashlib
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from .models import AuditLog, LoginThrottle

def audit(request, action, target=''):
    # Never log passwords, campus IDs, claim evidence or form payloads.
    return AuditLog.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        action=action, target=str(target)[:100], ip=request.META.get('REMOTE_ADDR') or None,
    )

def throttle_keys(request, username):
    return [hashlib.sha256(s.encode()).hexdigest() for s in [
        'account:' + username.casefold(), 'ip:' + request.META.get('REMOTE_ADDR', ''),
    ]]

def is_locked(keys):
    return LoginThrottle.objects.filter(key__in=keys, locked_until__gt=timezone.now()).exists()

@transaction.atomic
def login_failed(keys):
    now = timezone.now()
    for key in keys:
        obj, _ = LoginThrottle.objects.select_for_update().get_or_create(key=key)
        if obj.updated_at < now - timedelta(minutes=10):
            obj.failures = 0
        obj.failures += 1
        if obj.failures >= 5:
            obj.locked_until = now + timedelta(minutes=10)
        obj.save()
