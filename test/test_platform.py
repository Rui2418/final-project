from datetime import timedelta
from django.contrib.auth.hashers import check_password
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from campus.models import AuditLog, Claim, Department, Item, LeaveRequest, LoginThrottle, Notice, User, Verification

class PlatformTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.department = Department.objects.create(name='计算机学院')
        cls.password = 'TestCampus2026!'
        cls.student = User.objects.create_user(username='alice', password=cls.password, display_name='甲同学', verified=True)
        cls.other = User.objects.create_user(username='bob', password=cls.password, display_name='乙同学', verified=True)
        cls.newcomer = User.objects.create_user(username='new', password=cls.password)
        cls.staff = User.objects.create_user(username='staff', password=cls.password, role='staff', verified=True)
        cls.admin = User.objects.create_user(username='admin', password=cls.password, role='admin', verified=True)
        cls.item = Item.objects.create(publisher=cls.other, title='绿色保温杯', kind='found', category='daily',
                                      description='保温杯有独特标记', location='图书馆', happened_on=timezone.localdate())

    def sign_in(self, user=None):
        self.client.force_login(user or self.student)

    def claim(self, **extra):
        return Claim.objects.create(item=self.item, applicant=self.student, evidence='独特的私密标记ABCDEFGHI', **extra)

    def test_F01_home_public(self):
        self.assertContains(self.client.get('/'), '绿色保温杯')

    def test_F02_search_title(self):
        self.assertContains(self.client.get('/', {'q': '保温杯'}), '绿色保温杯')
        self.assertNotContains(self.client.get('/', {'q': '不存在'}), '绿色保温杯')

    def test_F03_filter_kind(self):
        self.assertNotContains(self.client.get('/', {'kind': 'lost'}), '绿色保温杯')

    def test_F04_filter_category(self):
        self.assertNotContains(self.client.get('/', {'category': 'digital'}), '绿色保温杯')

    def test_F05_item_detail(self):
        self.assertContains(self.client.get(reverse('item_detail', args=[self.item.pk])), '保温杯有独特标记')

    def test_F06_login(self):
        self.assertRedirects(self.client.post('/login/', {'username': 'alice', 'password': self.password}), '/')
        self.assertTrue(AuditLog.objects.filter(action='login.success').exists())

    def test_F07_logout(self):
        self.sign_in()
        self.assertRedirects(self.client.post('/logout/'), '/')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_F08_registration(self):
        self.client.post('/register/', {'username': 'newstudent', 'display_name': '新同学', 'password1': self.password, 'password2': self.password})
        obj = User.objects.get(username='newstudent')
        self.assertEqual(obj.role, 'student')
        self.assertFalse(obj.verified)

    def test_F09_create_item(self):
        self.sign_in()
        self.client.post('/items/new/', {'title': '课本', 'kind': 'found', 'category': 'book', 'description': '一本课本', 'location': '教室', 'happened_on': timezone.localdate()})
        self.assertTrue(Item.objects.filter(title='课本', publisher=self.student).exists())

    def test_F10_future_date_rejected(self):
        self.sign_in()
        self.client.post('/items/new/', {'title': '未来物品', 'kind': 'found', 'category': 'book', 'description': '描述', 'location': '教室', 'happened_on': timezone.localdate() + timedelta(days=1)})
        self.assertFalse(Item.objects.filter(title='未来物品').exists())

    def test_F11_withdraw(self):
        self.sign_in(self.other)
        self.client.post(reverse('item_withdraw', args=[self.item.pk]))
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'withdrawn')

    def test_F12_submit_claim(self):
        self.sign_in()
        self.client.post(reverse('claim_create', args=[self.item.pk]), {'evidence': '杯底有三角形标记以及一处小划痕'})
        self.assertEqual(Claim.objects.get().status, 'pending')

    def test_F13_duplicate_claim_rejected(self):
        self.claim()
        self.sign_in()
        self.client.post(reverse('claim_create', args=[self.item.pk]), {'evidence': '重复提交的认领证据超过十个字'})
        self.assertEqual(Claim.objects.count(), 1)

    def test_F14_approve_claim(self):
        obj = self.claim()
        self.sign_in(self.staff)
        self.client.post(reverse('claim_review', args=[obj.pk]), {'decision': 'approve', 'note': '线下核验一致'})
        obj.refresh_from_db()
        self.assertEqual(obj.status, 'approved')

    def test_F15_reject_requires_reason(self):
        obj = self.claim()
        self.sign_in(self.staff)
        response = self.client.post(reverse('claim_review', args=[obj.pk]), {'decision': 'reject'})
        self.assertContains(response, '驳回时请填写原因')
        obj.refresh_from_db()
        self.assertEqual(obj.status, 'pending')

    def test_F16_complete_claim(self):
        obj = self.claim(status='approved')
        self.sign_in()
        self.client.post(reverse('claim_complete', args=[obj.pk]))
        obj.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual((obj.status, self.item.status), ('completed', 'returned'))

    def test_F17_verification_submit(self):
        self.sign_in(self.newcomer)
        self.client.post('/verification/', {'real_name': '新同学', 'campus_id': '20260001', 'department': self.department.pk})
        self.assertEqual(Verification.objects.get().status, 'pending')

    def test_F18_verification_approve(self):
        obj = Verification.objects.create(user=self.newcomer, real_name='新同学', campus_id='20260001', department=self.department)
        self.sign_in(self.staff)
        self.client.post(reverse('verification_review', args=[obj.pk]), {'decision': 'approve'})
        self.newcomer.refresh_from_db()
        self.assertTrue(self.newcomer.verified)

    def test_F19_notice_publish(self):
        self.sign_in(self.staff)
        self.client.post('/notices/new/', {'title': '领取指引', 'content': '工作日领取'})
        self.assertContains(self.client.get('/notices/'), '工作日领取')

    def test_F20_notice_withdraw(self):
        obj = Notice.objects.create(title='撤回公告', content='内容', author=self.staff)
        self.sign_in(self.staff)
        self.client.post(reverse('notice_withdraw', args=[obj.pk]))
        self.assertNotContains(self.client.get('/notices/'), '撤回公告')

    def test_F21_create_department(self):
        self.sign_in(self.admin)
        self.client.post('/organization/', {'name': '志愿者协会', 'location': '活动中心'})
        self.assertTrue(Department.objects.filter(name='志愿者协会').exists())

    def test_F22_role_change_audited(self):
        self.sign_in(self.admin)
        self.client.post(reverse('user_edit', args=[self.newcomer.pk]), {'role': 'staff', 'department': self.department.pk, 'is_active': 'on'})
        self.newcomer.refresh_from_db()
        self.assertEqual(self.newcomer.role, 'staff')
        self.assertTrue(AuditLog.objects.filter(action='user.permissions_changed').exists())

    def test_F23_leave_submit(self):
        self.sign_in()
        self.client.post('/leaves/', {'reason': '前往服务站领取', 'start_at': '2026-12-10T10:00', 'end_at': '2026-12-10T11:00'})
        self.assertEqual(LeaveRequest.objects.get().status, 'pending')

    def test_F24_leave_review(self):
        obj = LeaveRequest.objects.create(applicant=self.student, reason='领取', start_at=timezone.now(), end_at=timezone.now()+timedelta(hours=1))
        self.sign_in(self.staff)
        self.client.post(reverse('leave_review', args=[obj.pk]), {'decision': 'approve'})
        obj.refresh_from_db()
        self.assertEqual(obj.status, 'approved')

    def test_F25_password_change(self):
        self.sign_in()
        self.client.post('/password/', {'old_password': self.password, 'new_password1': 'AnotherCampus456!', 'new_password2': 'AnotherCampus456!'})
        self.student.refresh_from_db()
        self.assertTrue(check_password('AnotherCampus456!', self.student.password))

    def test_F26_mine_scoped(self):
        self.sign_in()
        self.assertNotContains(self.client.get('/mine/'), '绿色保温杯')

    def test_F27_manager_pages_render(self):
        self.sign_in(self.admin)
        for url in ['/workspace/', '/organization/', '/audit/', '/leaves/', '/verification/', '/mine/']:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_S01_horizontal_claim_access(self):
        obj = self.claim()
        self.sign_in(self.newcomer)
        response = self.client.get(reverse('claim_detail', args=[obj.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertNotContains(response, obj.evidence, status_code=404)

    def test_S02_vertical_privilege(self):
        self.sign_in()
        for url in ['/workspace/', '/organization/', '/audit/', '/notices/new/']:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_S03_injection_search(self):
        self.assertEqual(self.client.get('/', {'q': "' OR 1=1 --"}).status_code, 200)
        self.assertEqual(Item.objects.count(), 1)
        self.assertEqual(self.client.post('/login/', {'username': "' OR 1=1 --", 'password': 'anything'}).status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_S04_stored_xss(self):
        self.item.description = '<script>alert(1)</script>'
        self.item.save()
        response = self.client.get(reverse('item_detail', args=[self.item.pk]))
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertIn("script-src 'self'", response['Content-Security-Policy'])

    def test_S05_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.student)
        self.assertEqual(client.post('/logout/').status_code, 403)
        self.assertEqual(client.post('/login/', {'username': 'alice', 'password': self.password}).status_code, 403)

    def test_S06_lockout(self):
        for _ in range(5):
            self.client.post('/login/', {'username': 'alice', 'password': 'wrong'})
        self.assertTrue(LoginThrottle.objects.filter(locked_until__gt=timezone.now()).exists())
        self.client.post('/login/', {'username': 'alice', 'password': self.password})
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_S07_illegal_transition(self):
        obj = self.claim()
        self.sign_in()
        self.client.post(reverse('claim_complete', args=[obj.pk]))
        obj.refresh_from_db()
        self.assertEqual(obj.status, 'pending')

    def test_S08_self_review(self):
        obj = Claim.objects.create(item=self.item, applicant=self.staff, evidence='服务人员自己的认领证据')
        self.sign_in(self.staff)
        self.assertEqual(self.client.post(reverse('claim_review', args=[obj.pk]), {'decision': 'approve'}).status_code, 403)

    def test_S09_second_approval(self):
        self.claim(status='approved')
        other = Claim.objects.create(item=self.item, applicant=self.newcomer, evidence='另一个人的申请证据')
        self.sign_in(self.staff)
        self.client.post(reverse('claim_review', args=[other.pk]), {'decision': 'approve'})
        other.refresh_from_db()
        self.assertEqual(other.status, 'pending')

    def test_S10_registration_no_privilege_escalation(self):
        self.client.post('/register/', {'username': 'attacker', 'display_name': '测试用户', 'password1': self.password, 'password2': self.password, 'role': 'admin', 'verified': True, 'is_superuser': True})
        obj = User.objects.get(username='attacker')
        self.assertEqual(obj.role, 'student')
        self.assertFalse(obj.verified or obj.is_superuser)

    def test_S11_public_evidence_hidden(self):
        obj = self.claim()
        response = self.client.get(reverse('item_detail', args=[self.item.pk]))
        self.assertNotContains(response, obj.evidence)

    def test_S12_unverified_publish_blocked(self):
        self.sign_in(self.newcomer)
        self.assertRedirects(self.client.get('/items/new/'), '/verification/')

    def test_S13_wrong_owner_withdraw(self):
        self.sign_in()
        self.assertEqual(self.client.post(reverse('item_withdraw', args=[self.item.pk])).status_code, 404)

    def test_S14_get_does_not_mutate(self):
        self.sign_in()
        self.assertEqual(self.client.get('/logout/').status_code, 405)

    def test_S15_duplicate_campus_id(self):
        Verification.objects.create(user=self.other, real_name='乙', campus_id='20260001', department=self.department, status='approved')
        obj = Verification.objects.create(user=self.newcomer, real_name='新', campus_id='20260001', department=self.department)
        self.sign_in(self.staff)
        self.client.post(reverse('verification_review', args=[obj.pk]), {'decision': 'approve'})
        obj.refresh_from_db()
        self.newcomer.refresh_from_db()
        self.assertEqual(obj.status, 'pending')
        self.assertFalse(self.newcomer.verified)

    def test_S16_leave_privacy_and_self_review(self):
        obj = LeaveRequest.objects.create(applicant=self.staff, reason='私密请假事由', start_at=timezone.now(), end_at=timezone.now()+timedelta(hours=1))
        self.sign_in()
        self.assertNotContains(self.client.get('/leaves/'), '私密请假事由')
        self.sign_in(self.staff)
        self.assertEqual(self.client.post(reverse('leave_review', args=[obj.pk]), {'decision': 'approve'}).status_code, 403)

    def test_S17_audit_omits_evidence(self):
        self.sign_in()
        evidence = '私密证据密码不能进入日志XYZ'
        self.client.post(reverse('claim_create', args=[self.item.pk]), {'evidence': evidence})
        self.assertTrue(AuditLog.objects.filter(action='claim.created').exists())
        self.assertFalse(AuditLog.objects.filter(target__contains=evidence).exists())

    def test_S18_untrusted_forwarded_ip_ignored(self):
        self.client.post('/login/', {'username': 'alice', 'password': 'wrong'}, HTTP_X_FORWARDED_FOR='203.0.113.9')
        self.assertEqual(AuditLog.objects.get(action='login.failed').ip, '127.0.0.1')

    @override_settings(TRUST_PROXY=True)
    def test_S19_trusted_proxy_client_ip(self):
        self.client.post('/login/', {'username': 'alice', 'password': 'wrong'}, HTTP_X_FORWARDED_FOR='203.0.113.9')
        self.assertEqual(AuditLog.objects.get(action='login.failed').ip, '203.0.113.9')
