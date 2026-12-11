-- Gestión de las alertas (RF-040): asignar, terminar, devolver, resolver y
-- crear una solicitud ligada. Reglas en Assets/Models/vigente/Diseno-alertas.pdf.
-- Cada procedimiento comprueba quién lo llama; la pantalla solo oculta botones

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
USE a3i;

DELIMITER //

-- Puede asignar, devolver y resolver: la llama, solo jefe y subjefe de perfil
-- de Seguridad; el resto, jefe y subjefe del sector y jefe y subjefe de perfil
-- que ven ese sector
CREATE FUNCTION gestiona_alerta(p_id_usuario INT, p_id_alerta INT)
RETURNS BOOLEAN
READS SQL DATA
BEGIN
    RETURN EXISTS (
        SELECT 1
        FROM usuario u
        JOIN alerta a ON a.id_alerta = p_id_alerta
        JOIN variable v ON v.id_variable = a.id_variable
        JOIN dispositivo d ON d.id_dispositivo = v.id_sensor
        JOIN sector s ON s.id_sector = d.id_sector
        WHERE u.id_usuario = p_id_usuario
          AND u.estado = 'activo'
          AND IF(v.nombre = 'llama',
                 u.perfil = 'seguridad' AND u.rango IN ('jefe_perfil', 'subjefe_perfil'),
                 u.perfil = s.perfil
                 AND ((u.rango IN ('jefe_sector', 'subjefe_sector')
                       AND u.id_sector = s.id_sector)
                      OR (u.rango IN ('jefe_perfil', 'subjefe_perfil')
                          AND s.nivel <= u.nivel))));
END //

-- Se le puede asignar: activo, del sector y del perfil de la alerta (la llama,
-- de Seguridad). A Tech nunca
CREATE FUNCTION asignable_alerta(p_id_alerta INT, p_id_usuario INT)
RETURNS BOOLEAN
READS SQL DATA
BEGIN
    RETURN EXISTS (
        SELECT 1
        FROM usuario u
        JOIN alerta a ON a.id_alerta = p_id_alerta
        JOIN variable v ON v.id_variable = a.id_variable
        JOIN dispositivo d ON d.id_dispositivo = v.id_sensor
        JOIN sector s ON s.id_sector = d.id_sector
        WHERE u.id_usuario = p_id_usuario
          AND u.estado = 'activo'
          AND u.perfil <> 'tech'
          AND IF(v.nombre = 'llama',
                 u.perfil = 'seguridad',
                 u.perfil = s.perfil AND u.id_sector = s.id_sector));
END //

-- La última lectura de la variable de la alerta no está ni en aviso ni en alarma
CREATE FUNCTION ultima_lectura_normal(p_id_variable INT)
RETURNS BOOLEAN
READS SQL DATA
BEGIN
    DECLARE v_valor DECIMAL(7,2);

    SELECT valor INTO v_valor
    FROM a3i_lecturas.lectura
    WHERE id_variable = p_id_variable
    ORDER BY fecha_hora DESC, id_lectura DESC
    LIMIT 1;
    RETURN v_valor IS NOT NULL AND nivel_lectura(p_id_variable, v_valor) IS NULL;
END //

