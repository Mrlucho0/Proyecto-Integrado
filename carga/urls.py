from django.urls import path

from . import views

app_name = "carga"
urlpatterns = [
    path("", views.subir, name="subir"),
    path("<int:pk>/", views.previsualizar, name="previsualizar"),
    path("<int:pk>/confirmar/", views.confirmar, name="confirmar"),
    path("<int:pk>/cancelar/", views.cancelar, name="cancelar"),
]
