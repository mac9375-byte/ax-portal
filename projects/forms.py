from django import forms

from .models import EffectRecord, Project


class ProjectProposeForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["title", "division", "as_is", "to_be", "tech_type"]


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
