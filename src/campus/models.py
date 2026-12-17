import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q

class Department(models.Model):
    name = models.CharField('学院 / 服务组织', max_length=60, unique=True)
    location = models.CharField('服务地点', max_length=100, blank=True)

    def __str__(self):
        return self.name

class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = 'student', '学生'
        STAFF = 'staff', '服务站管理员'
        ADMIN = 'admin', '系统管理员'

    display_name = models.CharField('姓名 / 昵称', max_length=30)
    role = models.CharField(max_length=12, choices=Role.choices, default=Role.STUDENT)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)
    verified = models.BooleanField('已通过校园身份审核', default=False)
    session_version = models.PositiveIntegerField(default=0, editable=False)

    def _versioned_hash(self, digest):
        # Preserve existing Django sessions until the account is first disabled.
        return f'{digest}:{self.session_version}' if self.session_version else digest

    def get_session_auth_hash(self):
        return self._versioned_hash(super().get_session_auth_hash())

    def get_session_auth_fallback_hash(self):
        for digest in super().get_session_auth_fallback_hash():
            yield self._versioned_hash(digest)

    @property
    def is_manager(self):
        return self.role in (self.Role.STAFF, self.Role.ADMIN)

    @property
    def label(self):
        return self.display_name or self.username

class Item(models.Model):
    class Kind(models.TextChoices):
        FOUND = 'found', '失物招领'
        LOST = 'lost', '寻物启事'

    class Status(models.TextChoices):
        OPEN = 'open', '寻找中'
        RETURNED = 'returned', '已归还'
        WITHDRAWN = 'withdrawn', '已撤回'

    class Category(models.TextChoices):
        DIGITAL = 'digital', '数码产品'
        CARD = 'card', '证件卡片'
        DAILY = 'daily', '生活用品'
        BOOK = 'book', '书籍文具'
        OTHER = 'other', '其他物品'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    publisher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='items')
    title = models.CharField('物品名称', max_length=60)
    kind = models.CharField('发布类型', max_length=8, choices=Kind.choices)
    category = models.CharField('物品分类', max_length=10, choices=Category.choices)
    description = models.TextField('公开描述', max_length=1000)
    location = models.CharField('发现 / 丢失地点', max_length=80)
    happened_on = models.DateField('发现 / 丢失日期')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    def can_view_detail(self, user):
        return self.status != self.Status.WITHDRAWN or (
            user.is_authenticated and (user.pk == self.publisher_id or user.is_manager)
        )

    @property
    def has_accepted_claim(self):
        return self.claims.filter(status__in=[Claim.Status.APPROVED, Claim.Status.COMPLETED]).exists()

    class Meta:
        ordering = ['-created_at']

class Claim(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', '待审核'
        APPROVED = 'approved', '待交接'
        REJECTED = 'rejected', '已驳回'
        COMPLETED = 'completed', '已完成'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name='claims')
    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='claims')
    evidence = models.TextField('私密认领凭证', max_length=1000)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    review_note = models.CharField('审核意见', max_length=300, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name='reviews')
    created_at = models.DateTimeField(auto_now_add=True)

    def can_review(self, user):
        return (user.is_manager and user.pk != self.applicant_id
                and self.status == self.Status.PENDING and self.item.status == Item.Status.OPEN
                and self.item.kind == Item.Kind.FOUND)

    def can_complete(self, user):
        return (user.pk == self.applicant_id and self.status == self.Status.APPROVED
                and self.item.status == Item.Status.OPEN and self.item.kind == Item.Kind.FOUND)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['item', 'applicant'], name='unique_item_claim'),
            models.UniqueConstraint(fields=['item'], condition=Q(status__in=['approved', 'completed']), name='one_accepted_claim'),
        ]

class Verification(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', '待审核'
        APPROVED = 'approved', '已通过'
        REJECTED = 'rejected', '已驳回'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='verifications')
    campus_id = models.CharField('学号 / 工号', max_length=20)
    real_name = models.CharField('真实姓名', max_length=30)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    review_note = models.CharField('审核意见', max_length=300, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name='identity_reviews')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['user'], condition=Q(status='pending'), name='one_pending_verification'),
            models.UniqueConstraint(fields=['campus_id'], condition=Q(status='approved'), name='one_verified_campus_id'),
        ]

    @property
    def masked_id(self):
        return self.campus_id[:2] + '****' + self.campus_id[-2:]

class Notice(models.Model):
    title = models.CharField('公告标题', max_length=80)
    content = models.TextField('公告内容', max_length=2000)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

class LeaveRequest(models.Model):
    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='leaves')
    reason = models.CharField('领取请假事由', max_length=300)
    start_at = models.DateTimeField('开始时间')
    end_at = models.DateTimeField('结束时间')
    status = models.CharField(max_length=12, choices=Verification.Status.choices, default='pending')
    review_note = models.CharField('审批意见', max_length=300, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='leave_reviews')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [models.CheckConstraint(condition=Q(end_at__gt=models.F('start_at')), name='leave_end_after_start')]

class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=60)
    target = models.CharField(max_length=100, blank=True)
    ip = models.GenericIPAddressField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

class LoginThrottle(models.Model):
    key = models.CharField(max_length=64, unique=True)
    failures = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(auto_now=True)
