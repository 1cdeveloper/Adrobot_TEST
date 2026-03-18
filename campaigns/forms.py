from django import forms


class CampaignCreateForm(forms.Form):
    name = forms.CharField(max_length=255)
    country_code = forms.CharField(max_length=2)
    redirect_url = forms.URLField(required=False, initial="https://google.com")
    offer_ids = forms.CharField(required=False)
    offer_id = forms.IntegerField(min_value=1, required=False)

    def clean(self):
        cleaned = super().clean()
        offer_ids_raw = (cleaned.get("offer_ids") or "").strip()
        offer_id_single = cleaned.get("offer_id")

        offer_ids: list[int] = []
        if offer_ids_raw:
            parts = [p.strip() for p in offer_ids_raw.split(",") if p.strip()]
            for p in parts:
                if not p.isdigit():
                    raise forms.ValidationError({"offer_ids": "ID офферов должны быть числами"})
                oid = int(p)
                if oid > 0 and oid not in offer_ids:
                    offer_ids.append(oid)

        if not offer_ids and offer_id_single:
            offer_ids = [int(offer_id_single)]

        if not offer_ids:
            raise forms.ValidationError({"offer_id": "Выберите хотя бы один оффер"})

        cleaned["offer_ids_list"] = offer_ids
        return cleaned


class CampaignEditForm(forms.Form):
    action = forms.ChoiceField(choices=(("add", "add"), ("remove", "remove")))
    offer_id = forms.IntegerField(min_value=1)
