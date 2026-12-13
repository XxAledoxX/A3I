-- Acciones de Tech sobre las cuentas (RF-085), la primera el desbloqueo (RF-084).
-- Tech pide el desbloqueo de una cuenta bloqueada con una solicitud «desbloqueo_cuenta»,
-- la aprueba el jefe o subjefe del perfil de la cuenta (puede_aprobar, 014) y el mismo
-- Tech la desbloquea con el permiso empezado. Desbloquear gasta el permiso: lo cierra
-- con el cambio en la justificación, como la configuración de los equipos (029)

SET NAMES utf8mb4;
USE a3i;

DELIMITER //

-- Permiso en marcha de ese tipo que el usuario pidió para esa cuenta.
-- La usan los procedimientos de abajo; ningún usuario de la app la llama directamente
CREATE FUNCTION permiso_cuenta(p_id_usuario INT, p_tipo VARCHAR(30), p_afectado INT)
RETURNS INT
READS SQL DATA
BEGIN
    DECLARE v_solicitud INT;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_solicitud = NULL;

    SELECT s.id_solicitud INTO v_solicitud
    FROM usuario u
    JOIN solicitud s ON s.id_solicitante = u.id_usuario
    JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND u.perfil = 'tech'
      AND s.tipo = p_tipo
      AND s.estado = 'aceptada' AND s.fase = 'ejecucion'
      AND NOW() < s.fecha_inicio + INTERVAL s.duracion_min MINUTE
      AND o.id_usuario = p_afectado
    ORDER BY s.fecha_inicio
    LIMIT 1;
    RETURN v_solicitud;
END //

-- El sector de la solicitud es el de la cuenta; el objetivo, la cuenta
CREATE PROCEDURE crear_desbloqueo(IN p_id_usuario INT, IN p_login VARCHAR(255),
                                  IN p_prioridad VARCHAR(10), IN p_motivo VARCHAR(255),
                                  IN p_duracion INT)
BEGIN
    DECLARE v_cuenta INT;
    DECLARE v_estado VARCHAR(20);
    DECLARE v_sector INT;
    DECLARE v_id INT;

    CALL comprobar_tech(p_id_usuario);
    CALL comprobar_datos_solicitud(p_prioridad, p_motivo, p_duracion);

    SELECT id_usuario, estado, id_sector INTO v_cuenta, v_estado, v_sector
    FROM usuario WHERE login = p_login;
    IF v_cuenta IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cuenta no válida';
    END IF;
    IF v_estado <> 'bloqueado' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta no está bloqueada';
    END IF;

    -- Uno caducado no cuenta: se puede volver a pedir
    CALL caducar_permisos();
    IF EXISTS (SELECT 1
               FROM solicitud s
               JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
               WHERE s.tipo = 'desbloqueo_cuenta'
                 AND s.id_solicitante = p_id_usuario
                 AND o.id_usuario = v_cuenta
                 AND (s.estado = 'pendiente'
                      OR (s.estado = 'aceptada' AND s.fase IN ('autorizada', 'ejecucion')))) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Ya has pedido el desbloqueo de esta cuenta';
    END IF;

    INSERT INTO solicitud (tipo, prioridad, motivo, id_solicitante, id_sector, duracion_min)
    VALUES ('desbloqueo_cuenta', p_prioridad, TRIM(p_motivo), p_id_usuario, v_sector, p_duracion);
    -- Se guarda antes del segundo INSERT, que cambia LAST_INSERT_ID()
    SET v_id = LAST_INSERT_ID();

    INSERT INTO objetivo_solicitud (id_solicitud, id_usuario) VALUES (v_id, v_cuenta);

    SELECT v_id AS id_solicitud;
END //

-- Cuentas bloqueadas, con la última solicitud de desbloqueo que este Tech pidió para
-- cada una (NULL si no hay). Vacío si no llama un Tech activo con a3i_tech
CREATE PROCEDURE cuentas_bloqueadas(IN p_id_usuario INT)
BEGIN
    CALL caducar_permisos();

    SELECT c.login, c.nombre, c.perfil, se.nombre AS sector,
           s.id_solicitud, s.estado, s.fase
    FROM usuario t
    JOIN usuario c ON c.estado = 'bloqueado'
    JOIN sector se ON se.id_sector = c.id_sector
    LEFT JOIN solicitud s ON s.id_solicitud =
        (SELECT MAX(s2.id_solicitud)
         FROM solicitud s2
         JOIN objetivo_solicitud o2 ON o2.id_solicitud = s2.id_solicitud
         WHERE s2.tipo = 'desbloqueo_cuenta'
           AND s2.id_solicitante = t.id_usuario
           AND o2.id_usuario = c.id_usuario)
    WHERE t.id_usuario = p_id_usuario
      AND t.estado = 'activo'
      AND t.perfil = 'tech'
      AND SUBSTRING_INDEX(USER(), '@', 1) = 'a3i_tech'
    ORDER BY c.login;
END //

-- Gasta el permiso cerrándolo y luego desbloquea. Lo que impide usarlo dos veces es el ROW_COUNT
CREATE PROCEDURE desbloquear_cuenta(IN p_id_usuario INT, IN p_login VARCHAR(255))
BEGIN
    DECLARE v_cuenta INT;
    DECLARE v_login VARCHAR(30);
    DECLARE v_estado VARCHAR(20);
    DECLARE v_solicitud INT;

    CALL comprobar_tech(p_id_usuario);

    SELECT id_usuario, login, estado INTO v_cuenta, v_login, v_estado
    FROM usuario WHERE login = p_login;
    IF v_cuenta IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cuenta no válida';
    END IF;
    IF v_estado <> 'bloqueado' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta no está bloqueada';
    END IF;

    SET v_solicitud = permiso_cuenta(p_id_usuario, 'desbloqueo_cuenta', v_cuenta);
    IF v_solicitud IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No tienes un permiso para desbloquear esta cuenta';
    END IF;

    UPDATE solicitud
    SET fase = 'cierre', fecha_cierre = NOW(),
        justificacion_cierre = CONCAT(v_login, ': bloqueado -> activo')
    WHERE id_solicitud = v_solicitud AND fase = 'ejecucion';
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ya se ha usado';
    END IF;

    UPDATE usuario
    SET estado = 'activo', intentos_fallidos = 0
    WHERE id_usuario = v_cuenta AND estado = 'bloqueado';
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.crear_desbloqueo TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.cuentas_bloqueadas TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.desbloquear_cuenta TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
