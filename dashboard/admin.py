from django.contrib import admin

from core.admin_audit import AuditedAdminMixin

from .models import DashboardSetting


@admin.register(DashboardSetting)
class DashboardSettingAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("__str__", "threshold")

    def has_add_permission(self, request):
        return not DashboardSetting.objects.exists()
