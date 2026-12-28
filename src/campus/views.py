from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import Http404, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods
from .forms import (ClaimForm, DepartmentForm, ItemForm, ItemSearchForm, LeaveForm,
                    LoginForm, NoticeForm, SearchForm,
                    RegisterForm, ReviewForm, UserRoleForm, VerificationForm)
from .models import (AuditLog, Claim, Department, Item, LeaveRequest, LoginThrottle,
                     Notice, User, Verification)
from .services import audit, is_locked, login_failed, throttle_keys

def role_required(admin=False):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if (admin and request.user.role != User.Role.ADMIN) or (not admin and not request.user.is_manager):
                return HttpResponseForbidden('当前账号没有此操作权限。')
            return view(request, *args, **kwargs)
        return wrapper
    return decorator

def atomic_post(view):
    """Keep read-only form requests outside SQLite's IMMEDIATE transactions."""
    write = transaction.atomic(view)

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        handler = write if request.method == 'POST' else view
        return handler(request, *args, **kwargs)
    return wrapper


def form_page(request, form, title, subtitle='', button='保存', **extra):
    return render(request, 'campus/form.html', {'form': form, 'title': title, 'subtitle': subtitle, 'button': button, **extra})

def home(request):
    items = Item.objects.exclude(status=Item.Status.WITHDRAWN).select_related('publisher')
    search = ItemSearchForm(request.GET)
    if not search.is_valid():
        return HttpResponseBadRequest('搜索条件无效，关键词不能超过 100 个字符。')
    query = search.cleaned_data['q']
    kind = search.cleaned_data['kind']
    category = search.cleaned_data['category']
    status = search.cleaned_data['status']
    if query:
        items = items.filter(Q(title__icontains=query) | Q(description__icontains=query) | Q(location__icontains=query))
    if kind:
        items = items.filter(kind=kind)
    if category:
        items = items.filter(category=category)
    if status:
        items = items.filter(status=status)
    stats = {
        'open': Item.objects.filter(status='open').count(),
        'returned': Item.objects.filter(status='returned').count(),
        'verified': User.objects.filter(verified=True, is_active=True).count(),
    }
    return render(request, 'campus/home.html', {
        'page': Paginator(items, 9).get_page(request.GET.get('page')),
        'q': query, 'kind': kind, 'category': category, 'status': status,
        'categories': Item.Category.choices, 'stats': stats,
        'notices': Notice.objects.filter(published=True)[:3],
    })

@require_http_methods(['GET', 'POST'])
@sensitive_post_parameters()
def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    error = ''
    if request.method == 'POST':
        form = LoginForm(request.POST)
        valid = form.is_valid()
        username = form.cleaned_data.get('username', '')
        keys = throttle_keys(request, username)
        if username:
            target = 'account:' + salted_hmac('campus.login.audit', keys[0], algorithm='sha256').hexdigest()
        else:
            # Invalid identifiers count against the source IP only.
            keys = keys[1:]
            target = 'invalid-account'
        error = '暂时无法登录，请核对账号密码或在 10 分钟后重试。'
        if is_locked(keys):
            audit(request, 'login.blocked', target)
        else:
            user = authenticate(request, **form.cleaned_data) if valid else None
            if user is not None:
                with transaction.atomic():
                    login(request, user)
                    LoginThrottle.objects.filter(key=keys[0]).delete()
                    audit(request, 'login.success', user.pk)
                return redirect('home')
            with transaction.atomic():
                login_failed(keys)
                audit(request, 'login.failed', target)
    return render(request, 'campus/login.html', {'error': error})

@require_http_methods(['GET', 'POST'])
@sensitive_post_parameters()
def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()
                login(request, user)
                audit(request, 'account.register', user.pk)
        except IntegrityError:
            if not User.objects.filter(username=form.cleaned_data['username']).exists():
                raise
            form.add_error('username', '该账号已注册，请更换账号。')
            return form_page(request, form, '加入拾光', button='创建账号')
        messages.success(request, '注册成功。完成校园身份审核后即可发布和认领物品。')
        return redirect('verification')
    return form_page(request, form, '加入拾光', '创建账号，让遗失的美好重新相遇。', '创建账号')

