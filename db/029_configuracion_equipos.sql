-- Configuración de los equipos (RF-091): Tech cambia los umbrales de una variable o
-- las bandas y la velocidad de un actuador con una solicitud «cambio_equipo» aceptada
-- y empezada. El cambio gasta el permiso: lo cierra con los valores de antes y después
-- en la justificación, así queda registrado quién lo hizo y cuándo
-- Dar de alta dispositivos queda fuera: la maqueta tiene uno de cada

SET NAMES utf8mb4;
USE a3i;

DELIMITER //

-- Permiso de cambio en marcha que el usuario tiene para ese equipo. Además tiene
-- que ver el estado del equipo (regla de RF-025 para Tech)
CREATE FUNCTION permiso_configurar(p_id_usuario INT, p_id_dispositivo INT)
RETURNS INT
READS SQL DATA
BEGIN
    DECLARE v_solicitud INT;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_solicitud = NULL;

    SELECT s.id_solicitud INTO v_solicitud
    FROM usuario u
    JOIN solicitud s ON s.id_solicitante = u.id_usuario
    JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
    JOIN dispositivo d ON d.id_dispositivo = o.id_dispositivo
    JOIN sector se ON se.id_sector = d.id_sector
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND u.perfil = 'tech'
      AND (u.id_sector = se.id_sector
           OR (u.rango IN ('jefe_perfil', 'subjefe_perfil') AND se.nivel <= u.nivel))
      AND s.tipo = 'cambio_equipo'
      AND s.estado = 'aceptada' AND s.fase = 'ejecucion'
      AND NOW() < s.fecha_inicio + INTERVAL s.duracion_min MINUTE
      AND o.id_dispositivo = p_id_dispositivo
    ORDER BY s.fecha_inicio
    LIMIT 1;
    RETURN v_solicitud;
END //

CREATE PROCEDURE comprobar_tech(IN p_id_usuario INT)
BEGIN
    IF NOT EXISTS (SELECT 1 FROM usuario u
                   WHERE u.id_usuario = p_id_usuario
                     AND u.estado = 'activo'
                     AND u.perfil = 'tech'
                     AND SUBSTRING_INDEX(USER(), '@', 1) = 'a3i_tech') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;
END //

-- Lo que el usuario puede configurar ahora: una fila por variable o por actuador.
-- La llama (sin rango) y los actuadores sin bandas (barrera, cámara) no se configuran
CREATE PROCEDURE equipos_configurables(IN p_id_usuario INT)
BEGIN
    CALL comprobar_tech(p_id_usuario);
    SELECT d.nombre AS dispositivo, se.nombre AS sector, v.nombre AS variable, v.unidad,
           v.minimo_normal, v.maximo_normal,
           NULL AS max_normal, NULL AS max_restringida, NULL AS velocidad
    FROM dispositivo d
    JOIN sector se ON se.id_sector = d.id_sector
    JOIN variable v ON v.id_sensor = d.id_dispositivo
    WHERE v.minimo_normal IS NOT NULL
      AND permiso_configurar(p_id_usuario, d.id_dispositivo) IS NOT NULL
    UNION ALL
    SELECT d.nombre, se.nombre, NULL, NULL, NULL, NULL,
           a.max_normal, a.max_restringida, a.velocidad
    FROM dispositivo d
    JOIN sector se ON se.id_sector = d.id_sector
    JOIN actuador a ON a.id_dispositivo = d.id_dispositivo
    WHERE a.max_normal IS NOT NULL
      AND permiso_configurar(p_id_usuario, d.id_dispositivo) IS NOT NULL
    ORDER BY dispositivo, variable;
END //

-- Gasta el permiso cerrándolo. Lo que impide usarlo dos veces es el ROW_COUNT
CREATE PROCEDURE gastar_permiso_configurar(IN p_id_usuario INT, IN p_id_dispositivo INT,
                                           IN p_cambio TEXT)
BEGIN
    DECLARE v_solicitud INT;

    SET v_solicitud = permiso_configurar(p_id_usuario, p_id_dispositivo);
    IF v_solicitud IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Necesitas un permiso de cambio en marcha para ese equipo';
    END IF;
    UPDATE solicitud
    SET fase = 'cierre', fecha_cierre = NOW(), justificacion_cierre = p_cambio
    WHERE id_solicitud = v_solicitud AND fase = 'ejecucion';
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ya se ha usado';
    END IF;
END //

CREATE PROCEDURE configurar_variable(IN p_id_usuario INT, IN p_variable VARCHAR(50),
                                     IN p_minimo DECIMAL(7, 2), IN p_maximo DECIMAL(7, 2))
BEGIN
    DECLARE v_id INT;
    DECLARE v_sensor INT;
    DECLARE v_minimo DECIMAL(7, 2);
    DECLARE v_maximo DECIMAL(7, 2);

    CALL comprobar_tech(p_id_usuario);
    SELECT id_variable, id_sensor, minimo_normal, maximo_normal
      INTO v_id, v_sensor, v_minimo, v_maximo
    FROM variable WHERE nombre = p_variable AND minimo_normal IS NOT NULL;
    IF v_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Variable no válida';
    END IF;
    IF p_minimo IS NULL OR p_maximo IS NULL OR p_minimo >= p_maximo THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El mínimo tiene que ser menor que el máximo';
    END IF;

    CALL gastar_permiso_configurar(p_id_usuario, v_sensor,
        CONCAT('Umbrales de ', p_variable, ': ', v_minimo, '-', v_maximo, ' -> ',
               p_minimo, '-', p_maximo));
    UPDATE variable SET minimo_normal = p_minimo, maximo_normal = p_maximo
    WHERE id_variable = v_id;
END //

CREATE PROCEDURE configurar_actuador(IN p_id_usuario INT, IN p_dispositivo VARCHAR(50),
                                     IN p_max_normal INT, IN p_max_restringida INT,
                                     IN p_velocidad INT)
BEGIN
    DECLARE v_id INT;
    DECLARE v_antes VARCHAR(40);

    CALL comprobar_tech(p_id_usuario);
    SELECT a.id_dispositivo, CONCAT(a.max_normal, '/', a.max_restringida, ' vel. ', a.velocidad)
      INTO v_id, v_antes
    FROM actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
    WHERE d.nombre = p_dispositivo AND a.max_normal IS NOT NULL;
    IF v_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Actuador no válido';
    END IF;
    IF p_max_normal IS NULL OR p_max_restringida IS NULL
       OR p_max_normal < 0 OR p_max_normal > p_max_restringida OR p_max_restringida > 100 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Las bandas tienen que cumplir 0 ≤ normal ≤ restringida ≤ 100';
    END IF;
    IF p_velocidad IS NULL OR p_velocidad NOT BETWEEN 1 AND 100 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La velocidad tiene que estar entre 1 y 100';
    END IF;

    CALL gastar_permiso_configurar(p_id_usuario, v_id,
        CONCAT('Bandas de ', p_dispositivo, ': ', v_antes, ' -> ', p_max_normal, '/',
               p_max_restringida, ' vel. ', p_velocidad));
    UPDATE actuador
    SET max_normal = p_max_normal, max_restringida = p_max_restringida, velocidad = p_velocidad
    WHERE id_dispositivo = v_id;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.equipos_configurables TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.configurar_variable TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.configurar_actuador TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
