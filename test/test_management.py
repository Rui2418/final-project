from django.test import Client, TestCase
from django.urls import reverse

from campus.models import AuditLog, Department, Notice, User, Verification


class ManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(username='director', role='admin')
        cls.staff = User.objects.create_user(username='owner', role='staff')
        cls.peer = User.objects.create_user(username='peer', role='staff')
        cls.student = User.objects.create_user(username='learner')
        cls.org = Department.objects.create(name='工程学院', location='东楼')
        cls.notice = Notice.objects.create(title='原标题', content='原文', author=cls.staff)
        cls.edit = reverse('department_edit', args=[cls.org.pk])
        cls.delete = reverse('department_delete', args=[cls.org.pk])
        cls.update = reverse('notice_edit', args=[cls.notice.pk])

    def setUp(self):
        self.client.force_login(self.admin)

    def test_search_and_edit(self):
        Department.objects.create(name='文学院')
        for query in ('工程', '东楼'):
            page = self.client.get(reverse('organization'), {'q': query})
            self.assertContains(page, self.edit)
            self.assertContains(page, self.delete)
            self.assertNotContains(page, '文学院')
        self.assertContains(self.client.get(self.edit), '工程学院')
        self.student.department = self.org
        self.student.save()
        response = self.client.post(self.edit, {'name': '理学院', 'location': '南楼'})
        self.assertRedirects(response, reverse('organization'))
        self.student.refresh_from_db()
        self.assertEqual(self.student.department.name, '理学院')
        self.assertEqual(self.student.department.location, '南楼')
        self.assertTrue(AuditLog.objects.filter(action='department.updated', actor=self.admin).exists())

    def test_duplicate_name(self):
        Department.objects.create(name='文学院')
        response = self.client.post(self.edit, {'name': '文学院'})
        self.assertIn('name', response.context['form'].errors)
        self.org.refresh_from_db()
        self.assertEqual(self.org.name, '工程学院')
        self.assertFalse(AuditLog.objects.filter(action='department.updated').exists())

    def test_delete_empty(self):
        self.assertEqual(self.client.get(self.delete).status_code, 200)
        self.assertRedirects(self.client.post(self.delete), reverse('organization'))
        self.assertFalse(Department.objects.filter(pk=self.org.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action='department.deleted', target=str(self.org.pk)).exists())
        self.assertEqual(self.client.post(self.delete).status_code, 404)

    def test_inactive_member_protected(self):
        User.objects.filter(pk=self.student.pk).update(is_active=False, department=self.org)
        self.assertContains(self.client.post(self.delete, follow=True), '不能删除')
        self.student.refresh_from_db()
        self.assertEqual(self.student.department_id, self.org.pk)
        self.assertFalse(AuditLog.objects.filter(action='department.deleted').exists())

    def test_history_protected(self):
        record = Verification.objects.create(user=self.student, department=self.org, real_name='甲',
                                             campus_id='123456', status='rejected')
        self.assertContains(self.client.post(self.delete, follow=True), '不能删除')
        record.refresh_from_db()
        self.assertEqual(record.department_id, self.org.pk)

    def test_department_admin_only(self):
        for user in (self.staff, self.student):
            self.client.force_login(user)
            for url in (reverse('organization'), self.edit, self.delete):
                self.assertEqual(self.client.post(url, {'name': '其他'}).status_code, 403)
        self.org.refresh_from_db()
        self.assertEqual(self.org.name, '工程学院')

    def test_author_and_admin_edit(self):
        for user in (self.staff, self.admin):
            self.client.force_login(user)
            self.assertContains(self.client.get(reverse('notices')), self.update)
            self.assertContains(self.client.get(self.update), self.notice.title)
            data = {'title': user.username, 'content': '新正文', 'author': self.peer.pk, 'published': ''}
            self.assertRedirects(self.client.post(self.update, data), reverse('notices') + '?manage=1')
            actual = Notice.objects.get(pk=self.notice.pk)
            self.assertEqual((actual.title, actual.content), (user.username, '新正文'))
            self.assertTrue(actual.published)
            self.assertEqual(actual.author, self.staff)
            self.assertEqual(actual.created_at, self.notice.created_at)
            self.assertTrue(AuditLog.objects.filter(actor=user, action='notice.updated').exists())
            self.notice = actual

    def test_other_users_cannot_edit(self):
        for user, status in ((self.peer, 404), (self.student, 403)):
            self.client.force_login(user)
            self.assertNotContains(self.client.get(reverse('notices')), self.update)
            self.assertEqual(self.client.get(self.update).status_code, status)
            self.assertEqual(self.client.post(self.update, {'title': '修改', 'content': '内容'}).status_code, status)
        self.notice.refresh_from_db()
        self.assertEqual(self.notice.title, '原标题')

    def test_invalid_or_withdrawn(self):
        response = self.client.post(self.update, {'title': ' ', 'content': '内容'})
        self.assertIn('title', response.context['form'].errors)
        self.client.post(reverse('notice_withdraw', args=[self.notice.pk]))
        self.assertEqual(self.client.post(self.update, {'title': '修改', 'content': '内容'}).status_code, 302)
        self.notice.refresh_from_db()
        self.assertFalse(self.notice.published)
        self.assertEqual(self.notice.title, '修改')
        self.assertNotContains(self.client.get(reverse('notices')), '修改')
        self.assertTrue(AuditLog.objects.filter(action='notice.updated').exists())

    def test_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        for url in (self.delete, self.edit, self.update):
            self.assertEqual(client.post(url).status_code, 403)
