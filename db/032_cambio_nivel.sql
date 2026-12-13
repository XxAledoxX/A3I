-- Cambio de nivel de una cuenta (RF-026), con el mismo flujo que el 031: Tech pide el
-- nivel nuevo («cambio_nivel», guardado en objetivo_solicitud.nivel), lo aprueba el jefe
-- o subjefe de perfil de Seguridad con nivel 4 (puede_aprobar, 014) y el mismo Tech lo
-- pone con el permiso empezado (permiso_cuenta, 030). Ponerlo gasta el permiso: lo cierra
-- con el cambio en la justificación. Sin subidas temporales «+x» ni cambios de rango o sector

SET NAMES utf8mb4;
USE a3i;

DELIMITER //

-- p_nivel es INT y no TINYINT para que un valor fuera de rango llegue al mensaje
CREATE PROCEDURE crear_cambio_nivel(IN p_id_usuario INT, IN p_login VARCHAR(255),
                                    IN p_nivel INT, IN p_prioridad VARCHAR(10),
                                    IN p_motivo VARCHAR(255), IN p_duracion INT)
BEGIN
    DECLARE v_cuenta INT;
    DECLARE v_estado VARCHAR(20);
    DECLARE v_nivel INT;
    DECLARE v_sector INT;
    DECLARE v_nivel_sector INT;
    DECLARE v_id INT;

    CALL comprobar_tech(p_id_usuario);
    CALL comprobar_datos_solicitud(p_prioridad, p_motivo, p_duracion);

    SELECT u.id_usuario, u.estado, u.nivel, u.id_sector, se.nivel
    INTO v_cuenta, v_estado, v_nivel, v_sector, v_nivel_sector
    FROM usuario u
    JOIN sector se ON se.id_sector = u.id_sector
    WHERE u.login = p_login;
    IF v_cuenta IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cuenta no válida';
    END IF;
    IF v_cuenta = p_id_usuario THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes pedir el cambio de tu propio nivel';
    END IF;
    IF v_estado <> 'activo' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta no está activa';
    END IF;
    IF p_nivel IS NULL OR p_nivel NOT BETWEEN 1 AND 4 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El nivel tiene que estar entre 1 y 4';
    END IF;
    IF p_nivel = v_nivel THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta ya tiene ese nivel';
    END IF;
    IF p_nivel < v_nivel_sector THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El nivel no puede ser menor que el del sector de la cuenta';
    END IF;

    -- Una caducada no cuenta: se puede volver a pedir
    CALL caducar_permisos();
    IF EXISTS (SELECT 1
               FROM solicitud s
               JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
               WHERE s.tipo = 'cambio_nivel'
                 AND s.id_solicitante = p_id_usuario
                 AND o.id_usuario = v_cuenta
                 AND (s.estado = 'pendiente'
                      OR (s.estado = 'aceptada' AND s.fase IN ('autorizada', 'ejecucion')))) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Ya has pedido un cambio de nivel para esta cuenta';
    END IF;

    INSERT INTO solicitud (tipo, prioridad, motivo, id_solicitante, id_sector, duracion_min)
    VALUES ('cambio_nivel', p_prioridad, TRIM(p_motivo), p_id_usuario, v_sector, p_duracion);
    -- Se guarda antes del segundo INSERT, que cambia LAST_INSERT_ID()
    SET v_id = LAST_INSERT_ID();

    INSERT INTO objetivo_solicitud (id_solicitud, id_usuario, nivel)
    VALUES (v_id, v_cuenta, p_nivel);

    SELECT v_id AS id_solicitud;
END //

-- Pone el nivel aprobado: no lleva parámetro de nivel
CREATE PROCEDURE cambiar_nivel(IN p_id_usuario INT, IN p_login VARCHAR(255))
BEGIN
    DECLARE v_cuenta INT;
    DECLARE v_login VARCHAR(30);
    DECLARE v_estado VARCHAR(20);
    DECLARE v_nivel INT;
    DECLARE v_nuevo INT;
    DECLARE v_solicitud INT;

    CALL comprobar_tech(p_id_usuario);

    SELECT id_usuario, login, estado, nivel INTO v_cuenta, v_login, v_estado, v_nivel
    FROM usuario WHERE login = p_login;
    IF v_cuenta IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Cuenta no válida';
    END IF;
    IF v_estado <> 'activo' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La cuenta no está activa';
    END IF;

    SET v_solicitud = permiso_cuenta(p_id_usuario, 'cambio_nivel', v_cuenta);
    IF v_solicitud IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No tienes un permiso para cambiar el nivel de esta cuenta';
    END IF;

    SELECT nivel INTO v_nuevo
    FROM objetivo_solicitud
    WHERE id_solicitud = v_solicitud AND id_usuario = v_cuenta;

    CALL gastar_permiso_cuenta(v_solicitud,
                               CONCAT(v_login, ': nivel ', v_nivel, ' -> ', v_nuevo));

    UPDATE usuario
    SET nivel = v_nuevo
    WHERE id_usuario = v_cuenta AND estado = 'activo';
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.crear_cambio_nivel TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.cambiar_nivel TO 'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
