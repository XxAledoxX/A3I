-- Fuego por sector (RF-042): si el detector de llama de cada sector detecta
-- fuego ahora mismo. La llama la ven todos, así que lo pueden pedir los tres perfiles

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
USE a3i;

DELIMITER //

-- Una fila por sector con detector de llama, con su última lectura.
-- Los detectores en mantenimiento también cuentan: la alarma de fuego salta igual
CREATE PROCEDURE fuego_sectores(IN p_id_usuario INT)
BEGIN
    SELECT s.nombre AS sector, s.nivel, d.estado,
           IFNULL(l.valor = 1, FALSE) AS fuego, l.fecha_hora
    FROM usuario u
    CROSS JOIN variable v
    JOIN dispositivo d ON d.id_dispositivo = v.id_sensor
    JOIN sector s ON s.id_sector = d.id_sector
    LEFT JOIN a3i_lecturas.lectura l
           ON l.id_lectura = (SELECT x.id_lectura FROM a3i_lecturas.lectura x
                              WHERE x.id_variable = v.id_variable
                              ORDER BY x.fecha_hora DESC, x.id_lectura DESC
                              LIMIT 1)
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)
      AND v.nombre = 'llama'
    ORDER BY s.nivel, s.nombre;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.fuego_sectores TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
