from django.urls import path

from . import views

urlpatterns = [
    path("", views.campaign_index, name="campaign_index"),
    path("create/", views.campaign_create, name="campaign_create"),
    path("import/", views.campaign_import, name="campaign_import"),
    path("offers", views.offers_autocomplete, name="offers_autocomplete"),
    path("<int:keitaro_id>/", views.campaign_detail, name="campaign_detail"),
    path("<int:keitaro_id>/fetch_streams/", views.editor_fetch_streams, name="editor_fetch_streams"),
    path("<int:keitaro_id>/streams/<int:stream_id>/offers/add/", views.editor_add_offer, name="editor_add_offer"),
    path(
        "<int:keitaro_id>/streams/<int:stream_id>/offers/<int:offer_id>/remove/",
        views.editor_remove_offer,
        name="editor_remove_offer",
    ),
    path(
        "<int:keitaro_id>/streams/<int:stream_id>/offers/<int:offer_id>/bring_back/",
        views.editor_bring_back_offer,
        name="editor_bring_back_offer",
    ),
    path(
        "<int:keitaro_id>/streams/<int:stream_id>/offers/<int:offer_id>/pin/",
        views.editor_toggle_pin,
        name="editor_toggle_pin",
    ),
    path(
        "<int:keitaro_id>/streams/<int:stream_id>/offers/<int:offer_id>/weight/",
        views.editor_set_weight,
        name="editor_set_weight",
    ),
    path("<int:keitaro_id>/streams/<int:stream_id>/cancel/", views.editor_cancel_stream, name="editor_cancel_stream"),
    path("<int:keitaro_id>/streams/<int:stream_id>/push/", views.editor_push_stream, name="editor_push_stream"),
    path("<int:keitaro_id>/edit/", views.campaign_edit, name="campaign_edit"),
]

