import re
from django.core.exceptions import ValidationError

class LetterNumberValidator:
    def validate(self, password, user=None):
        if not re.search(r'[A-Za-z]', password) or not re.search(r'[0-9]', password):
            raise ValidationError('密码必须同时包含英文字母和数字。', code='password_format')

    def get_help_text(self):
        return '至少 10 位，同时包含英文字母和数字。'
