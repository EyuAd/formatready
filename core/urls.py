from django.urls import path
from django.contrib.auth.views import LogoutView
from . import views, uploads
urlpatterns = [
    path('uploads/prepare/', uploads.prepare, name='upload_prepare'),
    path('uploads/finish/', uploads.finish, name='upload_finish'),
    path('internal/retention/', views.retention),
    path('', views.landing, name='home'), path('privacy/',views.privacy,name='privacy'),
    path('accounts/login/',views.SignIn.as_view(),name='login'),
    path('accounts/signup/',views.signup,name='signup'), path('accounts/logout/',LogoutView.as_view(),name='logout'),
    path('templates/',views.templates_list,name='templates'), path('templates/<int:pk>/',views.template_detail,name='template'),
    path('documents/',views.documents,name='documents'), path('documents/new/',views.new_order,name='new_order'),
    path('documents/<uuid:pk>/',views.order_detail,name='order'), path('documents/<uuid:pk>/headings/',views.headings,name='headings'),
    path('documents/<uuid:pk>/status/',views.order_status,name='status'), path('documents/<uuid:pk>/retry/',views.retry,name='retry'),
    path('documents/<uuid:pk>/review/',views.request_review,name='request_review'), path('documents/<uuid:pk>/payment/',views.payment,name='payment'),
    path('documents/<uuid:pk>/download/<str:kind>/',views.download,name='download'),
    path('documents/<uuid:pk>/preview/<int:index>/',views.preview_page,name='preview_page'),
    path('documents/<uuid:pk>/delete/',views.delete_document,name='delete'),
    path('staff/',views.staff_dashboard,name='staff_dashboard'), path('staff/<uuid:pk>/verify/',views.verify_payment,name='verify'),
    path('staff/templates/<int:pk>/source/',views.guideline_download,name='guideline_download'),
]
