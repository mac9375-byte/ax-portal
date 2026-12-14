from django.contrib import admin

from core.admin_audit import AuditedAdminMixin

from .models import TechType


@admin.register(TechType)
class TechTypeAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "sort_order", "is_active")
