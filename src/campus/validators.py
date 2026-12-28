import re
from django.core.exceptions import ValidationError

MAX_PASSWORD_LENGTH = 1024


class LetterNumberValidator:
    def validate(self, password, user=None):
        if len(password) > MAX_PASSWORD_LENGTH:
            raise ValidationError('密码不能超过 1024 位。', code='password_too_long')
        if not re.search(r'[A-Za-z]', password) or not re.search(r'[0-9]', password):
            raise ValidationError('密码必须同时包含英文字母和数字。', code='password_format')

    def get_help_text(self):
        return '至少 10 位，同时包含英文字母和数字。'
