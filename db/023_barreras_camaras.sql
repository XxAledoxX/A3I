-- Barrera y cámara del sector general (RF-061, 063, 065, 068, 069).
-- Abrir la barrera gasta el permiso de acceso_sector de quien pasa: una apertura por
-- permiso. Cerrar es libre. Solo se cambia la consigna; la posición la mueve el simulador

SET NAMES utf8mb4;
USE a3i;

-- acceso_sector no tiene fila en objetivo_solicitud, así que la marca va en la solicitud.
-- Abrir no cambia la fase: el permiso sigue y se cierra como siempre
ALTER TABLE solicitud
    ADD COLUMN fecha_apertura      DATETIME NULL,
    ADD COLUMN id_usuario_apertura INT      NULL,
    -- ON UPDATE RESTRICT: MariaDB no deja un CHECK sobre una columna con ON UPDATE CASCADE
    ADD CONSTRAINT fk_solicitud_apertura FOREIGN KEY (id_usuario_apertura)
        REFERENCES usuario (id_usuario)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    ADD CONSTRAINT ck_solicitud_apertura
        CHECK ((fecha_apertura IS NULL) = (id_usuario_apertura IS NULL));

-- Orientación y zoom de la cámara, con quién los cambió por última vez
CREATE TABLE camara (
    id_dispositivo    INT               NOT NULL,
    giro              SMALLINT          NOT NULL DEFAULT 0,
    inclinacion       SMALLINT          NOT NULL DEFAULT 0,
    zoom              TINYINT UNSIGNED  NOT NULL DEFAULT 1,
    fecha_cambio      DATETIME          NULL,
    id_usuario_cambio INT               NULL,
    CONSTRAINT pk_camara             PRIMARY KEY (id_dispositivo),
    CONSTRAINT fk_camara_dispositivo FOREIGN KEY (id_dispositivo)
        REFERENCES actuador (id_dispositivo)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_camara_usuario     FOREIGN KEY (id_usuario_cambio)
        REFERENCES usuario (id_usuario)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT ck_camara_giro        CHECK (giro BETWEEN -90 AND 90),
    CONSTRAINT ck_camara_inclinacion CHECK (inclinacion BETWEEN -30 AND 30),
    CONSTRAINT ck_camara_zoom        CHECK (zoom BETWEEN 1 AND 4)
) ENGINE = InnoDB;

INSERT INTO camara (id_dispositivo)
SELECT id_dispositivo FROM dispositivo WHERE nombre = 'camara';

DELIMITER //

-- True si el usuario está activo y conectado con el usuario de BD de su perfil
CREATE FUNCTION usuario_conectado(p_id_usuario INT) RETURNS BOOLEAN
READS SQL DATA
BEGIN
    RETURN EXISTS (SELECT 1 FROM usuario u
                   WHERE u.id_usuario = p_id_usuario
                     AND u.estado = 'activo'
                     AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1));
END //

-- Permisos de acceso_sector que todavía abren la barrera, de cualquier perfil
CREATE PROCEDURE accesos_autorizados(IN p_id_usuario INT)
BEGIN
    DECLARE v_barrera INT;

    SELECT id_dispositivo INTO v_barrera FROM dispositivo WHERE nombre = 'barrera';
    IF NOT usuario_conectado(p_id_usuario) OR NOT puede_manejar(p_id_usuario, v_barrera) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    CALL caducar_permisos();

    SELECT s.id_solicitud, u.nombre AS solicitante, u.login, u.perfil,
           se.nombre AS sector, s.fase,
           IF(s.fase = 'autorizada', s.fecha_caducidad,
              s.fecha_inicio + INTERVAL s.duracion_min MINUTE) AS fecha_limite
    FROM solicitud s
    JOIN usuario u ON u.id_usuario = s.id_solicitante
    JOIN sector se ON se.id_sector = s.id_sector
    WHERE s.tipo = 'acceso_sector'
      AND s.estado = 'aceptada'
      AND s.fecha_apertura IS NULL
      AND (s.fase = 'autorizada'
           OR (s.fase = 'ejecucion'
               AND NOW() < s.fecha_inicio + INTERVAL s.duracion_min MINUTE))
    ORDER BY fecha_limite, s.id_solicitud;
END //

