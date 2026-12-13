-- Desactivar y reactivar cuentas (RF-083), con el mismo flujo que el desbloqueo (030):
-- Tech pide la baja («baja_usuario») o la reactivación («reactivacion_cuenta»), la
-- aprueba el jefe o subjefe del perfil de la cuenta (puede_aprobar, 014) y el mismo
-- Tech la hace con el permiso empezado (permiso_cuenta, 030). Hacerla gasta el permiso:
-- lo cierra con el cambio en la justificación

SET NAMES utf8mb4;
USE a3i;

DELIMITER //

-- Lo común de crear_baja y crear_reactivacion, cuando la cuenta ya está comprobada.
-- Sin GRANT: solo la llaman los procedimientos de abajo
CREATE PROCEDURE insertar_solicitud_cuenta(IN p_id_usuario INT, IN p_tipo VARCHAR(30),
                                           IN p_cuenta INT, IN p_sector INT,
                                           IN p_prioridad VARCHAR(10), IN p_motivo VARCHAR(255),
                                           IN p_duracion INT, IN p_repetida VARCHAR(128))
BEGIN
    DECLARE v_id INT;

    -- Una caducada no cuenta: se puede volver a pedir
    CALL caducar_permisos();
    IF EXISTS (SELECT 1
               FROM solicitud s
               JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
               WHERE s.tipo = p_tipo
                 AND s.id_solicitante = p_id_usuario
                 AND o.id_usuario = p_cuenta
                 AND (s.estado = 'pendiente'
                      OR (s.estado = 'aceptada' AND s.fase IN ('autorizada', 'ejecucion')))) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = p_repetida;
    END IF;

    INSERT INTO solicitud (tipo, prioridad, motivo, id_solicitante, id_sector, duracion_min)
    VALUES (p_tipo, p_prioridad, TRIM(p_motivo), p_id_usuario, p_sector, p_duracion);
    -- Se guarda antes del segundo INSERT, que cambia LAST_INSERT_ID()
    SET v_id = LAST_INSERT_ID();

    INSERT INTO objetivo_solicitud (id_solicitud, id_usuario) VALUES (v_id, p_cuenta);

    SELECT v_id AS id_solicitud;
END //

-- Cierra el permiso con el cambio. Lo que impide usarlo dos veces es el ROW_COUNT.
-- Sin GRANT: solo la llaman los procedimientos de abajo
CREATE PROCEDURE gastar_permiso_cuenta(IN p_solicitud INT, IN p_justificacion TEXT)
BEGIN
    UPDATE solicitud
    SET fase = 'cierre', fecha_cierre = NOW(), justificacion_cierre = p_justificacion
    WHERE id_solicitud = p_solicitud AND fase = 'ejecucion';
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El permiso ya se ha usado';
    END IF;
END //

-- Baja de una cuenta activa o bloqueada que no sea la propia
CREATE PROCEDURE crear_baja(IN p_id_usuario INT, IN p_login VARCHAR(255),
                            IN p_prioridad VARCHAR(10), IN p_motivo VARCHAR(255),
                            IN p_duracion INT)
BEGIN
    DECLARE v_cuenta INT;
    DECLARE v_estado VARCHAR(20);
    DECLARE v_sector INT;

    CALL comprobar_tech(p_id_usuario);
    CALL comprobar_datos_solicitud(p_prioridad, p_motivo, p_duracion);

    SELECT id_usuario, estado, id_sector INTO v_cuenta, v_estado, v_sector
    FROM usuario WHERE login = p_login;
    IF v_cuenta IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cuenta no válida';
    END IF;
    IF v_cuenta = p_id_usuario THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes pedir la baja de tu propia cuenta';
    END IF;
    IF v_estado = 'desactivado' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta ya está desactivada';
    END IF;

    CALL insertar_solicitud_cuenta(p_id_usuario, 'baja_usuario', v_cuenta, v_sector,
                                   p_prioridad, p_motivo, p_duracion,
                                   'Ya has pedido la baja de esta cuenta');
END //

