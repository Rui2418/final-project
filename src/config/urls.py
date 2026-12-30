from django.urls import include, path

urlpatterns = [path('', include('campus.urls'))]

handler404 = 'campus.views.page_not_found'
