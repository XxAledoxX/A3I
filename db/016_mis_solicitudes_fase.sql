-- Mis solicitudes con la caducidad al día: un permiso sin empezar que ya pasó
-- su fecha_caducidad sale como caducado aunque nadie haya llamado a
-- caducar_permisos (015). Solo se muestra; no se cambia la tabla
-- También avisa con tiempo_agotado de los permisos en ejecución que ya pasaron su duración

SET NAMES utf8mb4;
USE a3i;

DELIMITER //

CREATE OR REPLACE PROCEDURE mis_solicitudes(IN p_id_usuario INT)
BEGIN
    SELECT s.id_solicitud, s.tipo, s.prioridad,
           CASE WHEN s.estado = 'aceptada' AND s.fase = 'autorizada'
                     AND s.fecha_caducidad < NOW() THEN 'caducada'
                ELSE s.estado END AS estado,
           CASE WHEN s.estado = 'aceptada' AND s.fase = 'autorizada'
                     AND s.fecha_caducidad < NOW() THEN NULL
                ELSE s.fase END AS fase,
           se.nombre AS sector, d.nombre AS dispositivo, s.motivo, s.duracion_min,
           s.fecha_creacion, s.fecha_resolucion, s.fecha_caducidad,
           (SELECT COUNT(*) FROM aprobacion a
            WHERE a.id_solicitud = s.id_solicitud AND a.decision = 'aceptada') AS aprobaciones,
           s.estado = 'aceptada' AND s.fase = 'ejecucion'
               AND NOW() >= s.fecha_inicio + INTERVAL s.duracion_min MINUTE AS tiempo_agotado,
           o.consigna, cu.login AS cuenta, o.nivel AS nivel
    FROM usuario u
    JOIN solicitud s ON s.id_solicitante = u.id_usuario
    JOIN sector se ON se.id_sector = s.id_sector
    LEFT JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
    LEFT JOIN dispositivo d ON d.id_dispositivo = o.id_dispositivo
    LEFT JOIN usuario cu ON cu.id_usuario = o.id_usuario
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)
    ORDER BY s.fecha_creacion DESC, s.id_solicitud DESC;
END //

DELIMITER ;

-- CREATE OR REPLACE borra el procedimiento y con él sus permisos
GRANT EXECUTE ON PROCEDURE a3i.mis_solicitudes TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
