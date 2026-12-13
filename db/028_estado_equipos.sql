-- Estado de los equipos (RF-048 a RF-052): marcar un equipo «a revisar» con una
-- solicitud de revisión, y sensores «sin conexión» si dejan de mandar lecturas.
-- sin_conexion no se guarda: se calcula al leer con estado_dispositivo()

SET NAMES utf8mb4;
USE a3i;

INSERT INTO parametro (nombre, valor) VALUES ('intervalos_sin_conexion', 3);

DELIMITER //

-- Estado que se enseña. Un sensor operativo sin lecturas en los últimos
-- intervalos_sin_conexion intervalos sale como sin_conexion
CREATE FUNCTION estado_dispositivo(p_id_dispositivo INT)
RETURNS VARCHAR(20)
READS SQL DATA
BEGIN
    DECLARE v_estado VARCHAR(20);
    DECLARE v_intervalo INT;
    DECLARE v_veces INT;
    DECLARE v_ultima DATETIME;

    SELECT d.estado, s.intervalo_segundos INTO v_estado, v_intervalo
    FROM dispositivo d
    LEFT JOIN sensor s ON s.id_dispositivo = d.id_dispositivo
    WHERE d.id_dispositivo = p_id_dispositivo;
    IF v_estado <> 'operativo' OR v_intervalo IS NULL THEN
        RETURN v_estado;
    END IF;

    SELECT valor INTO v_veces FROM parametro WHERE nombre = 'intervalos_sin_conexion';
    SELECT MAX(l.fecha_hora) INTO v_ultima
    FROM variable v
    JOIN a3i_lecturas.lectura l ON l.id_variable = v.id_variable
    WHERE v.id_sensor = p_id_dispositivo;
    IF v_ultima IS NULL OR v_ultima < NOW() - INTERVAL v_intervalo * v_veces SECOND THEN
        RETURN 'sin_conexion';
    END IF;
    RETURN v_estado;
END //

-- Quién puede marcar un equipo: Tech, los que ve en «Dispositivos»; el resto, los que
-- ve en su panel (regla de RF-025)
CREATE FUNCTION puede_marcar(p_id_usuario INT, p_id_dispositivo INT)
RETURNS BOOLEAN
READS SQL DATA
BEGIN
    RETURN EXISTS (
        SELECT 1
        FROM usuario u
        JOIN dispositivo d ON d.id_dispositivo = p_id_dispositivo
        JOIN sector s ON s.id_sector = d.id_sector
        WHERE u.id_usuario = p_id_usuario
          AND u.estado = 'activo'
          AND IF(u.perfil = 'tech',
                 u.id_sector = s.id_sector
                 OR (u.rango IN ('jefe_perfil', 'subjefe_perfil') AND s.nivel <= u.nivel),
                 d.visible_todos
                 OR (u.perfil = s.perfil
                     AND (u.id_sector = s.id_sector
                          OR (u.rango IN ('jefe_perfil', 'subjefe_perfil')
                              AND s.nivel <= u.nivel)))));
END //

