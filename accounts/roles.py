ADMIN_GROUP = "관리자"
USER_GROUP = "사용자"


def is_portal_admin(user) -> bool:
    if not user.is_authenticated or not user.is_active:
        return False
    return user.is_superuser or user.groups.filter(name=ADMIN_GROUP).exists()
