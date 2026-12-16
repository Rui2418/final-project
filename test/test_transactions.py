import sqlite3
from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from campus.models import AuditLog, Claim, Item, User
from campus.services import audit


def fail_after_audit(request, action, target):
    # Exercise rollback after both business and audit writes have succeeded.
    audit(request, action, target)
    cause = sqlite3.OperationalError('database is locked')
    cause.sqlite_errorcode = sqlite3.SQLITE_BUSY
    raise OperationalError('database is locked') from cause


class TransactionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(username='owner', verified=True)
        cls.student = User.objects.create_user(username='student', verified=True)
        cls.staff = User.objects.create_user(username='worker', role='staff')
        cls.item = Item.objects.create(
            publisher=cls.owner,
            title='蓝色雨伞',
            kind='found',
            category='daily',
            happened_on=timezone.localdate(),
        )
        cls.url = reverse('claim_create', args=[cls.item.pk])
        cls.data = {'evidence': '雨伞柄内侧有一个白色小标记'}

    def setUp(self):
        self.client.force_login(self.student)

    def test_busy_rolls_back_and_allows_manual_retry(self):
        with patch('campus.views.audit', side_effect=fail_after_audit):
            response = self.client.post(self.url, self.data)
        self.assertContains(response, '系统繁忙', status_code=503)
        self.assertNotContains(response, 'database is locked', status_code=503)
        self.assertEqual(response['Retry-After'], '2')
        self.assertFalse(Claim.objects.exists())
        self.assertFalse(AuditLog.objects.filter(action='claim.created').exists())
        self.client.post(self.url, self.data)
        self.client.post(self.url, self.data)
        claim = Claim.objects.get()
        self.assertEqual(AuditLog.objects.get(action='claim.created').target, str(claim.pk))

    def test_completion_failure_restores_other_applications(self):
        approved = Claim.objects.create(
            item=self.item, applicant=self.student, status='approved', **self.data
        )
        pending = Claim.objects.create(item=self.item, applicant=self.staff, **self.data)
        with patch('campus.views.audit', side_effect=fail_after_audit):
            response = self.client.post(reverse('claim_complete', args=[approved.pk]))
        self.assertEqual(response.status_code, 503)
        self.item.refresh_from_db()
        approved.refresh_from_db()
        pending.refresh_from_db()
        self.assertEqual(
            (self.item.status, approved.status, pending.status), ('open', 'approved', 'pending')
        )
        self.assertEqual(pending.review_note, '')
        self.assertFalse(AuditLog.objects.filter(action='claim.completed').exists())

    def test_unrelated_database_errors_are_not_classified_as_busy(self):
        with patch('campus.views.audit', side_effect=OperationalError('unrelated error')):
            with self.assertRaisesMessage(OperationalError, 'unrelated error'):
                self.client.post(self.url, self.data)
        self.assertFalse(Claim.objects.exists())

    def test_second_review_cannot_overwrite_first_decision(self):
        claim = Claim.objects.create(item=self.item, applicant=self.student, **self.data)
        self.client.force_login(self.staff)
        url = reverse('claim_review', args=[claim.pk])
        self.client.post(url, {'decision': 'reject', 'note': '凭证不足'})
        self.client.post(url, {'decision': 'approve'})
        claim.refresh_from_db()
        self.assertEqual((claim.status, claim.review_note), ('rejected', '凭证不足'))
        self.assertEqual(AuditLog.objects.get(target=str(claim.pk)).action, 'claim.rejected')
