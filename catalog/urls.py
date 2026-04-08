from django.urls import path

from catalog import views

urlpatterns = [
    path("health/", views.health, name="health"),

    path("domains/", views.create_domain, name="create_domain"),          # POST
    path("domains/all/", views.list_domains, name="list_domains"),        # GET
    path("domains/search/", views.search_domains, name="search_domains"), # GET ?q=

    path("services/", views.create_service, name="create_service"),          # POST
    path("services/all/", views.list_services, name="list_services"),        # GET
    path("services/search/", views.search_services, name="search_services"), # GET ?q=
]
