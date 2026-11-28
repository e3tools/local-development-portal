from django import forms


class AddToCartForm(forms.Form):
    """Needs ticked on the investments page: explicit ids, or every result of
    the current filters except the unticked ones (`all_queryset`)."""
    investments = forms.CharField(required=False)
    all_queryset = forms.CharField(required=False)

    def clean_investments(self):
        return [i for i in self.cleaned_data["investments"].split("-") if i.isdigit()]

    def clean_all_queryset(self):
        return self.cleaned_data["all_queryset"] == "true"

    def selected(self, queryset):
        ids = self.cleaned_data["investments"]
        if self.cleaned_data["all_queryset"]:
            return queryset.exclude(id__in=ids)
        return queryset.filter(id__in=ids)