@login_required
@require_POST
def logout_view(request):
    audit(request, 'logout', request.user.pk)
    logout(request)
    return redirect('home')

@login_required
@sensitive_post_parameters()
def password_change(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.save()
            update_session_auth_hash(request, user)
            audit(request, 'password.changed', user.pk)
        messages.success(request, '密码已更新。')
        return redirect('mine')
    return form_page(request, form, '修改密码', '请使用独立且不易猜测的密码。', '更新密码')

@login_required
def item_create(request):
    if not request.user.verified:
        messages.info(request, '请先完成校园身份审核。')
        return redirect('verification')
    form = ItemForm(request.POST or None, initial={'kind': request.GET.get('kind', 'found'), 'happened_on': timezone.localdate()})
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            item = form.save(commit=False)
            item.publisher = request.user
            item.save()
            audit(request, 'item.created', item.pk)
        messages.success(request, '发布成功，谢谢你为校园传递善意。')
        return redirect('item_detail', pk=item.pk)
    return form_page(request, form, '发布一份寻找', '请勿公开完整学号、手机号码、证件号码或用于认领的私密细节。', '确认发布')

def item_detail(request, pk):
    item = get_object_or_404(Item.objects.select_related('publisher'), pk=pk)
    user = request.user
    if not item.can_view_detail(user):
        raise Http404
    my_claim = item.claims.filter(applicant=user).first() if user.is_authenticated else None
    claims = item.claims.select_related('applicant') if user.is_authenticated and (user.pk == item.publisher_id or user.is_manager) else []
    return render(request, 'campus/item_detail.html', {'item': item, 'claim_form': ClaimForm(), 'my_claim': my_claim, 'claims': claims,
                                                       'handover': item.has_accepted_claim})

@login_required
@require_POST
def item_withdraw(request, pk):
    with transaction.atomic():
        item = get_object_or_404(Item.objects.select_for_update().filter(publisher=request.user), pk=pk)
        if item.status != 'open' or item.has_accepted_claim:
            messages.error(request, '当前状态不允许撤回，请先完成已有交接。')
        else:
            item.status = 'withdrawn'
            item.save(update_fields=['status'])
            item.claims.filter(status='pending').update(status='rejected', review_note='发布者已撤回信息')
            audit(request, 'item.withdrawn', item.pk)
            messages.success(request, '信息已撤回。')
    return redirect('mine')

@login_required
@require_POST
def claim_create(request, pk):
    if not request.user.verified:
        return redirect('verification')
    form = ClaimForm(request.POST)
    item = get_object_or_404(Item, pk=pk, status='open', kind='found')
    if item.publisher_id == request.user.pk:
        return HttpResponseForbidden('不能认领自己发布的物品。')
    if form.is_valid():
        try:
            with transaction.atomic():
                item = get_object_or_404(Item.objects.select_for_update(), pk=pk, kind='found')
                if item.status != 'open' or item.has_accepted_claim:
                    messages.error(request, '该物品已进入交接，暂不能认领。')
                    return redirect('item_detail', pk=pk)
                if item.claims.filter(applicant=request.user).exists():
                    messages.error(request, '你已经提交过该物品的认领申请。')
                    return redirect('item_detail', pk=pk)
                claim = form.save(commit=False)
                claim.item = item
                claim.applicant = request.user
                claim.save()
                audit(request, 'claim.created', claim.pk)
            messages.success(request, '认领申请已提交，凭证仅本人、发布者及服务管理员可见。')
        except IntegrityError:
            if not Claim.objects.filter(item_id=pk, applicant=request.user).exists():
                raise
            messages.error(request, '你已经提交过该物品的认领申请。')
        return redirect('item_detail', pk=pk)
    return form_page(request, form, '完善认领凭证', '请描述能证明物品归属的私密细节。', '提交申请')

@login_required
@never_cache
def claim_detail(request, pk):
    claims = Claim.objects.select_related('item__publisher', 'applicant')
    if not request.user.is_manager:
        claims = claims.filter(Q(applicant=request.user) | Q(item__publisher=request.user))
    claim = get_object_or_404(claims, pk=pk)
    can_review = claim.can_review(request.user)
    form = ReviewForm()
    if can_review and claim.item.has_accepted_claim:
        form.fields['decision'].choices = [('reject', '驳回')]
    return render(request, 'campus/claim_detail.html', {
        'claim': claim, 'review_form': form,
        'can_review': can_review,
        'can_complete': claim.can_complete(request.user),
        'can_view_item': claim.item.can_view_detail(request.user),
    })

@role_required()
@require_POST
def claim_review(request, pk):
    form = ReviewForm(request.POST)
    if not form.is_valid():
        return form_page(request, form, '审核认领', button='提交审核')
    try:
        with transaction.atomic():
            # Lock parent first so all claims for one item share the same lock order.
            item_id = get_object_or_404(Claim, pk=pk).item_id
            item = get_object_or_404(Item.objects.select_for_update(), pk=item_id)
            claim = get_object_or_404(Claim.objects.select_for_update(), pk=pk, item=item)
            claim.item = item
            if claim.applicant_id == request.user.pk:
                return HttpResponseForbidden('不能审核本人申请。')
            if not claim.can_review(request.user):
                messages.error(request, '此申请已处理或物品已关闭。')
            elif form.cleaned_data['decision'] == 'approve' and item.has_accepted_claim:
                messages.error(request, '该物品已有待交接申请。')
            else:
                claim.status = 'approved' if form.cleaned_data['decision'] == 'approve' else 'rejected'
                claim.review_note = form.cleaned_data['note']
                claim.reviewed_by = request.user
                claim.save()
                audit(request, 'claim.' + claim.status, claim.pk)
                messages.success(request, '审核结果已保存。')
    except IntegrityError:
        if not item.has_accepted_claim:
            raise
        messages.error(request, '该物品已有待交接申请，请刷新查看。')
    return redirect('claim_detail', pk=pk)

@login_required
@require_POST
def claim_complete(request, pk):
    with transaction.atomic():
        item_id = get_object_or_404(Claim.objects.filter(applicant=request.user), pk=pk).item_id
        item = get_object_or_404(Item.objects.select_for_update(), pk=item_id)
        claim = get_object_or_404(Claim.objects.select_for_update(), pk=pk, item=item, applicant=request.user)
        claim.item = item
        if not claim.can_complete(request.user):
            messages.error(request, '只有审核通过且尚未完成的认领可以确认收取。')
        else:
            claim.status = 'completed'
            claim.save(update_fields=['status'])
            item.status = 'returned'
            item.save(update_fields=['status'])
            item.claims.filter(status='pending').update(status='rejected', review_note='物品已完成归还')
            audit(request, 'claim.completed', claim.pk)
            messages.success(request, '已确认收取，这段寻找圆满结束。')
    return redirect('claim_detail', pk=pk)

@login_required
def mine(request):
    return render(request, 'campus/mine.html', {'items': request.user.items.all(), 'claims': request.user.claims.select_related('item')})

@login_required
def verification(request):
    records = request.user.verifications.select_related('department')
    pending = records.filter(status='pending').exists()
    form = VerificationForm(request.POST or None)
    if request.method == 'POST':
        if request.user.verified or pending:
            messages.info(request, '身份已通过或申请正在审核中，无需重复提交。')
            return redirect('verification')
        if form.is_valid():
            try:
                with transaction.atomic():
                    if (User.objects.select_for_update().get(pk=request.user.pk).verified
                            or records.filter(status='pending').exists()):
                        messages.info(request, '身份已通过或申请正在审核中，无需重复提交。')
                        return redirect('verification')
                    obj = form.save(commit=False)
                    obj.user = request.user
                    obj.save()
                    audit(request, 'verification.submitted', obj.pk)
                messages.success(request, '已提交，请携带校园证件到服务站核验。')
                return redirect('verification')
            except IntegrityError:
                if not records.filter(status='pending').exists():
                    raise
                messages.error(request, '已有待处理申请，请刷新查看。')
                return redirect('verification')
    return render(request, 'campus/verification.html', {'form': form, 'records': records, 'pending': pending})

@role_required()
@never_cache
def dashboard(request):
    return render(request, 'campus/dashboard.html', {
        'claims': Claim.objects.filter(status='pending', item__status='open', item__kind='found')
                              .exclude(applicant=request.user).select_related('item', 'applicant'),
        'verifications': Verification.objects.filter(status='pending').exclude(user=request.user).select_related('user', 'department'),
        'leaves': LeaveRequest.objects.filter(status='pending').exclude(applicant=request.user).select_related('applicant'),
    })

@role_required()
@require_POST
def verification_review(request, pk):
    form = ReviewForm(request.POST)
    if not form.is_valid():
        return form_page(request, form, '审核身份', button='提交审核')
    try:
        with transaction.atomic():
            obj = get_object_or_404(Verification.objects.select_for_update(), pk=pk)
            if obj.user_id == request.user.pk:
                return HttpResponseForbidden('不能审核本人身份。')
            if obj.status != 'pending':
                messages.error(request, '该申请已经审核。')
            else:
                obj.status = 'approved' if form.cleaned_data['decision'] == 'approve' else 'rejected'
                obj.review_note = form.cleaned_data['note']
                obj.reviewed_by = request.user
                obj.save()
                if obj.status == 'approved':
                    User.objects.filter(pk=obj.user_id).update(verified=True, department=obj.department)
                audit(request, 'verification.' + obj.status, obj.pk)
                messages.success(request, '身份审核已完成。')
    except IntegrityError:
        if not Verification.objects.filter(campus_id=obj.campus_id, status='approved').exists():
            raise
        messages.error(request, '该校园编号已关联其他已认证账号，请人工核查。')
    return redirect('dashboard')

def notices(request):
    managing = request.user.is_authenticated and request.user.is_manager and request.GET.get('manage') == '1'
    queryset = editable_notices(request) if managing else Notice.objects.filter(published=True)
    page = Paginator(queryset.select_related('author'), 20).get_page(request.GET.get('page'))
    return render(request, 'campus/notices.html', {'notices': page, 'managing': managing})


def editable_notices(request):
    return Notice.objects.all() if request.user.role == User.Role.ADMIN else Notice.objects.filter(author=request.user)

@role_required()
def notice_create(request):
    form = NoticeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            notice = form.save(commit=False)
            notice.author = request.user
            notice.save()
            audit(request, 'notice.published', notice.pk)
        messages.success(request, '公告已发布。')
        return redirect('notices')
    return form_page(request, form, '发布校园公告', button='发布公告')

@role_required()
@require_http_methods(['GET', 'POST'])
def notice_edit(request, pk):
    obj = get_object_or_404(editable_notices(request), pk=pk)
    form = NoticeForm(request.POST or None, instance=obj)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            # Content edits must not overwrite a withdrawal made after loading.
            form.save(commit=False).save(update_fields=['title', 'content'])
            audit(request, 'notice.updated', obj.pk)
        messages.success(request, '公告内容已更新。已撤回的公告需点击重新发布后才会公开。')
        return redirect('/notices/?manage=1')
    return form_page(request, form, '编辑校园公告', '保存内容不会改变公告的发布状态。',
                     back_url='/notices/?manage=1', back_label='返回公告管理')


@role_required()
@require_POST
def notice_publish(request, pk):
    with transaction.atomic():
        obj = get_object_or_404(editable_notices(request).select_for_update(), pk=pk)
        if not obj.published:
            obj.published = True
            obj.save(update_fields=['published'])
            audit(request, 'notice.republished', obj.pk)
            messages.success(request, '公告已重新发布。')
    return redirect('/notices/?manage=1')


@role_required()
@require_POST
def notice_withdraw(request, pk):
    with transaction.atomic():
        obj = get_object_or_404(editable_notices(request).select_for_update(), pk=pk)
        if obj.published:
            obj.published = False
            obj.save(update_fields=['published'])
            audit(request, 'notice.withdrawn', obj.pk)
            messages.success(request, '公告已撤回，可在公告管理中编辑并重新发布。')
    return redirect('notices')

@role_required(admin=True)
@require_http_methods(['GET', 'POST'])
@atomic_post
def organization(request):
    form = DepartmentForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        audit(request, 'department.created', obj.pk)
        return redirect('organization')
    search = SearchForm(request.GET)
    if not search.is_valid():
        return HttpResponseBadRequest('搜索条件无效，关键词不能超过 100 个字符。')
    query = search.cleaned_data['q']
    departments = Department.objects.order_by('name')
    if query:
        departments = departments.filter(Q(name__icontains=query) | Q(location__icontains=query))
    return render(request, 'campus/organization.html', {
        'departments': departments, 'query': query,
        'users': User.objects.select_related('department'), 'form': form,
    })

@role_required(admin=True)
@require_http_methods(['GET', 'POST'])
@atomic_post
def department_edit(request, pk):
    departments = Department.objects.select_for_update() if request.method == 'POST' else Department.objects.all()
    department = get_object_or_404(departments, pk=pk)
    form = DepartmentForm(request.POST if request.method == 'POST' else None, instance=department)
    if form.is_valid():
        form.save()
        audit(request, 'department.updated', pk)
        messages.success(request, '组织信息已更新。')
        return redirect('organization')
    return form_page(request, form, '编辑组织', '更名后，关联成员和认证记录将显示新的组织名称。')

@role_required(admin=True)
@require_http_methods(['GET', 'POST'])
def department_delete(request, pk):
    obj = get_object_or_404(Department, pk=pk)
    if request.method == 'POST':
        try:
            with transaction.atomic():
                obj = get_object_or_404(Department.objects.select_for_update(), pk=pk)
                target = obj.pk
                obj.delete()
                audit(request, 'department.deleted', target)
            messages.success(request, '空组织已删除。')
        except (ProtectedError, IntegrityError):
            messages.error(request, '该组织仍有关联成员或身份核验记录，不能删除。请先调整成员归属；历史核验记录需保留。')
        return redirect('organization')
    return render(request, 'campus/department_delete.html', {
        'department': obj,
        'member_count': obj.user_set.count(),
        'verification_count': obj.verification_set.count(),
    })

@role_required(admin=True)
@require_http_methods(['GET', 'POST'])
@atomic_post
def user_edit(request, pk):
    users = User.objects.select_for_update() if request.method == 'POST' else User.objects.all()
    obj = get_object_or_404(users, pk=pk)
    if obj.pk == request.user.pk:
        return HttpResponseForbidden('请由其他系统管理员变更本人角色和账号状态。')
    form = UserRoleForm(request.POST or None, instance=obj)
    if request.method == 'POST' and form.is_valid():
        if 'is_active' in form.changed_data and not obj.is_active:
            obj.session_version += 1
        form.save()
        audit(request, 'user.permissions_changed', obj.pk)
        messages.success(request, '用户权限已更新。')
        return redirect('organization')
    return form_page(request, form, '管理用户 · ' + obj.label, '角色变更立即影响后续请求，并记录到审计日志。')

@role_required(admin=True)
def audit_logs(request):
    return render(request, 'campus/audit.html', {'page': Paginator(AuditLog.objects.select_related('actor'), 40).get_page(request.GET.get('page'))})

@login_required
def leaves(request):
    form = LeaveForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            obj.applicant = request.user
            obj.save()
            audit(request, 'leave.submitted', obj.pk)
        messages.success(request, '领取请假申请已提交。')
        return redirect('leaves')
    return render(request, 'campus/leaves.html', {'form': form, 'leaves': request.user.leaves.all()})

@role_required()
@require_POST
def leave_review(request, pk):
    form = ReviewForm(request.POST)
    if not form.is_valid():
        return form_page(request, form, '审批请假', button='提交审批')
    with transaction.atomic():
        obj = get_object_or_404(LeaveRequest.objects.select_for_update(), pk=pk)
        if obj.applicant_id == request.user.pk:
            return HttpResponseForbidden('不能审批本人申请。')
        if obj.status != 'pending':
            messages.error(request, '此申请已经审批。')
        else:
            obj.status = 'approved' if form.cleaned_data['decision'] == 'approve' else 'rejected'
            obj.review_note = form.cleaned_data['note']
            obj.reviewed_by = request.user
            obj.save()
            audit(request, 'leave.' + obj.status, obj.pk)
            messages.success(request, '请假审批已保存。')
    return redirect('dashboard')
