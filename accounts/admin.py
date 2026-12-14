from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from core.admin_audit import AuditedAdminMixin

from .models import Division, User


@admin.register(User)
class UserAdmin(AuditedAdminMixin, BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (("사내 정보", {"fields": ("employee_no", "division")}),)
    add_fieldsets = BaseUserAdmin.add_fieldsets + (("사내 정보", {"fields": ("employee_no", "division")}),)
    list_display = ("username", "first_name", "employee_no", "division", "is_active")
    list_filter = BaseUserAdmin.list_filter + ("division",)


@admin.register(Division)
class DivisionAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "sort_order", "headcount", "is_active")
    list_editable = ("sort_order", "headcount", "is_active")
