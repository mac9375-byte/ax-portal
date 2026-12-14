from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group

from audit.models import Action
from audit.services import record
from core.admin_audit import AuditedAdminMixin

from .models import Division, User


@admin.register(User)
class UserAdmin(AuditedAdminMixin, BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (("사내 정보", {"fields": ("employee_no", "division")}),)
    add_fieldsets = BaseUserAdmin.add_fieldsets + (("사내 정보", {"fields": ("employee_no", "division")}),)
    list_display = ("username", "first_name", "employee_no", "division", "is_active")
    list_filter = BaseUserAdmin.list_filter + ("division",)

    def user_change_password(self, request, id, form_url=""):
        response = super().user_change_password(request, id, form_url)
        # 성공 시에만 302로 리다이렉트된다. 비밀번호 값/해시는 기록하지 않는다.
        if request.method == "POST" and response.status_code == 302:
            target = self.get_object(request, id)
            if target is not None:
                record(request.user, Action.ROLE_CHANGE, target=target, after={"password_changed": True},
                       request=request)
        return response


admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(AuditedAdminMixin, BaseGroupAdmin):
    pass


@admin.register(Division)
class DivisionAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "sort_order", "headcount", "is_active")
    list_editable = ("sort_order", "headcount", "is_active")