CREATE PROCEDURE comprobar_usuario_equipo(IN p_id_usuario INT)
BEGIN
    IF NOT EXISTS (SELECT 1 FROM usuario u
                   WHERE u.id_usuario = p_id_usuario
                     AND u.estado = 'activo'
                     AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;
END //

-- Equipos que el usuario puede marcar, con su estado
CREATE PROCEDURE equipos_revisables(IN p_id_usuario INT)
BEGIN
    CALL comprobar_usuario_equipo(p_id_usuario);
    SELECT d.nombre, s.nombre AS sector, estado_dispositivo(d.id_dispositivo) AS estado
    FROM dispositivo d
    JOIN sector s ON s.id_sector = d.id_sector
    WHERE puede_marcar(p_id_usuario, d.id_dispositivo)
    ORDER BY d.id_dispositivo;
END //

-- Pasa el equipo a a_revisar y crea la solicitud de revisión, que lleva quién y cuándo
CREATE PROCEDURE marcar_a_revisar(IN p_id_usuario INT, IN p_dispositivo VARCHAR(50),
                                  IN p_motivo VARCHAR(255))
BEGIN
    DECLARE v_id INT;
    DECLARE v_sector INT;
    DECLARE v_estado VARCHAR(20);

    CALL comprobar_usuario_equipo(p_id_usuario);
    SELECT id_dispositivo, id_sector, estado INTO v_id, v_sector, v_estado
    FROM dispositivo WHERE nombre = p_dispositivo;
    IF v_id IS NULL OR NOT puede_marcar(p_id_usuario, v_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes marcar ese equipo';
    END IF;
    IF p_motivo IS NULL OR TRIM(p_motivo) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El motivo es obligatorio';
    END IF;
    IF v_estado = 'a_revisar' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El equipo ya está a revisar';
    END IF;
    IF v_estado = 'mantenimiento' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El equipo está en mantenimiento';
    END IF;

    -- Sin autor antes del cambio: así el trigger del 025 ve que se pone ahora
    UPDATE dispositivo SET id_usuario_estado = NULL WHERE id_dispositivo = v_id;
    UPDATE dispositivo SET estado = 'a_revisar', id_usuario_estado = p_id_usuario
    WHERE id_dispositivo = v_id AND estado = 'operativo';
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El equipo ha cambiado; vuelve a cargarlo';
    END IF;
    -- Devuelve id_solicitud
    CALL crear_solicitud(p_id_usuario, 'revision', 'normal', p_motivo, v_sector, 60, v_id);
END //

-- Rehechos con el estado calculado (RF-050). ultimas_lecturas añade estado_equipo
DROP PROCEDURE ultimas_lecturas //
CREATE PROCEDURE ultimas_lecturas(IN p_id_usuario INT)
BEGIN
    -- nivel_lectura está en 011_alertas.sql: normal, aviso o alarma (verde, ámbar o rojo)
    SELECT v.nombre AS variable, v.unidad, l.valor, l.fecha_hora,
           v.minimo_normal, v.maximo_normal, s.nombre AS sector,
           IFNULL(nivel_lectura(v.id_variable, l.valor), 'normal') AS estado,
           estado_dispositivo(d.id_dispositivo) AS estado_equipo
    FROM usuario u
    CROSS JOIN variable v
    JOIN dispositivo d ON d.id_dispositivo = v.id_sensor
    JOIN sector s ON s.id_sector = d.id_sector
    -- Última lectura de cada variable, con el índice (id_variable, fecha_hora)
    JOIN a3i_lecturas.lectura l ON l.id_lectura = (
        SELECT l2.id_lectura
        FROM a3i_lecturas.lectura l2
        WHERE l2.id_variable = v.id_variable
        ORDER BY l2.fecha_hora DESC, l2.id_lectura DESC
        LIMIT 1)
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)
      AND (d.visible_todos
           OR (u.perfil = s.perfil
               AND (u.id_sector = s.id_sector
                    OR (u.rango IN ('jefe_perfil', 'subjefe_perfil')
                        AND s.nivel <= u.nivel))))
    ORDER BY v.id_variable;
END //

DROP PROCEDURE estado_equipos //
CREATE PROCEDURE estado_equipos(IN p_id_usuario INT)
BEGIN
    SELECT d.nombre, s.nombre AS sector, estado_dispositivo(d.id_dispositivo) AS estado
    FROM usuario u
    CROSS JOIN dispositivo d
    JOIN sector s ON s.id_sector = d.id_sector
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND u.perfil = 'tech'
      AND SUBSTRING_INDEX(USER(), '@', 1) = 'a3i_tech'
      AND (u.id_sector = s.id_sector
           OR (u.rango IN ('jefe_perfil', 'subjefe_perfil') AND s.nivel <= u.nivel))
    ORDER BY d.id_dispositivo;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.ultimas_lecturas TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.estado_equipos TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.equipos_revisables TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.marcar_a_revisar TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

FLUSH PRIVILEGES;
