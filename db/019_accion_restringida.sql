-- Acción restringida (RF-058): una solicitud para poner un actuador en un valor exacto de
-- su banda restringida. La orden la da fijar_consigna (018), que usa el permiso una sola vez

SET NAMES utf8mb4;
USE a3i;

-- consigna: el valor autorizado; fecha_orden: cuándo se usó para dar la orden (NULL, sin usar)
ALTER TABLE objetivo_solicitud
    ADD COLUMN consigna    TINYINT UNSIGNED NULL,
    ADD COLUMN fecha_orden DATETIME         NULL,
    ADD CONSTRAINT ck_objetivo_consigna
        CHECK (consigna IS NULL OR (consigna <= 100 AND id_dispositivo IS NOT NULL)),
    ADD CONSTRAINT ck_objetivo_orden CHECK (fecha_orden IS NULL OR consigna IS NOT NULL);

DELIMITER //

CREATE PROCEDURE crear_accion_restringida(IN p_id_usuario INT, IN p_id_dispositivo INT,
                                          IN p_consigna INT, IN p_prioridad VARCHAR(10),
                                          IN p_motivo VARCHAR(255), IN p_duracion_min INT)
BEGIN
    DECLARE v_perfil VARCHAR(20);
    DECLARE v_id_sector INT;
    DECLARE v_max_normal TINYINT UNSIGNED;
    DECLARE v_max_restringida TINYINT UNSIGNED;
    DECLARE v_id INT;

    SELECT u.perfil INTO v_perfil
    FROM usuario u
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1);
    IF v_perfil IS NULL OR v_perfil <> 'cientificos' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    CALL comprobar_datos_solicitud(p_prioridad, p_motivo, p_duracion_min);

    SELECT d.id_sector, a.max_normal, a.max_restringida
      INTO v_id_sector, v_max_normal, v_max_restringida
    FROM actuador a
    JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
    WHERE a.id_dispositivo = p_id_dispositivo;
    IF v_id_sector IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Actuador no válido';
    END IF;

    IF NOT puede_manejar(p_id_usuario, p_id_dispositivo) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes manejar este actuador';
    END IF;

    IF v_max_normal IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este actuador no se maneja desde aquí';
    END IF;

    IF p_consigna IS NULL OR p_consigna < 0 OR p_consigna > 100 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La consigna tiene que estar entre 0 y 100';
    END IF;
    IF p_consigna > v_max_restringida THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Consigna en banda prohibida';
    END IF;
    IF p_consigna <= v_max_normal THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'En la banda normal no hace falta permiso';
    END IF;

    INSERT INTO solicitud (tipo, prioridad, motivo, id_solicitante, id_sector, duracion_min)
    VALUES ('accion_restringida', p_prioridad, TRIM(p_motivo), p_id_usuario, v_id_sector,
            p_duracion_min);
    -- Se guarda antes del segundo INSERT, que cambia LAST_INSERT_ID()
    SET v_id = LAST_INSERT_ID();

    INSERT INTO objetivo_solicitud (id_solicitud, id_dispositivo, consigna)
    VALUES (v_id, p_id_dispositivo, p_consigna);

    SELECT v_id AS id_solicitud;
END //

-- Para el formulario: los actuadores que puede manejar y tienen bandas
CREATE PROCEDURE actuadores_restringibles(IN p_id_usuario INT)
BEGIN
    SELECT d.id_dispositivo, d.nombre, a.max_normal, a.max_restringida
    FROM usuario u
    CROSS JOIN actuador a
    JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)
      AND a.max_normal IS NOT NULL
      AND puede_manejar(u.id_usuario, a.id_dispositivo)
    ORDER BY d.id_dispositivo;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.crear_accion_restringida TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.actuadores_restringibles TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1';

FLUSH PRIVILEGES;
