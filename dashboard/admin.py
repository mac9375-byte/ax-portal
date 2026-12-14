from django.contrib import admin

from audit.models import Action
from audit.services import record

from .models import DashboardSetting


@admin.register(DashboardSetting)
class DashboardSettingAdmin(admin.ModelAdmin):
    list_display = ("__str__", "threshold")

    def has_add_permission(self, request):
        return not DashboardSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        old = DashboardSetting.objects.filter(pk=obj.pk).values_list("threshold", flat=True).first()
        super().save_model(request, obj, form, change)
        record(request.user, Action.MASTER_CHANGE, target=obj,
               before={"threshold": str(old) if old is not None else None},
               after={"threshold": str(obj.threshold)}, request=request)
