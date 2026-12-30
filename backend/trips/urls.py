from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health),
    path("config", views.ConfigView.as_view()),
    path("places", views.PlacesView.as_view()),
    path("plan", views.PlanView.as_view()),
]