-- Usuario activo y con el usuario de BD de su perfil; Tech no gestiona alertas
CREATE PROCEDURE comprobar_usuario_alerta(IN p_id_usuario INT)
BEGIN
    IF NOT EXISTS (SELECT 1 FROM usuario u
                   WHERE u.id_usuario = p_id_usuario
                     AND u.estado = 'activo'
                     AND u.perfil <> 'tech'
                     AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No autorizado';
    END IF;
END //

CREATE PROCEDURE empleados_asignables(IN p_id_usuario INT, IN p_id_alerta INT)
BEGIN
    CALL comprobar_usuario_alerta(p_id_usuario);
    IF NOT gestiona_alerta(p_id_usuario, p_id_alerta) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes gestionar esta alerta';
    END IF;

    SELECT u.id_usuario, u.nombre, u.rango
    FROM usuario u
    WHERE u.id_usuario <> p_id_usuario
      AND asignable_alerta(p_id_alerta, u.id_usuario)
    ORDER BY u.nombre;
END //

CREATE PROCEDURE asignar_alerta(IN p_id_usuario INT, IN p_id_alerta INT,
                                IN p_id_encargado INT)
BEGIN
    DECLARE v_estado VARCHAR(20);

    CALL comprobar_usuario_alerta(p_id_usuario);
    SELECT estado INTO v_estado FROM alerta WHERE id_alerta = p_id_alerta;
    IF v_estado IS NULL OR NOT gestiona_alerta(p_id_usuario, p_id_alerta) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes gestionar esta alerta';
    END IF;
    IF v_estado <> 'pendiente' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Solo se asignan las pendientes';
    END IF;
    IF p_id_encargado IS NULL OR p_id_encargado = p_id_usuario
       OR NOT asignable_alerta(p_id_alerta, p_id_encargado) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No se le puede asignar a ese usuario';
    END IF;

    UPDATE alerta
    SET estado = 'en_curso', id_encargado = p_id_encargado, id_asignador = p_id_usuario,
        fecha_asignacion = NOW()
    WHERE id_alerta = p_id_alerta AND estado = 'pendiente';
    -- Si no ha cambiado nada, otro se ha adelantado
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La alerta ha cambiado; vuelve a cargarla';
    END IF;
END //

CREATE PROCEDURE terminar_alerta(IN p_id_usuario INT, IN p_id_alerta INT)
BEGIN
    DECLARE v_estado VARCHAR(20);
    DECLARE v_encargado INT;

    CALL comprobar_usuario_alerta(p_id_usuario);
    SELECT estado, id_encargado INTO v_estado, v_encargado
    FROM alerta WHERE id_alerta = p_id_alerta;
    IF v_encargado IS NULL OR v_encargado <> p_id_usuario THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Solo la puede terminar su encargado';
    END IF;
    IF v_estado <> 'en_curso' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Solo se terminan las que están en curso';
    END IF;

    UPDATE alerta
    SET estado = 'por_revisar', fecha_terminada = NOW()
    WHERE id_alerta = p_id_alerta AND estado = 'en_curso';
    -- Si no ha cambiado nada, otro se ha adelantado
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La alerta ha cambiado; vuelve a cargarla';
    END IF;
END //

-- Para devolver y resolver: la gestiona, está por revisar y no la ha hecho él
CREATE PROCEDURE comprobar_revision_alerta(IN p_id_usuario INT, IN p_id_alerta INT)
BEGIN
    DECLARE v_estado VARCHAR(20);
    DECLARE v_encargado INT;

    CALL comprobar_usuario_alerta(p_id_usuario);
    SELECT estado, id_encargado INTO v_estado, v_encargado
    FROM alerta WHERE id_alerta = p_id_alerta;
    IF v_estado IS NULL OR NOT gestiona_alerta(p_id_usuario, p_id_alerta) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes gestionar esta alerta';
    END IF;
    IF v_estado <> 'por_revisar' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La alerta no está por revisar';
    END IF;
    IF v_encargado = p_id_usuario THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'No puedes revisar tu propio trabajo';
    END IF;
END //

CREATE PROCEDURE devolver_alerta(IN p_id_usuario INT, IN p_id_alerta INT,
                                 IN p_motivo VARCHAR(255))
BEGIN
    CALL comprobar_revision_alerta(p_id_usuario, p_id_alerta);
    IF p_motivo IS NULL OR TRIM(p_motivo) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'El motivo es obligatorio';
    END IF;

    UPDATE alerta
    SET estado = 'en_curso', motivo_devolucion = TRIM(p_motivo), fecha_terminada = NULL
    WHERE id_alerta = p_id_alerta AND estado = 'por_revisar';
    -- Si no ha cambiado nada, otro se ha adelantado
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La alerta ha cambiado; vuelve a cargarla';
    END IF;
END //

CREATE PROCEDURE resolver_alerta(IN p_id_usuario INT, IN p_id_alerta INT)
BEGIN
    DECLARE v_id_variable INT;

    CALL comprobar_revision_alerta(p_id_usuario, p_id_alerta);
    SELECT id_variable INTO v_id_variable FROM alerta WHERE id_alerta = p_id_alerta;
    IF NOT ultima_lectura_normal(v_id_variable) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La variable sigue fuera de rango';
    END IF;

    UPDATE alerta
    SET estado = 'resuelta', id_revisor = p_id_usuario, fecha_resolucion = NOW()
    WHERE id_alerta = p_id_alerta AND estado = 'por_revisar';
    -- Si no ha cambiado nada, otro se ha adelantado
    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La alerta ha cambiado; vuelve a cargarla';
    END IF;
END //

-- El encargado pide revisar el sensor de la alerta; la solicitud queda ligada
CREATE PROCEDURE crear_solicitud_alerta(IN p_id_usuario INT, IN p_id_alerta INT,
                                        IN p_prioridad VARCHAR(10), IN p_motivo VARCHAR(255),
                                        IN p_duracion_min INT)
BEGIN
    DECLARE v_estado VARCHAR(20);
    DECLARE v_encargado INT;
    DECLARE v_id_sensor INT;
    DECLARE v_id_sector INT;
    DECLARE v_id INT;

    CALL comprobar_usuario_alerta(p_id_usuario);
    SELECT a.estado, a.id_encargado, d.id_dispositivo, d.id_sector
      INTO v_estado, v_encargado, v_id_sensor, v_id_sector
    FROM alerta a
    JOIN variable v ON v.id_variable = a.id_variable
    JOIN dispositivo d ON d.id_dispositivo = v.id_sensor
    WHERE a.id_alerta = p_id_alerta;
    IF v_encargado IS NULL OR v_encargado <> p_id_usuario THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Solo su encargado puede pedir una solicitud';
    END IF;
    IF v_estado <> 'en_curso' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'La alerta no está en curso';
    END IF;

    CALL comprobar_datos_solicitud(p_prioridad, p_motivo, p_duracion_min);

    INSERT INTO solicitud (tipo, prioridad, motivo, id_solicitante, id_sector, id_alerta,
                           duracion_min)
    VALUES ('revision', p_prioridad, TRIM(p_motivo), p_id_usuario, v_id_sector, p_id_alerta,
            p_duracion_min);
    -- Se guarda antes del segundo INSERT, que cambia LAST_INSERT_ID()
    SET v_id = LAST_INSERT_ID();

    INSERT INTO objetivo_solicitud (id_solicitud, id_dispositivo)
    VALUES (v_id, v_id_sensor);

    SELECT v_id AS id_solicitud;
END //

DELIMITER ;

-- alertas_usuario (011) con tres columnas más para activar los botones
DROP PROCEDURE alertas_usuario;

DELIMITER //

CREATE PROCEDURE alertas_usuario(IN p_id_usuario INT, IN p_horas INT)
BEGIN
    SELECT a.id_alerta, v.nombre AS variable, v.unidad, s.nombre AS sector,
           a.tipo, a.estado, li.valor, li.fecha_hora,
           la.valor AS valor_alarma, la.fecha_hora AS fecha_alarma,
           v.minimo_normal, v.maximo_normal,
           e.nombre AS encargado, a.fecha_asignacion, a.fecha_terminada,
           a.motivo_devolucion, r.nombre AS revisor, a.fecha_resolucion,
           gestiona_alerta(u.id_usuario, a.id_alerta) AS puede_gestionar,
           a.id_encargado <=> u.id_usuario AS es_encargado,
           IF(a.estado = 'resuelta', NULL, ultima_lectura_normal(a.id_variable)) AS ultima_normal
    FROM usuario u
    CROSS JOIN alerta a
    JOIN variable v ON v.id_variable = a.id_variable
    JOIN dispositivo d ON d.id_dispositivo = v.id_sensor
    JOIN sector s ON s.id_sector = d.id_sector
    JOIN a3i_lecturas.lectura li ON li.id_lectura = a.id_lectura
    LEFT JOIN a3i_lecturas.lectura la ON la.id_lectura = a.id_lectura_alarma
    LEFT JOIN usuario e ON e.id_usuario = a.id_encargado
    LEFT JOIN usuario r ON r.id_usuario = a.id_revisor
    WHERE u.id_usuario = p_id_usuario
      AND u.estado = 'activo'
      AND u.perfil <> 'tech'
      AND CONCAT('a3i_', u.perfil) = SUBSTRING_INDEX(USER(), '@', 1)
      AND (d.visible_todos
           OR (u.perfil = s.perfil
               AND (u.id_sector = s.id_sector
                    OR (u.rango IN ('jefe_perfil', 'subjefe_perfil')
                        AND s.nivel <= u.nivel))))
      AND (a.estado <> 'resuelta'
           OR a.fecha_resolucion >= NOW() - INTERVAL GREATEST(IFNULL(p_horas, 24), 0) HOUR)
    -- Por columna del tablero, primero las alarmas y luego las más recientes
    ORDER BY FIELD(a.estado, 'pendiente', 'en_curso', 'por_revisar', 'resuelta'),
             a.tipo = 'alarma' DESC, li.fecha_hora DESC;
END //

DELIMITER ;

GRANT EXECUTE ON PROCEDURE a3i.alertas_usuario TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1',
    'a3i_tech'@'localhost', 'a3i_tech'@'127.0.0.1';

GRANT EXECUTE ON PROCEDURE a3i.empleados_asignables TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.asignar_alerta TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.terminar_alerta TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.devolver_alerta TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.resolver_alerta TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE a3i.crear_solicitud_alerta TO
    'a3i_cientificos'@'localhost', 'a3i_cientificos'@'127.0.0.1',
    'a3i_seguridad'@'localhost', 'a3i_seguridad'@'127.0.0.1';

FLUSH PRIVILEGES;
