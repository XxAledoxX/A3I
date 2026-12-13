-- Permisos de un solo uso (RF-077). Una solicitud aceptada es un permiso:
--   autorizada -> ejecucion (se usa, una sola vez) -> cierre (con justificación)
-- Si no se empieza antes de fecha_caducidad, pasa a caducada. Una vez empezado
-- dura duracion_min minutos

SET NAMES utf8mb4;
USE a3i;

DELIMITER //

-- No hay tarea programada: los procedimientos de permisos la llaman antes de mirar nada
CREATE PROCEDURE caducar_permisos()
BEGIN
    UPDATE solicitud
    SET estado = 'caducada', fase = NULL
    WHERE estado = 'aceptada' AND fase = 'autorizada' AND fecha_caducidad < NOW();
END //

CREATE PROCEDURE iniciar_permiso(IN p_id_usuario INT, IN p_id_solicitud INT)
BEGIN
    DECLARE v_solicitante INT;
    DECLARE v_estado VARCHAR(20);
    DECLARE v_fase VARCHAR(20);

    IF NOT EXISTS (SELECT 1 FROM usuario u
                   WHERE u.id_usuario = p_id_usuario
                     AND u.estado = 'activo'
                     AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    CALL caducar_permisos();

    SELECT id_solicitante, estado, fase INTO v_solicitante, v_estado, v_fase
    FROM solicitud
    WHERE id_solicitud = p_id_solicitud;
    IF v_solicitante IS NULL OR v_solicitante <> p_id_usuario THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Solo puedes usar tus permisos';
    END IF;
    IF v_estado = 'caducada' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ha caducado';
    END IF;
    IF v_estado <> 'aceptada' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La solicitud no está aceptada';
    END IF;
    IF v_fase <> 'autorizada' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ya se ha usado';
    END IF;

    -- Con las condiciones repetidas en el WHERE, dos usos a la vez no pasan los dos
    UPDATE solicitud
    SET fase = 'ejecucion', fecha_inicio = NOW(), id_ejecutor = p_id_usuario
    WHERE id_solicitud = p_id_solicitud
      AND estado = 'aceptada' AND fase = 'autorizada' AND fecha_caducidad >= NOW();
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ya se ha usado';
    END IF;

    -- El uso queda apuntado en el dispositivo del permiso, si lo tiene
    UPDATE objetivo_solicitud
    SET fecha_uso = NOW()
    WHERE id_solicitud = p_id_solicitud AND fecha_uso IS NULL;
END //

CREATE PROCEDURE cerrar_permiso(IN p_id_usuario INT, IN p_id_solicitud INT,
                                IN p_justificacion TEXT)
BEGIN
    DECLARE v_ejecutor INT;
    DECLARE v_fase VARCHAR(20);

    IF NOT EXISTS (SELECT 1 FROM usuario u
                   WHERE u.id_usuario = p_id_usuario
                     AND u.estado = 'activo'
                     AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    SELECT id_ejecutor, fase INTO v_ejecutor, v_fase
    FROM solicitud
    WHERE id_solicitud = p_id_solicitud;
    IF v_fase IS NULL OR v_fase <> 'ejecucion' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso no está en ejecución';
    END IF;
    IF v_ejecutor <> p_id_usuario THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Solo puedes cerrar tus permisos';
    END IF;
    IF p_justificacion IS NULL OR TRIM(p_justificacion) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La justificación es obligatoria';
    END IF;

    UPDATE solicitud
    SET fase = 'cierre', fecha_cierre = NOW(), justificacion_cierre = TRIM(p_justificacion)
    WHERE id_solicitud = p_id_solicitud AND fase = 'ejecucion';
END //

-- Los que todavía se pueden empezar y los que están en marcha. fecha_limite es
-- hasta cuándo se puede empezar o, si ya empezó, cuándo se acaba. Los que se
-- pasan de tiempo siguen saliendo, con tiempo_agotado, hasta que se cierran
CREATE PROCEDURE mis_permisos_activos(IN p_id_usuario INT)
BEGIN
    CALL caducar_permisos();

    SELECT s.id_solicitud, s.tipo, se.nombre AS sector, d.nombre AS dispositivo, s.fase,
           s.fecha_inicio,
           IF(s.fase = 'autorizada', s.fecha_caducidad,
              s.fecha_inicio + INTERVAL s.duracion_min MINUTE) AS fecha_limite,
           s.fase = 'ejecucion'
               AND NOW() >= s.fecha_inicio + INTERVAL s.duracion_min MINUTE AS tiempo_agotado,
           cu.login AS cuenta, o.nivel AS nivel
    FROM usuario u
    JOIN solicitud s ON s.id_solicitante = u.id_usuario AND s.estado = 'aceptada'
    JOIN sector se ON se.id_sector = s.id_sector
    LEFT JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
    LEFT JOIN dispositivo d ON d.id_dispositivo = o.id_dispositivo
    LEFT JOIN usuario cu ON cu.id_usuario = o.id_usuario
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)
      AND s.fase IN ('autorizada', 'ejecucion')
    ORDER BY fecha_limite, s.id_solicitud;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.iniciar_permiso TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.cerrar_permiso TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.mis_permisos_activos TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;

-- Datos de prueba: un permiso de seguridad1 aprobado hace dos horas que no se
-- empezó, para probar la caducidad sin esperar una hora
INSERT INTO solicitud (tipo, prioridad, estado, fase, motivo, id_solicitante, id_sector,
                       duracion_min, fecha_creacion, fecha_resolucion, fecha_caducidad)
SELECT 'acceso_sector', 'normal', 'aceptada', 'autorizada', 'Permiso de prueba sin empezar',
       u.id_usuario, s.id_sector, 30,
       NOW() - INTERVAL 3 HOUR, NOW() - INTERVAL 2 HOUR, NOW() - INTERVAL 1 HOUR
FROM usuario u
CROSS JOIN sector s
WHERE u.login = 'seguridad1' AND s.nombre = 'critico';

INSERT INTO aprobacion (id_solicitud, id_usuario, decision, fecha)
SELECT LAST_INSERT_ID(), id_usuario, 'aceptada', NOW() - INTERVAL 2 HOUR
FROM usuario
WHERE login = 'jefe_seg';

-- Otro de seguridad1 empezado hace dos horas y media que dura 30 minutos, para probar
-- el tiempo agotado
INSERT INTO solicitud (tipo, prioridad, estado, fase, motivo, id_solicitante, id_ejecutor,
                       id_sector, duracion_min, fecha_creacion, fecha_resolucion,
                       fecha_caducidad, fecha_inicio)
SELECT 'acceso_sector', 'normal', 'aceptada', 'ejecucion', 'Permiso de prueba con el tiempo agotado',
       u.id_usuario, u.id_usuario, s.id_sector, 30,
       NOW() - INTERVAL 4 HOUR, NOW() - INTERVAL 3 HOUR, NOW() - INTERVAL 2 HOUR,
       NOW() - INTERVAL 2 HOUR - INTERVAL 30 MINUTE
FROM usuario u
CROSS JOIN sector s
WHERE u.login = 'seguridad1' AND s.nombre = 'critico';

INSERT INTO aprobacion (id_solicitud, id_usuario, decision, fecha)
SELECT LAST_INSERT_ID(), id_usuario, 'aceptada', NOW() - INTERVAL 3 HOUR
FROM usuario
WHERE login = 'jefe_seg';
