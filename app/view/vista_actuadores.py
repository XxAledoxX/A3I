"""Actuadores de Científicos: posición, consigna y estado, y envío de consignas."""

import math
import time
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.view.dialogo_contrasena import pedir_contrasena
from app.view.estilos import PALETA
from app.view.indicador_actuador import (
    DURACION_DESLIZ,
    IndicadorActuador,
    deslizar,
    posicion_prevista,
)
from app.view.panel_equipos import ETIQUETAS_DISPOSITIVO
from app.view.panel_planta import poner_estado
from app.view.panel_seguridad import TarjetaActuador

MENSAJE_VACIA = "No tienes actuadores a tu cargo."
COLUMNAS_REJILLA = 3
# Lo que avanza el simulador en cada vuelta; lo cambia el controlador con config
PASO_SIMULADOR_S = 5
MILISEGUNDOS_ANIMACION = 30
MENSAJE_RESTRINGIDA = "La banda restringida necesita una solicitud autorizada"
MENSAJE_PROHIBIDA = "Consigna en banda prohibida"
MENSAJES_BANDA = {"restringida": MENSAJE_RESTRINGIDA, "prohibida": MENSAJE_PROHIBIDA}
# Iguales a los de fijar_consigna en db/018
MENSAJE_MOVIMIENTO = "El actuador todavía se está moviendo"
MENSAJE_ESPERA = "Espera {} s antes de dar otra orden"
MENSAJE_OTRO_PERMISO = "Tu permiso es para {} %"
# Para la pregunta de confirmación
NOMBRES_EN_FRASE = {
    "turbina": "la turbina",
    "bomba_agua": "la bomba de agua",
    "humidificador": "el humidificador",
}

# Los dos con "neutro": moverse no es un aviso
MOVIMIENTOS = {
    "inmovil": ("neutro", "Inmóvil"),
    "en_movimiento": ("neutro", "En movimiento"),
}


def banda_con_permiso(banda: str, elegida: int, autorizada: int | None) -> str:
    """Con permiso para exactamente ese valor, la restringida se trata como normal (RF-058)."""
    if banda == "restringida" and autorizada is not None and elegida == autorizada:
        return "normal"
    return banda


def aviso(banda: str, hay_cambio: bool, en_movimiento: bool = False,
          espera_s: int = 0) -> tuple[str, str] | None:
    """Un solo aviso por tarjeta: banda, luego movimiento o espera, luego cambio sin enviar.
    Sin cambio, el movimiento ya lo dice la fila de estado."""
    if banda == "prohibida":
        return "alarma", "Prohibida"
    if banda == "restringida":
        return "aviso", "Restringida"
    if en_movimiento and hay_cambio:
        return "neutro", "Espera a que pare"
    if espera_s > 0:
        return "neutro", f"Espera {espera_s} s"
    if hay_cambio:
        return "aviso", "Sin enviar"
    return None


