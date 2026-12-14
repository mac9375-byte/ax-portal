import itertools

from django.contrib.auth import get_user_model

from accounts.models import Division
from projects.models import Project

_seq = itertools.count(1)


def make_division(name=None, **kw):
    n = next(_seq)
    return Division.objects.create(name=name or f"분야{n}", **kw)


def make_user(username=None, division=None, **kw):
    n = next(_seq)
    return get_user_model().objects.create_user(
        username=username or f"user{n}", password="pw", division=division, **kw
    )


def make_project(**overrides):
    division = overrides.pop("division", None) or make_division()
    proposer = overrides.pop("proposer", None) or make_user(division=division)
    fields = dict(title="테스트 과제", division=division, proposer=proposer,
                  as_is="현재 문제", to_be="개선안")
    fields.update(overrides)
    return Project.objects.create(**fields)
