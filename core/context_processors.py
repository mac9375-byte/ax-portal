from accounts.roles import is_portal_admin


def portal(request):
    return {"is_portal_admin": is_portal_admin(request.user)}