class Animacion:
    """Posición dibujada de un actuador entre dos datos reales (RF-056). El ancla es el
    último dato real que cambió y su instante; el número de la tarjeta es siempre el real."""

    def __init__(self, paso_s: float = PASO_SIMULADOR_S) -> None:
        self.paso_s = paso_s
        self.real: float | None = None
        self.instante_real = 0.0
        self.consigna = 0
        self.velocidad = 0
        self.en_movimiento = False
        self.congelada = False
        self.origen = 0.0
        # Sin deslizamiento en curso
        self.instante_desliz = -math.inf

    def objetivo(self, ahora: float) -> float:
        if self.real is None:
            return 0.0
        if self.congelada:
            return self.real
        return posicion_prevista(self.real, self.consigna, self.velocidad, self.en_movimiento,
                                 ahora - self.instante_real, self.paso_s)

    def dibujada(self, ahora: float) -> float:
        return deslizar(self.origen, self.objetivo(ahora), ahora - self.instante_desliz)

    def dato(self, real: int, consigna: int, velocidad: int, en_movimiento: bool,
             ahora: float) -> None:
        """Un refresco. Con el mismo dato la predicción sigue desde el instante anterior."""
        if self.real is None:
            self.real, self.instante_real = real, ahora
        dibujada = self.dibujada(ahora)
        # Si el actuador llevaba tiempo quieto, sin esto saltaría de golpe al tope
        if (real != self.real or consigna != self.consigna
                or (en_movimiento and not self.en_movimiento)):
            self.real, self.instante_real = real, ahora
        self.consigna, self.velocidad, self.en_movimiento = consigna, velocidad, en_movimiento
        self.congelada = False
        self._deslizar_desde(dibujada, ahora)

    def congelar(self, ahora: float) -> None:
        """Sin conexión: vuelve a la última posición real y se queda ahí."""
        dibujada = self.dibujada(ahora)
        self.congelada = True
        self._deslizar_desde(dibujada, ahora)

    def se_mueve(self, ahora: float) -> bool:
        if ahora - self.instante_desliz < DURACION_DESLIZ:
            return True
        return (self.real is not None and not self.congelada and self.en_movimiento
                and self.velocidad > 0 and ahora - self.instante_real < self.paso_s
                and self.objetivo(ahora) != self.consigna)

    def _deslizar_desde(self, dibujada: float, ahora: float) -> None:
        # Solo si el dibujo no está ya donde toca: si no, frenaría la predicción
        if abs(dibujada - self.objetivo(ahora)) > 0.01:
            self.origen, self.instante_desliz = dibujada, ahora
        else:
            self.instante_desliz = -math.inf


