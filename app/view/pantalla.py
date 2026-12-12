"""Tamaño de las ventanas según la pantalla (RF-019)."""

from PySide6.QtWidgets import QWidget


def ajustar_a_pantalla(ventana: QWidget, ancho: int, alto: int) -> None:
    """Abre la ventana con ese tamaño, o con el de la pantalla si es más pequeña."""
    pantalla = ventana.screen().availableGeometry()
    ventana.resize(min(ancho, pantalla.width()), min(alto, pantalla.height()))