CREATE PROCEDURE crear_reactivacion(IN p_id_usuario INT, IN p_login VARCHAR(255),
                                    IN p_prioridad VARCHAR(10), IN p_motivo VARCHAR(255),
                                    IN p_duracion INT)
BEGIN
    DECLARE v_cuenta INT;
    DECLARE v_estado VARCHAR(20);
    DECLARE v_sector INT;

    CALL comprobar_tech(p_id_usuario);
    CALL comprobar_datos_solicitud(p_prioridad, p_motivo, p_duracion);

    SELECT id_usuario, estado, id_sector INTO v_cuenta, v_estado, v_sector
    FROM usuario WHERE login = p_login;
    IF v_cuenta IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cuenta no válida';
    END IF;
    IF v_estado <> 'desactivado' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta no está desactivada';
    END IF;

    CALL insertar_solicitud_cuenta(p_id_usuario, 'reactivacion_cuenta', v_cuenta, v_sector,
                                   p_prioridad, p_motivo, p_duracion,
                                   'Ya has pedido la reactivación de esta cuenta');
END //

CREATE PROCEDURE desactivar_cuenta(IN p_id_usuario INT, IN p_login VARCHAR(255))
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
    IF v_estado = 'desactivado' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta ya está desactivada';
    END IF;

    SET v_solicitud = permiso_cuenta(p_id_usuario, 'baja_usuario', v_cuenta);
    IF v_solicitud IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No tienes un permiso para desactivar esta cuenta';
    END IF;

    CALL gastar_permiso_cuenta(v_solicitud, CONCAT(v_login, ': ', v_estado, ' -> desactivado'));

    UPDATE usuario
    SET estado = 'desactivado'
    WHERE id_usuario = v_cuenta AND estado IN ('activo', 'bloqueado');
END //

CREATE PROCEDURE reactivar_cuenta(IN p_id_usuario INT, IN p_login VARCHAR(255))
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
    IF v_estado <> 'desactivado' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta no está desactivada';
    END IF;

    SET v_solicitud = permiso_cuenta(p_id_usuario, 'reactivacion_cuenta', v_cuenta);
    IF v_solicitud IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No tienes un permiso para reactivar esta cuenta';
    END IF;

    CALL gastar_permiso_cuenta(v_solicitud, CONCAT(v_login, ': desactivado -> activo'));

    UPDATE usuario
    SET estado = 'activo', intentos_fallidos = 0
    WHERE id_usuario = v_cuenta AND estado = 'desactivado';
END //

-- Todas las cuentas, con la última solicitud de desbloqueo, baja, reactivación o cambio de
-- nivel (RF-026) que este Tech pidió para cada una (NULL si no hay). nivel_pedido es el de
-- ese cambio de nivel. Vacío si no llama un Tech activo con a3i_tech
CREATE PROCEDURE cuentas(IN p_id_usuario INT)
BEGIN
    CALL caducar_permisos();

    SELECT c.login, c.nombre, c.perfil, se.nombre AS sector, c.estado AS estado_cuenta,
           s.id_solicitud, s.tipo, s.estado, s.fase, os.nivel AS nivel_pedido, c.nivel
    FROM usuario t
    CROSS JOIN usuario c
    JOIN sector se ON se.id_sector = c.id_sector
    LEFT JOIN solicitud s ON s.id_solicitud =
        (SELECT MAX(s2.id_solicitud)
         FROM solicitud s2
         JOIN objetivo_solicitud o2 ON o2.id_solicitud = s2.id_solicitud
         WHERE s2.tipo IN ('desbloqueo_cuenta', 'baja_usuario', 'reactivacion_cuenta',
                           'cambio_nivel')
           AND s2.id_solicitante = t.id_usuario
           AND o2.id_usuario = c.id_usuario)
    LEFT JOIN objetivo_solicitud os ON os.id_solicitud = s.id_solicitud
    WHERE t.id_usuario = p_id_usuario
      AND t.estado = 'activo'
      AND t.perfil = 'tech'
      AND SUBSTRING_INDEX(USER(), '@', 1) = 'a3i_tech'
    ORDER BY c.login;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.crear_baja TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.crear_reactivacion TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.desactivar_cuenta TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.reactivar_cuenta TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.cuentas TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