class TarjetaActuadorPlanta(TarjetaActuador):
    """Tarjeta de Seguridad con el indicador y lo necesario para enviar la consigna.
    La consigna elegida es la de la rueda; la guardada, la que llega de la BD."""

    envio_pedido = Signal(str, int)
    envio_rechazado = Signal(str)

    def __init__(self, nombre: str, reloj: Callable[[], float] = time.monotonic) -> None:
        super().__init__(ETIQUETAS_DISPOSITIVO.get(nombre, nombre))
        self.clave = nombre
        self.reloj = reloj
        self.animacion = Animacion()
        self.guardada: int | None = None
        self.en_movimiento = False
        self.espera_s = 0

        self.indicador = IndicadorActuador()
        self.indicador.consigna_elegida.connect(self._mostrar_elegida)

        texto_posicion = QLabel("Posición")
        texto_posicion.setProperty("tipo", "etiqueta")
        self.posicion = QLabel("—")
        self.posicion.setProperty("tipo", "valor")
        columna_posicion = QVBoxLayout()
        columna_posicion.setSpacing(0)
        columna_posicion.addWidget(texto_posicion)
        columna_posicion.addWidget(self.posicion)
        # Del color de la flecha de la consigna
        triangulo = QLabel("▲")
        triangulo.setStyleSheet(f"color: {PALETA['turquesa']};")
        self.consigna = QLabel()
        self.consigna.setProperty("tipo", "etiqueta")
        fila_valores = QHBoxLayout()
        fila_valores.addLayout(columna_posicion)
        fila_valores.addStretch()
        fila_valores.addWidget(triangulo, 0, Qt.AlignBottom)
        fila_valores.addWidget(self.consigna, 0, Qt.AlignBottom)

        self.menos = QPushButton("−")
        self.mas = QPushButton("+")
        for boton, paso in ((self.menos, -1), (self.mas, 1)):
            boton.setProperty("tipo", "secundario")
            boton.clicked.connect(lambda _=False, paso=paso: self._mover(paso))
        self.movimiento = QLabel()
        self.consigna_autorizada: int | None = None
        self.permiso = QLabel()
        self.permiso.hide()
        self.aviso = QLabel()
        # Con el estilo puesto desde el principio, el tamaño ya cuenta el relleno
        poner_estado(self.aviso, "aviso", "")
        self.aviso.hide()
        self.enviar = QPushButton("Enviar")
        self.enviar.setProperty("tipo", "primario")
        self.enviar.clicked.connect(self._pedir_envio)
        # Estado del equipo y movimiento en una fila; la orden en otra
        self.fila_estado.insertWidget(1, self.movimiento)
        self.fila_estado.insertWidget(2, self.permiso)
        fila_orden = QHBoxLayout()
        fila_orden.addWidget(self.menos)
        fila_orden.addWidget(self.mas)
        fila_orden.addWidget(self.aviso, 0, Qt.AlignVCenter)
        fila_orden.addStretch()
        fila_orden.addWidget(self.enviar)

        self.layout_tarjeta.insertWidget(1, self.indicador)
        self.layout_tarjeta.insertLayout(2, fila_valores)
        self.layout_tarjeta.addLayout(fila_orden)
        self.layout_tarjeta.addStretch()
        self._mostrar_elegida(self.elegida())

    def elegida(self) -> int:
        return self.indicador.consigna

    def hay_cambio(self) -> bool:
        return self.guardada is not None and self.elegida() != self.guardada

    def actualizar(self, actuador: dict | None) -> None:
        """La elegida sigue a la guardada salvo que haya un cambio sin enviar."""
        super().actualizar(actuador)
        if actuador is None:
            return
        # El número es siempre el real; el arco puede ir por delante
        self.posicion.setText(f"{actuador['posicion']} %")
        ahora = self.reloj()
        self.animacion.dato(actuador["posicion"], actuador["consigna"],
                            actuador.get("velocidad", 0),
                            actuador["movimiento"] == "en_movimiento", ahora)
        self.indicador.poner_posicion(self.animacion.dibujada(ahora))
        self.indicador.poner_bandas(actuador["max_normal"], actuador["max_restringida"])
        if not self.hay_cambio():
            self.indicador.poner_consigna(actuador["consigna"])
        self.guardada = actuador["consigna"]
        movimiento = actuador["movimiento"]
        self.en_movimiento = movimiento == "en_movimiento"
        # La BD manda: corrige la cuenta atrás de la vista en cada refresco
        self.espera_s = actuador.get("espera_restante_s", 0)
        self.consigna_autorizada = actuador.get("consigna_autorizada")
        if self.consigna_autorizada is not None:
            poner_estado(self.permiso, "ok", f"Permiso para {self.consigna_autorizada} %")
        self.permiso.setVisible(self.consigna_autorizada is not None)
        poner_estado(self.movimiento, *MOVIMIENTOS.get(movimiento, ("neutro", movimiento)))
        self._mostrar_elegida(self.elegida())

    def consigna_enviada(self, valor: int) -> None:
        self.guardada = valor
        self._mostrar_elegida(self.elegida())

    def animar(self, ahora: float) -> bool:
        """Vuelve a dibujar la posición; devuelve si todavía se mueve."""
        self.indicador.poner_posicion(self.animacion.dibujada(ahora))
        return self.animacion.se_mueve(ahora)

    def congelar(self, ahora: float) -> None:
        self.animacion.congelar(ahora)

    def restar_segundo(self) -> None:
        self.espera_s = max(0, self.espera_s - 1)
        self._mostrar_elegida(self.elegida())

    def _mover(self, paso: int) -> None:
        self.indicador.rueda.setValue(self.elegida() + paso)

    def _mostrar_elegida(self, valor: int) -> None:
        self.consigna.setText(f"Consigna {valor} %")
        estado = aviso(self.banda(), self.hay_cambio(), self.en_movimiento, self.espera_s)
        if estado is not None:
            poner_estado(self.aviso, *estado)
        self.aviso.setVisible(estado is not None)

    def banda(self) -> str:
        return banda_con_permiso(self.indicador.banda_consigna(), self.elegida(),
                                 self.consigna_autorizada)

    def usa_permiso(self) -> bool:
        return self.banda() != self.indicador.banda_consigna()

    def _pedir_envio(self) -> None:
        """Explica por qué no envía; fuera de la banda normal solo llega a la BD con
        el permiso para ese valor."""
        mensaje = MENSAJES_BANDA.get(self.banda())
        if mensaje == MENSAJE_RESTRINGIDA and self.consigna_autorizada is not None:
            mensaje = MENSAJE_OTRO_PERMISO.format(self.consigna_autorizada)
        if mensaje is None and self.en_movimiento:
            mensaje = MENSAJE_MOVIMIENTO
        elif mensaje is None and self.espera_s > 0:
            mensaje = MENSAJE_ESPERA.format(self.espera_s)
        if mensaje is not None:
            self.envio_rechazado.emit(mensaje)
        elif self.hay_cambio():
            self.envio_pedido.emit(self.clave, self.elegida())


