"""Run from final with .venv/Scripts/python.exe test/concurrency_smoke.py.

Uses a fresh file-backed SQLite DB, real loopback requests, and separate sessions.
Runs 7 races x 5 rounds, then checks a sustained write lock and resubmission.
"""

import json
import os
import secrets
import sqlite3
import sys
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode


def run_checks(server, path):
    from django.db import connection
    from django.test import Client
    from django.urls import reverse
    from django.utils import timezone
    from campus.models import User, Item, Claim, AuditLog, Department, Verification, LeaveRequest

    def account(name, role='student'):
        return User.objects.create_user(username=name, verified=True, role=role)

    owner = account('owner')
    admins = [account('staff', 'staff'), account('admin', 'admin')]
    students = [account('s' + str(i)) for i in range(6)]
    department = Department.objects.create(name='test')

    def session(user):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        assert client.get('/login/', HTTP_HOST='127.0.0.1').status_code == 302
        assert client.get('/', HTTP_HOST='127.0.0.1').status_code == 200
        return {
            'Cookie': '; '.join(k + '=' + cookie.value for k, cookie in client.cookies.items()),
            'X-CSRFToken': client.cookies['csrftoken'].value,
            'Content-Type': 'application/x-www-form-urlencoded',
        }

    cookies = {user.pk: [session(user) for i in range(2)] for user in [owner, *admins, *students]}
    results = {}

    def race(name, jobs):
        barrier = threading.Barrier(len(jobs))

        def send(pair):
            i, (user, route, pk, data) = pair
            http = HTTPConnection(*server.server_address, timeout=30)
            url = reverse(route, args=[pk] if pk else [])
            http.connect()
            barrier.wait(timeout=8)
            started = time.perf_counter()
            http.request('POST', url, urlencode(data or {}), cookies[user.pk][i % 2])
            response = http.getresponse()
            body = response.read()
            http.close()
            return (
                str(response.status) + (' locked' if b'database is locked' in body else ''),
                round((time.perf_counter() - started) * 1000),
            )

        with ThreadPoolExecutor(len(jobs)) as pool:
            out = list(pool.map(send, enumerate(jobs)))
        stats = results.setdefault(name, {'codes': Counter(), 'rounds': 0, 'max_ms': 0, 'bad_state': 0})
        stats['codes'].update(x for x, _ in out)
        stats['rounds'] += 1
        stats['max_ms'] = max(stats['max_ms'], max(ms for _, ms in out))
        return stats

    def item():
        return Item.objects.create(
            title='Test',
            location='here',
            publisher=owner,
            kind='found',
            category='daily',
            happened_on=timezone.localdate(),
        )

    def claim(obj, i=0, status='pending'):
        return Claim.objects.create(
            item=obj, applicant=students[i], evidence='test evidence content', status=status
        )

    def logs(action, objects):
        return AuditLog.objects.filter(
            action=action, target__in=[str(obj.pk) for obj in objects]
        ).count()

    def check(stats, ok):
        if not ok:
            stats['bad_state'] += 1

    approve = {'decision': 'approve'}

    def review(user, record):
        return (user, 'claim_review', record.pk, approve)

    def submit(user, obj):
        return (user, 'claim_create', obj.pk, {'evidence': 'unique private evidence'})

    for n in range(5):

        obj = item()
        stats = race('duplicate claim', [submit(students[0], obj)] * 2)
        rows = list(obj.claims.all())
        check(stats, len(rows) == logs('claim.created', rows) == 1)

        obj = item()
        stats = race('six applicants', [submit(user, obj) for user in students])
        rows = list(obj.claims.all())
        check(stats, len(rows) == logs('claim.created', rows) == 6)

        obj = item()
        claims = [claim(obj, i) for i in range(2)]
        stats = race(
            'competing approvals', [review(user, record) for user, record in zip(admins, claims)]
        )
        check(
            stats,
            sorted(obj.claims.values_list('status', flat=True)) == ['approved', 'pending']
            and logs('claim.approved', claims) == 1,
        )

        obj = item()
        record = claim(obj)
        stats = race(
            'withdraw vs approve', [(owner, 'item_withdraw', obj.pk, {}), review(admins[0], record)]
        )
        obj.refresh_from_db()
        record.refresh_from_db()
        check(
            stats,
            (obj.status, record.status, logs('item.withdrawn', [obj]), logs('claim.approved', [record]))
            in [('open', 'approved', 0, 1), ('withdrawn', 'rejected', 1, 0)],
        )

        obj = item()
        record = claim(obj, status='approved')
        pending = claim(obj, 1)
        stats = race('double completion', [(students[0], 'claim_complete', record.pk, {})] * 2)
        obj.refresh_from_db()
        record.refresh_from_db()
        pending.refresh_from_db()
        check(
            stats,
            (obj.status, record.status, pending.status, logs('claim.completed', [record]))
            == ('returned', 'completed', 'rejected', 1),
        )
        identities = [
            Verification.objects.create(
                user=User.objects.create_user(username=f'new{n}{i}'),
                department=department,
                campus_id=str(9876500 + n),
                real_name='test',
            )
            for i in range(2)
        ]
        stats = race(
            'same campus id',
            [
                (user, 'verification_review', identity.pk, approve)
                for user, identity in zip(admins, identities)
            ],
        )
        for identity in identities:
            identity.refresh_from_db()
        check(
            stats,
            sorted((identity.status, identity.user.verified) for identity in identities)
            == [('approved', True), ('pending', False)]
            and logs('verification.approved', identities) == 1,
        )
        leave = LeaveRequest.objects.create(
            applicant=students[0],
            reason='test',
            start_at=timezone.now(),
            end_at=timezone.now() + timedelta(hours=1),
        )
        stats = race(
            'leave conflicting decisions',
            [
                (admins[0], 'leave_review', leave.pk, approve),
                (admins[1], 'leave_review', leave.pk, {'decision': 'reject', 'note': 'declined'}),
            ],
        )
        leave.refresh_from_db()
        check(
            stats,
            leave.status in ['approved', 'rejected']
            and logs('leave.' + leave.status, [leave]) == 1
            and logs('leave.approved', [leave]) + logs('leave.rejected', [leave]) == 1,
        )
        print('round', n + 1)
    with connection.cursor() as cur:
        assert cur.execute('pragma integrity_check').fetchall() == [('ok',)]
        assert not cur.execute('pragma foreign_key_check').fetchall()
    print(json.dumps(results))

    assert all(not stats['bad_state'] and set(stats['codes']) == {'302'} for stats in results.values())

    obj = item()
    lock = sqlite3.connect(path)
    try:
        lock.execute('BEGIN IMMEDIATE')

        def request(method, url, user, data=None):
            http = HTTPConnection(*server.server_address, timeout=15)
            http.request(method, url, urlencode(data or {}), cookies[user.pk][0])
            response = http.getresponse()
            body = response.read()
            http.close()
            print(method, url, response.status, response.getheader('Retry-After'))
            return response.status, response.getheader('Retry-After'), body

        assert request('GET', reverse('department_edit', args=[department.pk]), admins[1])[0] == 200
        url = reverse('claim_create', args=[obj.pk])
        payload = {'evidence': 'some evidence here'}
        start = time.perf_counter()
        code, retry, body = request('POST', url, students[0], payload)
        print('blocked seconds', round(time.perf_counter() - start, 2))
        assert (
            (code, retry) == (503, '2') and b'OperationalError' not in body and not obj.claims.exists()
        )
    finally:
        lock.rollback()
        lock.close()
    assert request('POST', url, students[0], payload)[0] == 302
    assert obj.claims.count() == logs('claim.created', list(obj.claims.all())) == 1
    print('busy rollback + manual resubmit PASS')


def main():
    if not __debug__:
        raise RuntimeError('Run without -O so test assertions are enabled.')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'race.sqlite3'
        os.environ.update(
            DJANGO_SETTINGS_MODULE='config.settings',
            DJANGO_DB_PATH=str(path),
            DJANGO_SECRET_KEY=secrets.token_urlsafe(48),
            DJANGO_DEBUG='true',
            DJANGO_ALLOWED_HOSTS='127.0.0.1',
        )
        import django

        django.setup()
        from django.core.management import call_command
        from django.core.servers.basehttp import ThreadedWSGIServer, WSGIRequestHandler
        from django.core.wsgi import get_wsgi_application
        from django.db import connection, connections

        if Path(connection.settings_dict['NAME']) != path or path.exists():
            raise RuntimeError('Expected an empty temporary database')
        try:
            call_command('migrate', verbosity=0)
            with ThreadedWSGIServer(('127.0.0.1', 0), WSGIRequestHandler) as server:
                server.set_app(get_wsgi_application())
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    run_checks(server, path)
                finally:
                    server.shutdown()
                    thread.join()
        finally:
            connections.close_all()


if __name__ == '__main__':
    main()
