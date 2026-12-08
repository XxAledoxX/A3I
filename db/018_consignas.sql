-- Envío de consignas a los actuadores de Científicos (RF-053), dentro de la banda normal (RF-055).
-- Todavía sin espera ni orden restringida (RF-057, RF-058)

SET NAMES utf8mb4;
USE a3i;

DELIMITER //

CREATE PROCEDURE fijar_consigna(IN p_id_usuario INT, IN p_dispositivo VARCHAR(50),
                                IN p_consigna INT)
BEGIN
    DECLARE v_perfil VARCHAR(20);
    DECLARE v_sector INT;
    DECLARE v_rango VARCHAR(20);
    DECLARE v_nivel INT;
    DECLARE v_id INT;
    DECLARE v_perfil_sector VARCHAR(20);
    DECLARE v_id_sector INT;
    DECLARE v_nivel_sector INT;
    DECLARE v_max_normal TINYINT UNSIGNED;
    DECLARE v_max_restringida TINYINT UNSIGNED;
    DECLARE v_posicion TINYINT UNSIGNED;

    SELECT u.perfil, u.id_sector, u.rango, u.nivel
      INTO v_perfil, v_sector, v_rango, v_nivel
    FROM usuario u
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1);
    IF v_perfil IS NULL OR v_perfil <> 'cientificos' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;

    SELECT a.id_dispositivo, s.perfil, s.id_sector, s.nivel, a.max_normal,
           a.max_restringida, a.posicion
      INTO v_id, v_perfil_sector, v_id_sector, v_nivel_sector, v_max_normal,
           v_max_restringida, v_posicion
    FROM actuador a
    JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
    JOIN sector s ON s.id_sector = d.id_sector
    WHERE d.nombre = p_dispositivo;
    IF v_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Actuador no válido';
    END IF;

    IF v_perfil <> v_perfil_sector
       OR NOT (v_sector = v_id_sector
               OR (v_rango IN ('jefe_perfil', 'subjefe_perfil') AND v_nivel_sector <= v_nivel))
       OR v_nivel < v_nivel_sector THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes manejar este actuador';
    END IF;

    IF v_max_normal IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este actuador no se maneja desde aquí';
    END IF;

    IF p_consigna IS NULL OR p_consigna < 0 OR p_consigna > 100 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La consigna tiene que estar entre 0 y 100';
    END IF;

    IF p_consigna > v_max_restringida THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Consigna en banda prohibida';
    ELSEIF p_consigna > v_max_normal THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La banda restringida necesita una solicitud autorizada';
    END IF;

    UPDATE actuador
    SET consigna = p_consigna,
        fecha_consigna = NOW(),
        id_usuario_consigna = p_id_usuario,
        movimiento = IF(p_consigna <> v_posicion, 'en_movimiento', 'inmovil')
    WHERE id_dispositivo = v_id;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.fijar_consigna TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1';

FLUSH PRIVILEGES;
