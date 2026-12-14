from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q

from accounts.models import Division

from .models import EffectRecord, Project, TechType


def _active_or_current(model, current_ids):
    """활성 항목 + 수정 중인 과제가 이미 가진 값(비활성이어도)."""
    return model.objects.filter(Q(is_active=True) | Q(pk__in=current_ids))


class ProjectProposeForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["title", "division", "as_is", "to_be", "tech_type"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["division"].queryset = Division.objects.filter(is_active=True)
        self.fields["tech_type"].queryset = TechType.objects.filter(is_active=True)


class ProjectEditForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["title", "division", "as_is", "to_be", "tech_type", "assignees",
                  "expected_hours_per_month", "expected_cost_per_year", "qualitative_effect",
                  "target_date", "completed_date"]
        widgets = {
            "target_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "completed_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        p = self.instance if self.instance.pk else None
        cur = lambda v: [v] if v else []  # noqa: E731
        self.fields["division"].queryset = _active_or_current(
            Division, cur(p and p.division_id))
        self.fields["tech_type"].queryset = _active_or_current(
            TechType, cur(p and p.tech_type_id))
        User = get_user_model()
        self.fields["assignees"].queryset = User.objects.filter(
            Q(is_active=True) | Q(pk__in=p.assignees.values("pk") if p else []))


class EffectForm(forms.ModelForm):
    class Meta:
        model = EffectRecord
        fields = ["year", "quarter", "saved_hours", "saved_cost", "memo"]

    def clean_year(self):
        year = self.cleaned_data["year"]
        if not 2000 <= year <= 2100:
            raise forms.ValidationError("연도는 2000~2100 사이여야 합니다.")
        return year

    def clean_saved_hours(self):
        hours = self.cleaned_data["saved_hours"]
        if hours < 0:
            raise forms.ValidationError("절감 시간은 0 이상이어야 합니다.")
        return hours
