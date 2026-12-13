-- Registro automático de acciones (RF-088): triggers en las tablas de a3i que
-- apuntan en a3i_auditoria.registro quién hizo qué. Un trigger no sabe qué persona
-- llama (USER() es el usuario de BD del perfil), así que el actor sale de las
-- columnas que ya lo guardan: id_usuario_consigna, id_ejecutor, aprobacion...
-- Las lecturas de sensores no se registran. Los triggers se ejecutan con los
-- permisos de quien los crea, así que la app sigue sin poder escribir en el registro

SET NAMES utf8mb4;
USE a3i_auditoria;

DELIMITER //

-- Copia login y perfil del usuario para que el registro se entienda aunque la cuenta cambie
CREATE PROCEDURE apuntar(IN p_id_usuario INT, IN p_accion VARCHAR(40), IN p_objeto VARCHAR(30),
                         IN p_id_objeto INT, IN p_detalle VARCHAR(500))
BEGIN
    INSERT INTO registro (id_usuario, login, perfil, accion, objeto, id_objeto, detalle)
    SELECT p_id_usuario, u.login, u.perfil, p_accion, p_objeto, p_id_objeto, LEFT(p_detalle, 500)
    FROM (SELECT 1) AS uno
    LEFT JOIN a3i.usuario u ON u.id_usuario = p_id_usuario;
END //

DELIMITER ;

USE a3i;

DELIMITER //

-- Acciones sobre la planta

-- El simulador cambia la posición cada 5 s: solo cuenta una consigna nueva. La fecha va
-- en segundos, así que dos órdenes en el mismo segundo se distinguen por el valor
CREATE TRIGGER registrar_consigna AFTER UPDATE ON actuador
FOR EACH ROW
BEGIN
    DECLARE v_nombre VARCHAR(50);

    IF NOT (NEW.fecha_consigna <=> OLD.fecha_consigna) OR NEW.consigna <> OLD.consigna THEN
        SELECT nombre INTO v_nombre FROM dispositivo WHERE id_dispositivo = NEW.id_dispositivo;
        -- La apertura ya la apunta la solicitud, con el permiso que se usó
        IF v_nombre = 'barrera' AND NEW.consigna = 0 THEN
            CALL a3i_auditoria.apuntar(NEW.id_usuario_consigna, 'cerrar_barrera',
                                       'dispositivo', NEW.id_dispositivo, NULL);
        ELSEIF v_nombre <> 'barrera' THEN
            CALL a3i_auditoria.apuntar(NEW.id_usuario_consigna, 'fijar_consigna',
                                       'dispositivo', NEW.id_dispositivo,
                                       CONCAT(v_nombre, ': ', OLD.consigna, ' % -> ',
                                              NEW.consigna, ' %'));
        END IF;
    END IF;
END //

CREATE TRIGGER registrar_camara AFTER UPDATE ON camara
FOR EACH ROW
BEGIN
    IF NOT (NEW.fecha_cambio <=> OLD.fecha_cambio) OR NEW.giro <> OLD.giro
       OR NEW.inclinacion <> OLD.inclinacion OR NEW.zoom <> OLD.zoom THEN
        CALL a3i_auditoria.apuntar(NEW.id_usuario_cambio, 'mover_camara', 'dispositivo',
                                   NEW.id_dispositivo,
                                   CONCAT('giro ', NEW.giro, ', inclinación ', NEW.inclinacion,
                                          ', zoom ', NEW.zoom));
    END IF;
END //

-- El autor lo ponen los procedimientos que cambian el estado (022 y 028).
-- Si el estado cambia sin que nadie ponga el autor, sale sin usuario
CREATE TRIGGER autor_estado_dispositivo BEFORE UPDATE ON dispositivo
FOR EACH ROW
BEGIN
    IF NEW.estado <> OLD.estado AND NEW.id_usuario_estado <=> OLD.id_usuario_estado THEN
        SET NEW.id_usuario_estado = NULL;
    END IF;
END //

CREATE TRIGGER registrar_estado_dispositivo AFTER UPDATE ON dispositivo
FOR EACH ROW
BEGIN
    IF NEW.estado <> OLD.estado THEN
        CALL a3i_auditoria.apuntar(NEW.id_usuario_estado, 'cambiar_estado_dispositivo', 'dispositivo',
                                   NEW.id_dispositivo,
                                   CONCAT(NEW.nombre, ': ', OLD.estado, ' -> ', NEW.estado));
    END IF;
END //

