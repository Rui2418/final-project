from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('login/', views.login_view, name='login'),
    path('register/', views.register, name='register'),
    path('logout/', views.logout_view, name='logout'),
    path('password/', views.password_change, name='password_change'),
    path('items/new/', views.item_create, name='item_create'),
    path('items/<uuid:pk>/', views.item_detail, name='item_detail'),
    path('items/<uuid:pk>/withdraw/', views.item_withdraw, name='item_withdraw'),
    path('items/<uuid:pk>/claim/', views.claim_create, name='claim_create'),
    path('claims/<uuid:pk>/', views.claim_detail, name='claim_detail'),
    path('claims/<uuid:pk>/review/', views.claim_review, name='claim_review'),
    path('claims/<uuid:pk>/complete/', views.claim_complete, name='claim_complete'),
    path('mine/', views.mine, name='mine'),
    path('verification/', views.verification, name='verification'),
    path('workspace/', views.dashboard, name='dashboard'),
    path('workspace/verification/<int:pk>/', views.verification_review, name='verification_review'),
    path('notices/', views.notices, name='notices'),
    path('notices/new/', views.notice_create, name='notice_create'),
    path('notices/<int:pk>/withdraw/', views.notice_withdraw, name='notice_withdraw'),
    path('organization/', views.organization, name='organization'),
    path('organization/users/<int:pk>/', views.user_edit, name='user_edit'),
    path('audit/', views.audit_logs, name='audit'),
    path('leaves/', views.leaves, name='leaves'),
    path('leaves/<int:pk>/review/', views.leave_review, name='leave_review'),
]
