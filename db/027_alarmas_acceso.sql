-- Alarmas de acceso (RF-071, HU-21): intento de acceso denegado, cámara caída y
-- barrera en fallo. Seguridad las ve por prioridad y las marca como atendidas;
-- queda apuntado quién y cuándo, también en el registro de auditoría

SET NAMES utf8mb4;
USE a3i;

CREATE TABLE alarma_acceso (
    id_alarma       INT          NOT NULL AUTO_INCREMENT,
    tipo            ENUM('acceso_denegado', 'camara_caida', 'barrera_fallo') NOT NULL,
    prioridad       ENUM('alta', 'media') NOT NULL,
    id_dispositivo  INT          NOT NULL,
    -- Quién intentó el acceso; NULL en las de estado del equipo
    id_usuario      INT          NULL,
    id_solicitud    INT          NULL,
    detalle         VARCHAR(255) NULL,
    fecha           DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    id_atendida_por INT          NULL,
    fecha_atendida  DATETIME     NULL,
    CONSTRAINT pk_alarma_acceso         PRIMARY KEY (id_alarma),
    CONSTRAINT fk_alarma_dispositivo    FOREIGN KEY (id_dispositivo)
        REFERENCES dispositivo (id_dispositivo) ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_alarma_usuario        FOREIGN KEY (id_usuario)
        REFERENCES usuario (id_usuario) ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT fk_alarma_solicitud      FOREIGN KEY (id_solicitud)
        REFERENCES solicitud (id_solicitud) ON UPDATE RESTRICT ON DELETE RESTRICT,
    -- ON UPDATE RESTRICT: MariaDB no deja un CHECK sobre una columna con ON UPDATE CASCADE
    CONSTRAINT fk_alarma_atendida       FOREIGN KEY (id_atendida_por)
        REFERENCES usuario (id_usuario) ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT ck_alarma_atendida
        CHECK ((id_atendida_por IS NULL) = (fecha_atendida IS NULL)),
    INDEX ix_alarma_pendiente (id_atendida_por, prioridad, fecha)
) ENGINE = InnoDB;

DELIMITER //

-- Sin GRANT: solo la llaman los triggers y abrir_barrera
CREATE PROCEDURE nueva_alarma_acceso(IN p_tipo VARCHAR(20), IN p_id_dispositivo INT,
                                     IN p_id_usuario INT, IN p_id_solicitud INT,
                                     IN p_detalle VARCHAR(255))
BEGIN
    -- Las del estado del equipo no se repiten mientras haya una sin atender;
    -- los intentos denegados cuentan todos (HU-23: cada intento queda registrado)
    IF p_tipo = 'acceso_denegado'
       OR NOT EXISTS (SELECT 1 FROM alarma_acceso
                      WHERE tipo = p_tipo AND id_dispositivo = p_id_dispositivo
                        AND id_atendida_por IS NULL) THEN
        INSERT INTO alarma_acceso (tipo, prioridad, id_dispositivo, id_usuario, id_solicitud,
                                   detalle)
        VALUES (p_tipo, IF(p_tipo = 'acceso_denegado', 'media', 'alta'), p_id_dispositivo,
                p_id_usuario, p_id_solicitud, p_detalle);
    END IF;
END //

-- Cámara sin conexión o barrera a revisar o sin conexión
CREATE TRIGGER alarma_estado_dispositivo AFTER UPDATE ON dispositivo
FOR EACH ROW
BEGIN
    IF NEW.estado <> OLD.estado THEN
        IF NEW.nombre = 'camara' AND NEW.estado = 'sin_conexion' THEN
            CALL nueva_alarma_acceso('camara_caida', NEW.id_dispositivo, NULL, NULL,
                                     'La cámara ha perdido la conexión');
        ELSEIF NEW.nombre = 'barrera' AND NEW.estado IN ('a_revisar', 'sin_conexion') THEN
            CALL nueva_alarma_acceso('barrera_fallo', NEW.id_dispositivo, NULL, NULL,
                                     CONCAT('Barrera en estado ', NEW.estado));
        END IF;
    END IF;
END //

-- La de 023 con un cambio: si el permiso no vale, además de rechazarlo deja una
-- alarma de acceso denegado. Con autocommit, la alarma se guarda aunque luego falle
DROP PROCEDURE abrir_barrera //

