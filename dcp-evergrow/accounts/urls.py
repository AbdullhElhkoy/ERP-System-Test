from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("setup/", views.setup, name="setup"),
    path("users/", views.users, name="users"),
    path("users/new/", views.user_new, name="user_new"),
    path("users/<int:user_id>/edit/", views.edit_user, name="edit_user"),
    path("users/<int:user_id>/password/", views.set_password, name="set_password"),
    path("users/<int:user_id>/toggle/", views.toggle_user, name="toggle_user"),
    path("account/password/", views.own_password, name="own_password"),
]
