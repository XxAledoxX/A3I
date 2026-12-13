-- Pruebas de db/030_cuentas.sql: quién aprueba un desbloqueo_cuenta (puede_aprobar, 014)
-- Lanzar con: sudo mariadb < tests/sql/pruebas_030.sql
-- Las solicitudes se meten a mano (con root no se puede llamar a crear_desbloqueo:
-- comprueba el usuario de BD). En cada fila, ok tiene que salir 1. ROLLBACK al final.

USE a3i;
START TRANSACTION;

SELECT 'desbloqueo_cuenta en el ENUM' AS paso,
       COLUMN_TYPE LIKE '%''desbloqueo_cuenta''%' AS ok
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = 'a3i' AND TABLE_NAME = 'solicitud' AND COLUMN_NAME = 'tipo';

SET @tech1 = (SELECT id_usuario FROM usuario WHERE login = 'tech1');

-- Un científico bloqueado, solo para esta prueba
INSERT INTO usuario (nombre, login, hash_contrasena, intentos_fallidos, estado, rango, nivel,
                     perfil, id_sector)
VALUES ('Prueba 030', 'prueba_030', 'sin hash', 5, 'bloqueado', 'empleado', 2, 'cientificos',
        (SELECT id_sector FROM sector WHERE nombre = 'cientifico'));
SET @cien = LAST_INSERT_ID();

-- tech1 pide el desbloqueo del científico y el de tech_bloqueado
INSERT INTO solicitud (tipo, motivo, id_solicitante, id_sector, duracion_min)
VALUES ('desbloqueo_cuenta', 'Prueba 030', @tech1,
        (SELECT id_sector FROM usuario WHERE id_usuario = @cien), 30);
SET @s_cien = LAST_INSERT_ID();
INSERT INTO objetivo_solicitud (id_solicitud, id_usuario) VALUES (@s_cien, @cien);

INSERT INTO solicitud (tipo, motivo, id_solicitante, id_sector, duracion_min)
SELECT 'desbloqueo_cuenta', 'Prueba 030', @tech1, id_sector, 30
FROM usuario WHERE login = 'tech_bloqueado';
SET @s_tech = LAST_INSERT_ID();
INSERT INTO objetivo_solicitud (id_solicitud, id_usuario)
SELECT @s_tech, id_usuario FROM usuario WHERE login = 'tech_bloqueado';

SELECT 'Solicitudes creadas' AS paso,
       (SELECT COUNT(*) FROM solicitud s JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
        WHERE s.tipo = 'desbloqueo_cuenta' AND s.motivo = 'Prueba 030') AS solicitudes;

-- Quién puede aprobar cada una
SELECT e.cuenta, e.login, e.esperado,
       puede_aprobar(u.id_usuario, e.id_solicitud) AS puede,
       puede_aprobar(u.id_usuario, e.id_solicitud) = e.esperado AS ok
FROM (SELECT 'prueba_030' AS cuenta, @s_cien AS id_solicitud, 'jefe_cien' AS login, 1 AS esperado
      UNION ALL SELECT 'prueba_030', @s_cien, 'subjefe_cien', 1
      UNION ALL SELECT 'prueba_030', @s_cien, 'jefe_seg', 0
      UNION ALL SELECT 'prueba_030', @s_cien, 'jefe_tech', 0
      UNION ALL SELECT 'prueba_030', @s_cien, 'jefesector_cien', 0
      UNION ALL SELECT 'tech_bloqueado', @s_tech, 'jefe_tech', 1
      UNION ALL SELECT 'tech_bloqueado', @s_tech, 'subjefe_tech', 1
      UNION ALL SELECT 'tech_bloqueado', @s_tech, 'jefe_cien', 0) AS e
JOIN usuario u ON u.login = e.login;

ROLLBACK;

SELECT 'Tras el ROLLBACK' AS paso,
       (SELECT COUNT(*) FROM solicitud WHERE tipo = 'desbloqueo_cuenta' AND motivo = 'Prueba 030')
           AS solicitudes,
       (SELECT COUNT(*) FROM usuario WHERE login = 'prueba_030') AS usuarios;