-- Gestión de las alertas (RF-040, 020): quién la hace está en la propia alerta.
-- Al devolverla no se guarda quién la devuelve: sale sin usuario, con el motivo
CREATE TRIGGER registrar_alerta AFTER UPDATE ON alerta
FOR EACH ROW
BEGIN
    IF NEW.estado <> OLD.estado THEN
        IF OLD.estado = 'pendiente' AND NEW.estado = 'en_curso' THEN
            CALL a3i_auditoria.apuntar(NEW.id_asignador, 'asignar_alerta', 'alerta',
                                       NEW.id_alerta,
                                       CONCAT('Encargado: ', (SELECT login FROM usuario
                                                              WHERE id_usuario = NEW.id_encargado)));
        ELSEIF OLD.estado = 'en_curso' AND NEW.estado = 'por_revisar' THEN
            CALL a3i_auditoria.apuntar(NEW.id_encargado, 'terminar_alerta', 'alerta',
                                       NEW.id_alerta, NULL);
        ELSEIF OLD.estado = 'por_revisar' AND NEW.estado = 'en_curso' THEN
            CALL a3i_auditoria.apuntar(NULL, 'devolver_alerta', 'alerta', NEW.id_alerta,
                                       NEW.motivo_devolucion);
        ELSEIF NEW.estado = 'resuelta' THEN
            CALL a3i_auditoria.apuntar(NEW.id_revisor, 'resolver_alerta', 'alerta',
                                       NEW.id_alerta, NULL);
        END IF;
    END IF;
END //

-- Ciclo de solicitudes y permisos

CREATE TRIGGER registrar_solicitud_nueva AFTER INSERT ON solicitud
FOR EACH ROW
BEGIN
    -- Los permisos de prueba de los scripts entran ya aceptados: no son una acción
    IF NEW.estado = 'pendiente' THEN
        CALL a3i_auditoria.apuntar(NEW.id_solicitante, 'crear_solicitud', 'solicitud',
                                   NEW.id_solicitud, NEW.tipo);
    END IF;
END //

-- Aceptar y rechazar los apunta aprobacion, que sabe quién decide
CREATE TRIGGER registrar_solicitud AFTER UPDATE ON solicitud
FOR EACH ROW
BEGIN
    IF NEW.estado = 'cancelada' AND OLD.estado <> 'cancelada' THEN
        CALL a3i_auditoria.apuntar(NEW.id_solicitante, 'cancelar_solicitud', 'solicitud',
                                   NEW.id_solicitud, NEW.tipo);
    END IF;
    IF NEW.estado = 'caducada' AND OLD.estado <> 'caducada' THEN
        CALL a3i_auditoria.apuntar(NULL, 'caducar_permiso', 'solicitud', NEW.id_solicitud,
                                   NEW.tipo);
    END IF;
    IF NEW.fase = 'ejecucion' AND NOT (OLD.fase <=> 'ejecucion') THEN
        CALL a3i_auditoria.apuntar(NEW.id_ejecutor, 'iniciar_permiso', 'solicitud',
                                   NEW.id_solicitud, NEW.tipo);
    END IF;
    IF NEW.fase = 'cierre' AND NOT (OLD.fase <=> 'cierre') THEN
        CALL a3i_auditoria.apuntar(IFNULL(NEW.id_ejecutor, NEW.id_solicitante),
                                   'cerrar_permiso', 'solicitud', NEW.id_solicitud,
                                   NEW.justificacion_cierre);
    END IF;
    IF NEW.fecha_apertura IS NOT NULL AND OLD.fecha_apertura IS NULL THEN
        CALL a3i_auditoria.apuntar(NEW.id_usuario_apertura, 'abrir_barrera', 'solicitud',
                                   NEW.id_solicitud,
                                   CONCAT('Permiso de ',
                                          (SELECT login FROM usuario
                                           WHERE id_usuario = NEW.id_solicitante)));
    END IF;
END //

CREATE TRIGGER registrar_decision AFTER INSERT ON aprobacion
FOR EACH ROW
BEGIN
    CALL a3i_auditoria.apuntar(NEW.id_usuario,
                               IF(NEW.decision = 'aceptada', 'aprobar_solicitud',
                                  'rechazar_solicitud'),
                               'solicitud', NEW.id_solicitud, NEW.comentario);
END //

-- Cuentas y niveles. Quien hace el cambio aún no se guarda: sale como afectado

CREATE TRIGGER registrar_cuenta AFTER UPDATE ON usuario
FOR EACH ROW
BEGIN
    IF NEW.intentos_fallidos > OLD.intentos_fallidos THEN
        CALL a3i_auditoria.apuntar(NEW.id_usuario, 'login_fallido', 'usuario', NEW.id_usuario,
                                   CONCAT('Intento ', NEW.intentos_fallidos));
    END IF;
    IF NEW.estado <> OLD.estado THEN
        CALL a3i_auditoria.apuntar(NEW.id_usuario,
                                   CASE NEW.estado
                                       WHEN 'bloqueado' THEN 'bloquear_cuenta'
                                       WHEN 'activo' THEN 'activar_cuenta'
                                       ELSE 'desactivar_cuenta'
                                   END,
                                   'usuario', NEW.id_usuario,
                                   CONCAT(OLD.estado, ' -> ', NEW.estado));
    END IF;
    IF NEW.nivel <> OLD.nivel OR NEW.rango <> OLD.rango OR NEW.id_sector <> OLD.id_sector THEN
        CALL a3i_auditoria.apuntar(NEW.id_usuario, 'cambiar_nivel', 'usuario', NEW.id_usuario,
                                   CONCAT('nivel ', OLD.nivel, ' -> ', NEW.nivel, ', ',
                                          OLD.rango, ' -> ', NEW.rango));
    END IF;
END //

DELIMITER ;
