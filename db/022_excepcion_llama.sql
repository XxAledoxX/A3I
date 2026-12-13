-- Excepción de Tech con los detectores de llama (RF-043, CU-27): un Tech del
-- sector del detector lo pone en mantenimiento o lo marca operativo sin nivel
-- ni solicitud, con un motivo, y se avisa a los jefes de Seguridad y de Tech

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
USE a3i;

-- Los avisos de la llama van en la misma tabla que los de RF-006 (012)
ALTER TABLE notificacion
    MODIFY tipo ENUM('bloqueo_cuenta', 'cambio_llama') NOT NULL,
    ADD COLUMN detalle VARCHAR(300) NULL;

-- Quién cambió el estado del dispositivo por última vez, para el registro (025)
ALTER TABLE dispositivo
    ADD COLUMN id_usuario_estado INT NULL,
    ADD CONSTRAINT fk_dispositivo_usuario_estado FOREIGN KEY (id_usuario_estado)
        REFERENCES usuario (id_usuario) ON UPDATE RESTRICT ON DELETE RESTRICT;

DELIMITER //

CREATE PROCEDURE cambiar_estado_llama(IN p_id_usuario INT, IN p_dispositivo VARCHAR(50),
                                      IN p_estado VARCHAR(20), IN p_motivo VARCHAR(255))
BEGIN
    DECLARE v_id_sector INT;
    DECLARE v_id_dispositivo INT;
    DECLARE v_estado VARCHAR(20);

    SELECT u.id_sector INTO v_id_sector
    FROM usuario u
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND u.perfil = 'tech'
      AND SUBSTRING_INDEX(USER(), '@', 1) = 'a3i_tech';
    IF v_id_sector IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    -- Solo detectores de llama y de su sector: en otro sector hace falta solicitud
    SELECT d.id_dispositivo, d.estado INTO v_id_dispositivo, v_estado
    FROM dispositivo d
    JOIN variable v ON v.id_sensor = d.id_dispositivo
    WHERE d.nombre = p_dispositivo
      AND v.nombre = 'llama'
      AND d.id_sector = v_id_sector;
    IF v_id_dispositivo IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Solo puedes cambiar los detectores de llama de tu sector';
    END IF;

    IF p_estado IS NULL OR p_estado NOT IN ('operativo', 'mantenimiento') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Estado no válido';
    END IF;
    IF p_motivo IS NULL OR TRIM(p_motivo) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El motivo es obligatorio';
    END IF;
    IF v_estado = p_estado THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El detector ya está en ese estado';
    END IF;

    -- Sin autor antes del cambio: así el trigger del 025 ve que se pone ahora
    UPDATE dispositivo SET id_usuario_estado = NULL WHERE id_dispositivo = v_id_dispositivo;
    UPDATE dispositivo
    SET estado = p_estado, id_usuario_estado = p_id_usuario
    WHERE id_dispositivo = v_id_dispositivo AND estado = v_estado;
    -- Si no ha cambiado nada, otro se ha adelantado
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El detector ha cambiado; vuelve a cargarlo';
    END IF;

    -- Jefe y subjefe de perfil de Seguridad y de Tech, sin avisarse a sí mismo
    INSERT INTO notificacion (id_destinatario, tipo, id_usuario_afectado, detalle)
    SELECT d.id_usuario, 'cambio_llama', p_id_usuario,
           CONCAT(IF(p_estado = 'mantenimiento', 'En mantenimiento', 'Operativo'),
                  ': ', TRIM(p_motivo))
    FROM usuario d
    WHERE d.rango IN ('jefe_perfil', 'subjefe_perfil')
      AND d.perfil IN ('seguridad', 'tech')
      AND d.id_usuario <> p_id_usuario;
END //

DELIMITER ;

-- mis_notificaciones (012) con el detalle, para que la app sepa qué enseñar
DROP PROCEDURE mis_notificaciones;

DELIMITER //

CREATE PROCEDURE mis_notificaciones(IN p_id_usuario INT)
BEGIN
    SELECT n.id_notificacion, n.tipo, n.fecha, n.detalle,
           a.nombre AS nombre_afectado, a.login AS login_afectado
    FROM usuario u
    JOIN notificacion n ON n.id_destinatario = u.id_usuario
    JOIN usuario a ON a.id_usuario = n.id_usuario_afectado
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)
      AND NOT n.leida
    ORDER BY n.fecha DESC, n.id_notificacion DESC;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.mis_notificaciones TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.cambiar_estado_llama TO
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
