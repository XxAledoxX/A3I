-- Consulta del registro por perfil (RF-089, HU-06). Solo lectura: el procedimiento
-- lee con los permisos de quien lo crea, y los usuarios de la app siguen sin poder
-- hacer SELECT en la tabla. Cada consulta queda apuntada en el propio registro
--   Científicos: lo que hacen, las consignas, el estado de los dispositivos, la gestión
--                de las alertas (menos la llama) y las solicitudes de su perfil (también
--                las que han aprobado)
--   Seguridad:   lo que hacen, la gestión de las alertas de la llama y los accesos
--                (barrera, cámara, logins fallidos, alarmas de acceso y acceso_sector);
--                jefes y subjefes, además, las cuentas y los niveles
--   Tech:        lo que hacen y las solicitudes de su perfil

SET NAMES utf8mb4;
USE a3i_auditoria;

DELIMITER //

CREATE FUNCTION puede_ver_registro(p_id_usuario INT, p_id_registro BIGINT) RETURNS BOOLEAN
READS SQL DATA
BEGIN
    DECLARE v_perfil VARCHAR(20);
    DECLARE v_rango VARCHAR(20);
    DECLARE v_puede BOOLEAN DEFAULT FALSE;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_puede = FALSE;

    SELECT perfil, rango INTO v_perfil, v_rango FROM a3i.usuario WHERE id_usuario = p_id_usuario;

    SELECT r.perfil = v_perfil
           OR (v_perfil = 'cientificos'
               AND (r.accion IN ('fijar_consigna', 'cambiar_estado_dispositivo')
                    OR sol.perfil = 'cientificos'
                    OR (r.objeto = 'alerta' AND var.nombre <> 'llama')))
           OR (v_perfil = 'seguridad'
               AND (r.accion IN ('abrir_barrera', 'cerrar_barrera', 'mover_camara',
                                 'login_fallido', 'alarma_acceso', 'atender_alarma_acceso')
                    OR s.tipo = 'acceso_sector'
                    OR (r.objeto = 'alerta' AND var.nombre = 'llama')
                    OR (v_rango IN ('jefe_perfil', 'subjefe_perfil')
                        AND r.accion IN ('bloquear_cuenta', 'activar_cuenta',
                                         'desactivar_cuenta', 'cambiar_nivel'))))
           OR (v_perfil = 'tech' AND sol.perfil = 'tech')
      INTO v_puede
    FROM registro r
    LEFT JOIN a3i.solicitud s ON r.objeto = 'solicitud' AND s.id_solicitud = r.id_objeto
    LEFT JOIN a3i.usuario sol ON sol.id_usuario = s.id_solicitante
    LEFT JOIN a3i.alerta al ON r.objeto = 'alerta' AND al.id_alerta = r.id_objeto
    LEFT JOIN a3i.variable var ON var.id_variable = al.id_variable
    WHERE r.id_registro = p_id_registro;

    RETURN IFNULL(v_puede, FALSE);
END //

-- Filtros opcionales: NULL o vacío es «todos». Como mucho, las 500 más recientes
CREATE PROCEDURE consultar_registro(IN p_id_usuario INT, IN p_login VARCHAR(30),
                                    IN p_accion VARCHAR(40), IN p_desde DATETIME,
                                    IN p_hasta DATETIME)
BEGIN
    IF NOT a3i.usuario_conectado(p_id_usuario) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;
    IF p_desde IS NOT NULL AND p_hasta IS NOT NULL AND p_desde > p_hasta THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La fecha de inicio es posterior a la final';
    END IF;

    CALL apuntar(p_id_usuario, 'consultar_registro', NULL, NULL,
                 CONCAT_WS(', ',
                           IF(NULLIF(p_login, '') IS NULL, NULL, CONCAT('usuario ', p_login)),
                           IF(NULLIF(p_accion, '') IS NULL, NULL, CONCAT('acción ', p_accion)),
                           IF(p_desde IS NULL, NULL, CONCAT('desde ', p_desde)),
                           IF(p_hasta IS NULL, NULL, CONCAT('hasta ', p_hasta))));

    SELECT r.id_registro, r.fecha, r.login, r.perfil, r.accion, r.objeto, r.id_objeto, r.detalle
    FROM registro r
    WHERE (NULLIF(p_login, '') IS NULL OR r.login = p_login)
      AND (NULLIF(p_accion, '') IS NULL OR r.accion = p_accion)
      AND (p_desde IS NULL OR r.fecha >= p_desde)
      AND (p_hasta IS NULL OR r.fecha <= p_hasta)
      AND puede_ver_registro(p_id_usuario, r.id_registro)
    ORDER BY r.id_registro DESC
    LIMIT 500;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i_auditoria.consultar_registro TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