CREATE PROCEDURE abrir_barrera(IN p_id_usuario INT, IN p_id_solicitud INT)
BEGIN
    DECLARE v_barrera INT;
    DECLARE v_consigna TINYINT UNSIGNED;
    DECLARE v_tipo VARCHAR(30);
    DECLARE v_estado VARCHAR(20);
    DECLARE v_fase VARCHAR(20);
    DECLARE v_fin DATETIME;
    DECLARE v_apertura DATETIME;

    SELECT a.id_dispositivo, a.consigna INTO v_barrera, v_consigna
    FROM actuador a
    JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
    WHERE d.nombre = 'barrera';
    IF NOT usuario_conectado(p_id_usuario) OR NOT puede_manejar(p_id_usuario, v_barrera) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    CALL caducar_permisos();

    SELECT tipo, estado, fase, fecha_inicio + INTERVAL duracion_min MINUTE, fecha_apertura
      INTO v_tipo, v_estado, v_fase, v_fin, v_apertura
    FROM solicitud
    WHERE id_solicitud = p_id_solicitud;
    IF v_tipo IS NULL OR v_tipo <> 'acceso_sector' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Hace falta un permiso de acceso a un sector';
    END IF;
    IF v_estado = 'caducada' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ha caducado';
    END IF;
    IF v_estado <> 'aceptada' OR v_fase = 'cierre' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso no está activo';
    END IF;
    IF v_fase = 'ejecucion' AND NOW() >= v_fin THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ha agotado su tiempo';
    END IF;
    IF v_apertura IS NOT NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este permiso ya ha abierto la barrera';
    END IF;
    IF v_consigna = 100 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La barrera ya está abierta';
    END IF;

    -- Lo que impide abrir dos veces con el mismo permiso es el ROW_COUNT
    UPDATE solicitud
    SET fecha_apertura = NOW(), id_usuario_apertura = p_id_usuario
    WHERE id_solicitud = p_id_solicitud AND fecha_apertura IS NULL;
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este permiso ya ha abierto la barrera';
    END IF;

    UPDATE actuador
    SET consigna = 100, fecha_consigna = NOW(), id_usuario_consigna = p_id_usuario,
        movimiento = IF(posicion <> 100, 'en_movimiento', 'inmovil')
    WHERE id_dispositivo = v_barrera;
END //

CREATE PROCEDURE cerrar_barrera(IN p_id_usuario INT)
BEGIN
    DECLARE v_barrera INT;
    DECLARE v_consigna TINYINT UNSIGNED;

    SELECT a.id_dispositivo, a.consigna INTO v_barrera, v_consigna
    FROM actuador a
    JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
    WHERE d.nombre = 'barrera';
    IF NOT usuario_conectado(p_id_usuario) OR NOT puede_manejar(p_id_usuario, v_barrera) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;
    IF v_consigna = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La barrera ya está cerrada';
    END IF;

    UPDATE actuador
    SET consigna = 0, fecha_consigna = NOW(), id_usuario_consigna = p_id_usuario,
        movimiento = IF(posicion <> 0, 'en_movimiento', 'inmovil')
    WHERE id_dispositivo = v_barrera;
END //

-- En el sector general (nivel 1) ver y manejar piden lo mismo, así que vale puede_manejar
CREATE PROCEDURE estado_camara(IN p_id_usuario INT)
BEGIN
    SELECT d.nombre, d.estado, c.giro, c.inclinacion, c.zoom, c.fecha_cambio
    FROM camara c
    JOIN dispositivo d ON d.id_dispositivo = c.id_dispositivo
    WHERE usuario_conectado(p_id_usuario)
      AND puede_manejar(p_id_usuario, c.id_dispositivo);
END //

CREATE PROCEDURE mover_camara(IN p_id_usuario INT, IN p_giro SMALLINT,
                              IN p_inclinacion SMALLINT, IN p_zoom TINYINT)
BEGIN
    DECLARE v_camara INT;

    SELECT id_dispositivo INTO v_camara FROM dispositivo WHERE nombre = 'camara';
    IF NOT usuario_conectado(p_id_usuario) OR NOT puede_manejar(p_id_usuario, v_camara) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;
    IF p_giro IS NULL OR p_giro NOT BETWEEN -90 AND 90 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El giro tiene que estar entre -90 y 90';
    END IF;
    IF p_inclinacion IS NULL OR p_inclinacion NOT BETWEEN -30 AND 30 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La inclinación tiene que estar entre -30 y 30';
    END IF;
    IF p_zoom IS NULL OR p_zoom NOT BETWEEN 1 AND 4 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El zoom tiene que estar entre 1 y 4';
    END IF;

    UPDATE camara
    SET giro = p_giro, inclinacion = p_inclinacion, zoom = p_zoom,
        fecha_cambio = NOW(), id_usuario_cambio = p_id_usuario
    WHERE id_dispositivo = v_camara;
END //

DELIMITER ;

-- La barrera y la cámara son del sector general, de Seguridad
GRANT EXECUTE ON PROCEDURE a3i.accesos_autorizados TO
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.abrir_barrera TO
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.cerrar_barrera TO
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.estado_camara TO
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.mover_camara TO
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';

FLUSH PRIVILEGES;
