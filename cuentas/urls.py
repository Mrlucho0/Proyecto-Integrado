from django.urls import path

from . import views

app_name = "cuentas"
urlpatterns = [
    path("", views.panel, name="panel"),
    path("ingresar/", views.iniciar_sesion, name="login"),
    path("verificar/", views.verificar, name="verificar"),
    path("salir/", views.cerrar_sesion, name="salir"),
    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/nuevo/", views.crear_usuario, name="crear_usuario"),
    path("usuarios/<int:pk>/desbloquear/", views.desbloquear, name="desbloquear"),
    path("usuarios/<int:pk>/reiniciar-2fa/", views.reiniciar_2fa, name="reiniciar_2fa"),
]