class VistaActuadores(QWidget):
    """Una tarjeta por actuador. El controlador del panel le pasa los datos con
    mostrar_actuadores en cada refresco; el de actuadores envía las consignas."""

    consigna_pedida = Signal(str, int)
    # nombre, valor y contraseña: la orden que usa un permiso (RF-059)
    consigna_restringida_pedida = Signal(str, int, str)

    def __init__(self, titulo: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)

        etiqueta = QLabel(titulo)
        etiqueta.setProperty("tipo", "titulo")
        layout.addWidget(etiqueta)

        self.mensaje = QLabel()
        self.mensaje.setProperty("tipo", "error")
        self.mensaje.setWordWrap(True)
        self.mensaje.hide()
        layout.addWidget(self.mensaje)

        self.vacia = QLabel(MENSAJE_VACIA)
        self.vacia.setProperty("tipo", "nota")
        self.vacia.hide()
        layout.addWidget(self.vacia)

        self.rejilla = QGridLayout()
        self.rejilla.setSpacing(16)
        layout.addLayout(self.rejilla)
        layout.addStretch()

        # Por nombre del actuador; se crean la primera vez que llegan
        self.tarjetas: dict[str, TarjetaActuadorPlanta] = {}
        self.paso_simulador_s: float = PASO_SIMULADOR_S
        # Se puede cambiar en las pruebas para no esperar de verdad
        self.reloj: Callable[[], float] = time.monotonic

        # Una sola animación para todas las tarjetas; se para si nada se mueve
        self.animador = QTimer(self)
        self.animador.setInterval(MILISEGUNDOS_ANIMACION)
        self.animador.timeout.connect(self._animar)

        # Una sola cuenta atrás para todas las tarjetas
        self.temporizador = QTimer(self)
        self.temporizador.setInterval(1000)
        self.temporizador.timeout.connect(self._contar)

    def mostrar_actuadores(self, actuadores: list[dict]) -> None:
        """Actualiza las tarjetas sin crearlas de nuevo; oculta las que ya no llegan."""
        self.vacia.setVisible(not actuadores)
        nombres = set()
        for actuador in actuadores:
            nombre = actuador["nombre"]
            nombres.add(nombre)
            tarjeta = self.tarjetas.get(nombre)
            if tarjeta is None:
                tarjeta = TarjetaActuadorPlanta(nombre, lambda: self.reloj())
                tarjeta.animacion.paso_s = self.paso_simulador_s
                tarjeta.envio_pedido.connect(self.pedir_envio)
                tarjeta.envio_rechazado.connect(self.mostrar_error)
                # Al elegir otra consigna el error anterior ya no viene a cuento
                tarjeta.indicador.consigna_elegida.connect(self.mensaje.hide)
                fila, columna = divmod(len(self.tarjetas), COLUMNAS_REJILLA)
                self.rejilla.addWidget(tarjeta, fila, columna)
                self.tarjetas[nombre] = tarjeta
            tarjeta.actualizar(actuador)
            tarjeta.show()
        for nombre, tarjeta in self.tarjetas.items():
            if nombre not in nombres:
                tarjeta.hide()
        self._ajustar_temporizador()
        self._ajustar_animacion()

    def poner_paso_simulador(self, segundos: float) -> None:
        self.paso_simulador_s = segundos
        for tarjeta in self.tarjetas.values():
            tarjeta.animacion.paso_s = segundos

    def sin_conexion(self) -> None:
        """RF-018: los dibujos vuelven a la última posición real y se quedan ahí."""
        ahora = self.reloj()
        for tarjeta in self.tarjetas.values():
            tarjeta.congelar(ahora)
        self._ajustar_animacion()

    def _animar(self) -> None:
        ahora = self.reloj()
        moviendo = [tarjeta.animar(ahora) for tarjeta in self.tarjetas.values()]
        if not any(moviendo):
            self.animador.stop()

    def _ajustar_animacion(self) -> None:
        ahora = self.reloj()
        if any(t.animacion.se_mueve(ahora) for t in self.tarjetas.values()):
            if not self.animador.isActive():
                self.animador.start()
        else:
            self.animador.stop()

    def _contar(self) -> None:
        for tarjeta in self.tarjetas.values():
            if tarjeta.espera_s > 0:
                tarjeta.restar_segundo()
        self._ajustar_temporizador()

    def _ajustar_temporizador(self) -> None:
        if any(t.espera_s > 0 for t in self.tarjetas.values()):
            if not self.temporizador.isActive():
                self.temporizador.start()
        else:
            self.temporizador.stop()

    def pedir_envio(self, nombre: str, valor: int) -> None:
        en_frase = NOMBRES_EN_FRASE.get(nombre, nombre)
        pregunta = f"¿Poner {en_frase} al {valor} %?"
        tarjeta = self.tarjetas.get(nombre)
        if tarjeta is not None and tarjeta.usa_permiso():
            contrasena = self.pedir_contrasena(f"{pregunta} Se usará tu permiso.")
            if contrasena is not None:
                self.consigna_restringida_pedida.emit(nombre, valor, contrasena)
        elif self.confirmar(pregunta):
            self.consigna_pedida.emit(nombre, valor)

    def pedir_contrasena(self, pregunta: str) -> str | None:
        """La contraseña, o None si se cancela."""
        datos = pedir_contrasena(self, "Enviar consigna", pregunta)
        return datos[1] if datos is not None else None

    def confirmar(self, pregunta: str) -> bool:
        respuesta = QMessageBox.question(self, "Enviar consigna", pregunta)
        return respuesta == QMessageBox.Yes

    def mostrar_error(self, texto: str) -> None:
        self.mensaje.setText(texto)
        self.mensaje.show()

    def consigna_enviada(self, nombre: str, valor: int) -> None:
        self.mensaje.hide()
        tarjeta = self.tarjetas.get(nombre)
        if tarjeta is not None:
            tarjeta.consigna_enviada(valor)


if __name__ == "__main__":
    # Demo con datos inventados: python -m app.view.vista_actuadores
    import sys

    from PySide6.QtWidgets import QApplication

    from app.view.estilos import aplicar_estilos

    app = QApplication(sys.argv)
    aplicar_estilos(app)
    vista = VistaActuadores("Actuadores")
    vista.mostrar_actuadores([
        {"nombre": "turbina", "sector": "critico", "posicion": 40, "consigna": 60,
         "movimiento": "en_movimiento", "estado": "operativo",
         "max_normal": 70, "max_restringida": 90},
        {"nombre": "bomba_agua", "sector": "cientifico", "posicion": 80, "consigna": 80,
         "movimiento": "inmovil", "estado": "operativo", "max_normal": 80, "max_restringida": 95},
        {"nombre": "humidificador", "sector": "cientifico", "posicion": 0, "consigna": 0,
         "movimiento": "inmovil", "estado": "a_revisar",
         "max_normal": 60, "max_restringida": 85},
    ])
    vista.resize(1134, 700)
    vista.show()
    sys.exit(app.exec())
