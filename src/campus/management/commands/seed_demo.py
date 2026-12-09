import secrets
from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from campus.models import Claim, Department, Item, Notice, User, Verification

class Command(BaseCommand):
    help = '初始化可重复执行的本地演示数据；已有账号不会重置密码。'

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('演示数据只能在 DEBUG=True 的本地环境初始化。')
        departments = {}
        for name, location in [('计算机学院', '知行楼 A 座'), ('经济管理学院', '明德楼'), ('校园服务中心', '大学生活动中心一楼')]:
            departments[name], _ = Department.objects.get_or_create(name=name, defaults={'location': location})
        users = {}
        for username, label, role, verified in [
            ('student', '林同学', 'student', True), ('student2', '陈同学', 'student', True),
            ('newcomer', '周同学', 'student', False), ('staff', '服务站老师', 'staff', True),
            ('admin', '平台管理员', 'admin', True),
        ]:
            user, created = User.objects.get_or_create(username=username, defaults={
                'display_name': label, 'role': role, 'verified': verified,
                'department': departments['校园服务中心' if role != 'student' else '计算机学院'],
            })
            if created:
                password = secrets.token_urlsafe(12) + '9a'
                user.set_password(password)
                user.save()
                self.stdout.write(f'{username} / {password} （{user.get_role_display()}）')
            users[username] = user
        sample_items = [
            ('图书馆拾到一只绿色保温杯', 'daily', 'found', '图书馆 · 三楼自习区', '在靠窗的自习桌上发现，已送至校园服务站保管。杯身有一处独特标记，认领时请描述。'),
            ('寻找一张校园一卡通', 'card', 'lost', '第二食堂 · 一楼', '今天中午用餐后遗失，卡套为浅绿色。如有拾到，烦请交到服务站，谢谢。'),
            ('教学楼拾到一部手机', 'digital', 'found', '知行楼 · A203 教室', '课后在最后一排桌下拾到，已经关屏保管。请失主描述型号和外壳特征。'),
            ('一本写满笔记的高等数学', 'book', 'found', '明德楼 · 302 教室', '课桌里发现一本高等数学教材，夹有手写笔记。希望早日回到认真学习的你手里。'),
            ('寻找陪伴很久的帆布袋', 'other', 'lost', '操场 · 东侧看台', '米白色帆布袋，内有文具和一本书。是很珍惜的小物，希望能再次见到。'),
            ('服务站收到一个耳机收纳盒', 'digital', 'found', '大学生活动中心', '一位热心同学在活动中心门口拾到并送来，请描述收纳盒外观和内部物品以便核验。'),
            ('找回了我的随行杯，谢谢！', 'daily', 'found', '校园服务中心', '这只随行杯已经通过服务站核验，回到了物主手里。谢谢每一位热心同学。'),
            ('自习室拾到一个文具袋', 'book', 'found', '图书馆 · 二楼', '文具袋中有几支笔和便签，已交到图书馆值班处，请说明特征后认领。'),
            ('寻找宿舍钥匙与钥匙扣', 'other', 'lost', '南门 · 快递站', '取快递途中不慎遗失，带有小挂件。拾到后请交给校园服务中心，谢谢。'),
        ]
        items = []
        for index, (title, category, kind, location, description) in enumerate(sample_items):
            item, _ = Item.objects.get_or_create(title=title, publisher=users['student2'], defaults={
                'category': category, 'kind': kind, 'location': location, 'description': description,
                'happened_on': timezone.localdate() - timedelta(days=index // 3),
                'status': 'returned' if index == 6 else 'open',
            })
            items.append(item)
        Claim.objects.get_or_create(item=items[2], applicant=users['student'], defaults={
            'evidence': '演示凭证：手机外壳右下方贴有一张小树贴纸，壳内夹有一张校园风景明信片。',
        })
        Verification.objects.get_or_create(user=users['newcomer'], defaults={
            'real_name': '周同学', 'campus_id': '2026001001', 'department': departments['计算机学院'],
        })
        for title, content in [
            ('校园服务站领取指南', '校园服务站位于大学生活动中心一楼。请在工作日 09:00—17:00 携带校园证件前来领取。\n审核通过后仍需线下核对，收到物品后请在平台确认。'),
            ('一份关于善意的温馨提醒', '失物认领不收取任何费用。请勿转账或提供支付密码，遇到异常要求请联系校园服务站。'),
            ('保护隐私，从发布开始', '发布时请勿上传或填写完整证件号码、手机号码和私密验证细节。认领依据请通过私密凭证提交。'),
        ]:
            Notice.objects.get_or_create(title=title, defaults={'content': content, 'author': users['staff']})
        self.stdout.write(self.style.SUCCESS('演示数据已准备好。请妥善保存本次输出的随机密码；再次运行不会重置已有密码。'))
