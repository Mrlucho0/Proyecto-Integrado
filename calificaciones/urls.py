from django.urls import path

from . import views

app_name = "calificaciones"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("nueva/", views.nueva, name="nueva"),
    path("nueva/desde/<int:desde>/", views.nueva, name="nueva_desde"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/editar/", views.editar, name="editar"),
    path("<int:pk>/eliminar/", views.eliminar, name="eliminar"),
    path("historico/", views.historico, name="historico"),
    path("parametros/", views.parametros, name="parametros"),
]
