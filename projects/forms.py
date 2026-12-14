from django import forms

from .models import Project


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
