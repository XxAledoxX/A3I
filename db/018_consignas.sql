-- Consignas de los actuadores: envío de Científicos en la banda normal, o en la restringida con
-- un permiso de un solo uso, una orden a la vez y con espera (RF-053, RF-055, RF-057, RF-058),
-- y avance del simulador (RF-054)

SET NAMES utf8mb4;
USE a3i;

DELIMITER //

-- Regla de acceso a un actuador: la usan fijar_consigna y las acciones restringidas (019)
CREATE FUNCTION puede_manejar(p_id_usuario INT, p_id_dispositivo INT) RETURNS BOOLEAN
READS SQL DATA
BEGIN
    RETURN EXISTS (
        SELECT 1
        FROM usuario u
        JOIN dispositivo d ON d.id_dispositivo = p_id_dispositivo
        JOIN sector s ON s.id_sector = d.id_sector
        WHERE u.id_usuario = p_id_usuario
          AND u.perfil = s.perfil
          AND (u.id_sector = s.id_sector
               OR (u.rango IN ('jefe_perfil', 'subjefe_perfil') AND s.nivel <= u.nivel))
          AND u.nivel >= s.nivel);
END //

CREATE PROCEDURE fijar_consigna(IN p_id_usuario INT, IN p_dispositivo VARCHAR(50),
                                IN p_consigna INT)
BEGIN
    DECLARE v_perfil VARCHAR(20);
    DECLARE v_id INT;
    DECLARE v_max_normal TINYINT UNSIGNED;
    DECLARE v_max_restringida TINYINT UNSIGNED;
    DECLARE v_posicion TINYINT UNSIGNED;
    DECLARE v_movimiento VARCHAR(20);
    DECLARE v_fecha_consigna DATETIME;
    DECLARE v_espera INT;
    DECLARE v_restante INT;
    DECLARE v_mensaje VARCHAR(128);
    DECLARE v_objetivo INT;
    DECLARE v_consigna_permiso TINYINT UNSIGNED;
    DECLARE v_fecha_orden DATETIME;

    SELECT u.perfil INTO v_perfil
    FROM usuario u
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1);
    IF v_perfil IS NULL OR v_perfil <> 'cientificos' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    SELECT a.id_dispositivo, a.max_normal, a.max_restringida, a.posicion, a.movimiento,
           a.fecha_consigna
      INTO v_id, v_max_normal, v_max_restringida, v_posicion, v_movimiento, v_fecha_consigna
    FROM actuador a
    JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
    WHERE d.nombre = p_dispositivo;
    IF v_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Actuador no válido';
    END IF;

    IF NOT puede_manejar(p_id_usuario, v_id) THEN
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
    ELSEIF p_consigna > v_max_normal THEN
        -- Primero un permiso con este valor y sin usar; si no, uno sin usar; si no, cualquiera
        SELECT o.id_objetivo, o.consigna, o.fecha_orden
          INTO v_objetivo, v_consigna_permiso, v_fecha_orden
        FROM solicitud s
        JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
        WHERE s.id_solicitante = p_id_usuario
          AND s.tipo = 'accion_restringida'
          AND s.estado = 'aceptada' AND s.fase = 'ejecucion'
          AND NOW() < s.fecha_inicio + INTERVAL s.duracion_min MINUTE
          AND o.id_dispositivo = v_id
        ORDER BY o.consigna = p_consigna AND o.fecha_orden IS NULL DESC,
                 o.fecha_orden IS NULL DESC, s.fecha_inicio DESC
        LIMIT 1
        FOR UPDATE;
        IF v_objetivo IS NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La banda restringida necesita una solicitud autorizada';
        END IF;
        IF v_consigna_permiso <> p_consigna THEN
            SET v_mensaje = CONCAT('Tu permiso es para ', v_consigna_permiso, ' %');
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_mensaje;
        END IF;
        IF v_fecha_orden IS NOT NULL THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ya se ha usado';
        END IF;
    END IF;

    IF v_movimiento = 'en_movimiento' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El actuador todavía se está moviendo';
    END IF;

    SELECT valor INTO v_espera FROM parametro WHERE nombre = 'espera_consigna_s';
    IF v_espera IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Falta el parámetro espera_consigna_s';
    END IF;
    -- Fechas en segundos enteros: lo que falta ya está redondeado hacia arriba
    SET v_restante = v_espera - TIMESTAMPDIFF(SECOND, v_fecha_consigna, NOW());
    IF v_restante > 0 THEN
        SET v_mensaje = CONCAT('Espera ', v_restante, ' s antes de dar otra orden');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_mensaje;
    END IF;

    IF v_objetivo IS NOT NULL THEN
        -- Lo que impide usar dos veces el permiso es el ROW_COUNT; el FOR UPDATE solo hace esperar
        UPDATE objetivo_solicitud
        SET fecha_orden = NOW()
        WHERE id_objetivo = v_objetivo AND fecha_orden IS NULL;
        IF ROW_COUNT() = 0 THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ya se ha usado';
        END IF;
    END IF;

    -- Con autocommit, la marca y este UPDATE no son atómicos: se acepta porque todo está comprobado antes
    UPDATE actuador
    SET consigna = p_consigna,
        fecha_consigna = NOW(),
        id_usuario_consigna = p_id_usuario,
        movimiento = IF(p_consigna <> v_posicion, 'en_movimiento', 'inmovil')
    WHERE id_dispositivo = v_id;
END //

-- paso_simulador_s tiene que coincidir con SEGUNDOS_SIMULADOR de config.py
CREATE PROCEDURE actualizar_actuadores()
BEGIN
    DECLARE v_paso INT;

    SELECT valor INTO v_paso FROM parametro WHERE nombre = 'paso_simulador_s';
    IF v_paso IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Falta el parámetro paso_simulador_s';
    END IF;

    -- Cuentas con signo para que bajar no dé error con TINYINT UNSIGNED; movimiento
    -- va antes que posicion para calcularlo con la posición de antes
    UPDATE actuador
    SET movimiento = IF(CAST(velocidad AS SIGNED) * v_paso
                            >= ABS(CAST(posicion AS SIGNED) - CAST(consigna AS SIGNED)),
                        'inmovil', 'en_movimiento'),
        posicion = IF(posicion < consigna,
                      LEAST(CAST(posicion AS SIGNED) + CAST(velocidad AS SIGNED) * v_paso,
                            CAST(consigna AS SIGNED)),
                      GREATEST(CAST(posicion AS SIGNED) - CAST(velocidad AS SIGNED) * v_paso,
                               CAST(consigna AS SIGNED)))
    WHERE posicion <> consigna;

    UPDATE actuador
    SET movimiento = 'inmovil'
    WHERE posicion = consigna AND movimiento = 'en_movimiento';
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.fijar_consigna TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.actualizar_actuadores TO
    'a3i_simulador'@'localhost', 'a3i_simulador'@'127.0.0.1';

FLUSH PRIVILEGES;
