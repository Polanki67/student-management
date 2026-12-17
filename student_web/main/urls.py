from django.urls import path

from .views import (
    CourseCreateView,
    CourseDeleteView,
    CourseListView,
    CourseUpdateView,
    StudentCreateView,
    StudentDeleteView,
    StudentListView,
    StudentUpdateView,
    dashboard,
    password_reset_new,
    password_reset_request,
    password_reset_verify,
    profile,
    school_assistant,
)

urlpatterns = [
    path('', dashboard, name='dashboard'),
    path('profile/', profile, name='profile'),
    path('password-reset/', password_reset_request, name='password-reset-request'),
    path('password-reset/verify/', password_reset_verify, name='password-reset-verify'),
    path('password-reset/new/', password_reset_new, name='password-reset-new'),
    path('assistant/chat/', school_assistant, name='school-assistant'),
    path('students/', StudentListView.as_view(), name='student-list'),
    path('students/add/', StudentCreateView.as_view(), name='student-add'),
    path('students/<int:pk>/edit/', StudentUpdateView.as_view(), name='student-edit'),
    path('students/<int:pk>/delete/', StudentDeleteView.as_view(), name='student-delete'),
    path('courses/', CourseListView.as_view(), name='course-list'),
    path('courses/add/', CourseCreateView.as_view(), name='course-add'),
    path('courses/<int:pk>/edit/', CourseUpdateView.as_view(), name='course-edit'),
    path('courses/<int:pk>/delete/', CourseDeleteView.as_view(), name='course-delete'),
]