CREATE PROCEDURE abrir_barrera(IN p_id_usuario INT, IN p_id_solicitud INT)
BEGIN
    DECLARE v_barrera INT;
    DECLARE v_consigna TINYINT UNSIGNED;
    DECLARE v_tipo VARCHAR(30);
    DECLARE v_estado VARCHAR(20);
    DECLARE v_fase VARCHAR(20);
    DECLARE v_fin DATETIME;
    DECLARE v_apertura DATETIME;
    DECLARE v_motivo VARCHAR(128);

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
        SET v_motivo = 'Hace falta un permiso de acceso a un sector';
    ELSEIF v_estado = 'caducada' THEN
        SET v_motivo = 'El permiso ha caducado';
    ELSEIF v_estado <> 'aceptada' OR v_fase = 'cierre' THEN
        SET v_motivo = 'El permiso no está activo';
    ELSEIF v_fase = 'ejecucion' AND NOW() >= v_fin THEN
        SET v_motivo = 'El permiso ha agotado su tiempo';
    ELSEIF v_apertura IS NOT NULL THEN
        SET v_motivo = 'Este permiso ya ha abierto la barrera';
    END IF;
    IF v_motivo IS NOT NULL THEN
        CALL nueva_alarma_acceso('acceso_denegado', v_barrera, p_id_usuario,
                                 IF(v_tipo IS NULL, NULL, p_id_solicitud), v_motivo);
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_motivo;
    END IF;
    IF v_consigna = 100 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La barrera ya está abierta';
    END IF;

    -- Lo que impide abrir dos veces con el mismo permiso es el ROW_COUNT
    UPDATE solicitud
    SET fecha_apertura = NOW(), id_usuario_apertura = p_id_usuario
    WHERE id_solicitud = p_id_solicitud AND fecha_apertura IS NULL;
    IF ROW_COUNT() = 0 THEN
        CALL nueva_alarma_acceso('acceso_denegado', v_barrera, p_id_usuario, p_id_solicitud,
                                 'Este permiso ya ha abierto la barrera');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este permiso ya ha abierto la barrera';
    END IF;

    UPDATE actuador
    SET consigna = 100, fecha_consigna = NOW(), id_usuario_consigna = p_id_usuario,
        movimiento = IF(posicion <> 100, 'en_movimiento', 'inmovil')
    WHERE id_dispositivo = v_barrera;
END //

CREATE FUNCTION es_de_seguridad(p_id_usuario INT) RETURNS BOOLEAN
READS SQL DATA
BEGIN
    RETURN usuario_conectado(p_id_usuario)
           AND EXISTS (SELECT 1 FROM usuario
                       WHERE id_usuario = p_id_usuario AND perfil = 'seguridad');
END //

-- Las sin atender, las de prioridad alta primero; y las atendidas en las últimas 24 h
CREATE PROCEDURE alarmas_acceso(IN p_id_usuario INT)
BEGIN
    IF NOT es_de_seguridad(p_id_usuario) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    SELECT al.id_alarma, al.tipo, al.prioridad, d.nombre AS dispositivo,
           s.nombre AS sector, u.login AS usuario, al.detalle, al.fecha,
           aten.login AS atendida_por, al.fecha_atendida
    FROM alarma_acceso al
    JOIN dispositivo d ON d.id_dispositivo = al.id_dispositivo
    JOIN sector s ON s.id_sector = d.id_sector
    LEFT JOIN usuario u ON u.id_usuario = al.id_usuario
    LEFT JOIN usuario aten ON aten.id_usuario = al.id_atendida_por
    WHERE al.id_atendida_por IS NULL
       OR al.fecha_atendida >= NOW() - INTERVAL 24 HOUR
    ORDER BY al.id_atendida_por IS NOT NULL, al.prioridad = 'alta' DESC, al.fecha DESC,
             al.id_alarma DESC;
END //

CREATE PROCEDURE atender_alarma_acceso(IN p_id_usuario INT, IN p_id_alarma INT)
BEGIN
    IF NOT es_de_seguridad(p_id_usuario) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM alarma_acceso WHERE id_alarma = p_id_alarma) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Alarma no válida';
    END IF;

    UPDATE alarma_acceso
    SET id_atendida_por = p_id_usuario, fecha_atendida = NOW()
    WHERE id_alarma = p_id_alarma AND id_atendida_por IS NULL;
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La alarma ya está atendida';
    END IF;
END //

-- Auditoría: la alarma y quién la atiende
CREATE TRIGGER registrar_alarma_acceso AFTER INSERT ON alarma_acceso
FOR EACH ROW
BEGIN
    CALL a3i_auditoria.apuntar(NEW.id_usuario, 'alarma_acceso', 'alarma_acceso',
                               NEW.id_alarma, CONCAT(NEW.tipo, ': ', IFNULL(NEW.detalle, '')));
END //

CREATE TRIGGER registrar_atender_alarma AFTER UPDATE ON alarma_acceso
FOR EACH ROW
BEGIN
    IF NEW.id_atendida_por IS NOT NULL AND OLD.id_atendida_por IS NULL THEN
        CALL a3i_auditoria.apuntar(NEW.id_atendida_por, 'atender_alarma_acceso',
                                   'alarma_acceso', NEW.id_alarma, NEW.tipo);
    END IF;
END //

DELIMITER ;

-- Al borrar y crear abrir_barrera se pierde su GRANT del 023
GRANT EXECUTE ON PROCEDURE a3i.abrir_barrera TO
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.alarmas_acceso TO
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.atender_alarma_acceso TO
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';

FLUSH PRIVILEGES;
