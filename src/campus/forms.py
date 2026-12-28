from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone
from .models import Claim, Department, Item, LeaveRequest, Notice, User, Verification
from .validators import MAX_PASSWORD_LENGTH


class LoginForm(forms.Form):
    username = forms.CharField(max_length=User._meta.get_field('username').max_length)
    password = forms.CharField(max_length=MAX_PASSWORD_LENGTH, strip=False, widget=forms.PasswordInput)


class SearchForm(forms.Form):
    q = forms.CharField(required=False, max_length=100)


class ItemSearchForm(SearchForm):
    kind = forms.ChoiceField(required=False, choices=Item.Kind.choices)
    category = forms.ChoiceField(required=False, choices=Item.Category.choices)
    status = forms.ChoiceField(required=False, choices=[
        (status.value, status.label) for status in (Item.Status.OPEN, Item.Status.RETURNED)
    ])


class RegisterForm(UserCreationForm):
    class Meta:
        model = User
        fields = ['username', 'display_name', 'department']
        labels = {'username': '登录账号'}

class ItemForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = ['kind', 'title', 'category', 'location', 'happened_on', 'description']
        widgets = {'happened_on': forms.DateInput(attrs={'type': 'date'}), 'description': forms.Textarea(attrs={'rows': 4})}

    def clean_happened_on(self):
        value = self.cleaned_data['happened_on']
        if value > timezone.localdate():
            raise forms.ValidationError('日期不能晚于今天。')
        return value

class ClaimForm(forms.ModelForm):
    class Meta:
        model = Claim
        fields = ['evidence']
        widgets = {'evidence': forms.Textarea(attrs={'rows': 4, 'placeholder': '描述只有失主知道的细节，例如物品独特标记、内容或购买凭据。请勿填写密码。'})}

    def clean_evidence(self):
        value = self.cleaned_data['evidence']
        if len(value.strip()) < 10:
            raise forms.ValidationError('请至少填写 10 个字的认领依据。')
        return value

class VerificationForm(forms.ModelForm):
    class Meta:
        model = Verification
        fields = ['real_name', 'campus_id', 'department']

    def clean_campus_id(self):
        value = self.cleaned_data['campus_id']
        if not value.isascii() or not value.isdigit() or not 6 <= len(value) <= 20:
            raise forms.ValidationError('请输入 6 至 20 位数字学号 / 工号。')
        return value

class ReviewForm(forms.Form):
    decision = forms.ChoiceField(choices=[('approve', '通过'), ('reject', '驳回')])
    note = forms.CharField(label='审核意见', max_length=300, required=False)

    def clean(self):
        data = super().clean()
        if data.get('decision') == 'reject' and not data.get('note', '').strip():
            self.add_error('note', '驳回时请填写原因。')
        return data

class NoticeForm(forms.ModelForm):
    class Meta:
        model = Notice
        fields = ['title', 'content']
        widgets = {'content': forms.Textarea(attrs={'rows': 5})}

class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ['name', 'location']

class UserRoleForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['role', 'department', 'is_active']
        labels = {'role': '平台角色', 'department': '所属组织', 'is_active': '账号启用'}

class LeaveForm(forms.ModelForm):
    class Meta:
        model = LeaveRequest
        fields = ['reason', 'start_at', 'end_at']
        widgets = {k: forms.DateTimeInput(attrs={'type': 'datetime-local'}) for k in ['start_at', 'end_at']}

    def clean(self):
        data = super().clean()
        if data.get('start_at') and data.get('end_at') and data['end_at'] <= data['start_at']:
            self.add_error('end_at', '结束时间必须晚于开始时间。')
        return data
