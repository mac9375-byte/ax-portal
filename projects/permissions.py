from accounts.roles import is_portal_admin


def can_transition(user, project, to_status) -> bool:
    return is_portal_admin(user)
