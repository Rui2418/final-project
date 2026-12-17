from datetime import timedelta

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from campus.models import AuditLog, Claim, Department, Item, LeaveRequest, User, Verification


class AccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(username='director', role='admin')
        cls.staff = User.objects.create_user(username='manager', role='staff')
        cls.owner = User.objects.create_user(username='publisher', verified=True)
        cls.student = User.objects.create_user(username='applicant', verified=True)
        cls.other = User.objects.create_user(username='other', verified=True)
        cls.item = Item.objects.create(publisher=cls.owner, title='水杯', kind='found',
                                       category='daily', happened_on=timezone.localdate())
        cls.claim = Claim.objects.create(item=cls.item, applicant=cls.student, evidence='杯底的专属刻字')
        cls.detail = reverse('claim_detail', args=[cls.claim.pk])
        cls.review = reverse('claim_review', args=[cls.claim.pk])
        cls.complete = reverse('claim_complete', args=[cls.claim.pk])
        cls.edit = reverse('user_edit', args=[cls.staff.pk])

    def setUp(self):
        self.manager = Client()
        self.manager.force_login(self.admin)

    def test_evidence_scope(self):
        for user in (self.owner, self.student, self.staff, self.admin):
            self.client.force_login(user)
            response = self.client.get(self.detail)
            self.assertContains(response, self.claim.evidence)
            self.assertIn('no-store', response['Cache-Control'])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.detail).status_code, 404)

    def test_demotion_applies_to_existing_session(self):
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(self.detail), self.claim.evidence)
        self.manager.post(self.edit, {'role': 'student', 'is_active': 'on'})
        self.assertEqual(self.client.get(self.detail).status_code, 404)
        self.assertEqual(self.client.post(self.review, {'decision': 'approve'}).status_code, 403)
        self.claim.refresh_from_db()
        self.assertEqual(self.claim.status, 'pending')

    def test_disable_then_reenable_invalidates_old_sessions(self):
        self.client.force_login(self.staff)
        second = Client()
        second.force_login(self.staff)
        self.manager.post(self.edit, {'role': 'staff'})
        self.assertEqual(self.client.get(self.detail).status_code, 302)
        self.manager.post(self.edit, {'role': 'staff', 'is_active': 'on'})
        self.assertEqual(second.get(self.detail).status_code, 302)
        self.staff.refresh_from_db()
        second.force_login(self.staff)
        self.assertContains(second.get(self.detail), self.claim.evidence)

    def test_self_review_excluded_and_denied(self):
        own = Claim.objects.create(item=self.item, applicant=self.staff, evidence='个人凭证')
        identity = Verification.objects.create(user=self.staff, real_name='甲', campus_id='123456',
                                               department=Department.objects.create(name='工程系'))
        leave = LeaveRequest.objects.create(applicant=self.staff, reason='本人请假',
                                            start_at=timezone.now(), end_at=timezone.now()+timedelta(days=1))
        self.client.force_login(self.staff)
        page = self.client.get(reverse('dashboard'))
        self.assertContains(page, self.detail)
        for key, obj, route in [('claims', own, 'claim_review'), ('verifications', identity, 'verification_review'),
                                ('leaves', leave, 'leave_review')]:
            self.assertNotIn(obj, page.context[key])
            result = self.client.post(reverse(route, args=[obj.pk]), {'decision': 'approve'})
            self.assertEqual(result.status_code, 403)
            obj.refresh_from_db()
            self.assertEqual(obj.status, 'pending')

    def test_handover_blocks_new_claims_and_withdrawal(self):
        self.manager.post(self.review, {'decision': 'approve'})
        page = reverse('item_detail', args=[self.item.pk])
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(page), '提交认领申请')
        self.client.post(reverse('claim_create', args=[self.item.pk]), {'evidence': '足够长度的另一份认领凭证'})
        self.assertEqual(self.item.claims.count(), 1)
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get(page), '撤回发布')
        self.client.post(reverse('item_withdraw', args=[self.item.pk]))
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'open')

    def test_only_applicant_completes_once(self):
        other = Claim.objects.create(item=self.item, applicant=self.other, evidence='另一份申请')
        self.manager.post(self.review, {'decision': 'approve'})
        self.assertNotContains(self.manager.get(reverse('claim_detail', args=[other.pk])), 'value="approve"')
        self.assertEqual(self.manager.post(self.complete).status_code, 404)
        self.client.force_login(self.student)
        self.client.post(self.complete)
        self.client.post(self.complete)
        other.refresh_from_db()
        self.assertEqual(other.status, 'rejected')
        self.assertEqual(AuditLog.objects.filter(action='claim.completed').count(), 1)

    def test_lost_item_cannot_enter_handover(self):
        Item.objects.filter(pk=self.item.pk).update(kind='lost')
        self.manager.post(self.review, {'decision': 'approve'})
        self.claim.refresh_from_db()
        self.assertEqual(self.claim.status, 'pending')
        self.assertNotContains(self.manager.get(self.detail), '保存审核结果')

    def test_withdrawn_claim_navigation(self):
        item_url = reverse('item_detail', args=[self.item.pk])
        link = f'href="{item_url}"'
        self.client.force_login(self.student)
        self.assertContains(self.client.get(self.detail), link)
        self.client.force_login(self.owner)
        self.client.post(reverse('item_withdraw', args=[self.item.pk]))
        self.assertContains(self.client.get(self.detail), link)
        self.assertContains(self.manager.get(self.detail), link)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(item_url).status_code, 404)
        detail = self.client.get(self.detail)
        self.assertContains(detail, '发布者已撤回信息')
        self.assertNotContains(detail, link)
        self.assertContains(detail, '返回我的发布与认领')
        self.assertContains(self.client.get(reverse('mine')), self.detail)
